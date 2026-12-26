"""Ingestion pipeline: validate -> hash -> chunk -> embed -> upsert into pgvector.

Idempotent. A document whose content hash and embedding model are unchanged is skipped.
Changed documents replace their chunks in one transaction, so readers never see a mix of
old and new chunks for the same document.

Stages (also shown in the UI Ingestion page):
  1. load_corpus   validate each source against the schema and the capability registry
  2. chunk         RecursiveCharacterTextSplitter (LangChain), ~500 chars with overlap
  3. embed         Azure text-embedding-3-large or the offline fallback
  4. upsert        documents + chunks with ACL metadata (tenant, school, index, classification)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from app.ingestion.chunking import chunk_text
from app.models import IngestReport

CLASSIFICATIONS = {"public", "internal", "faculty", "registrar"}


class SourceDocument(BaseModel):
    doc_id: str = Field(min_length=3, max_length=64)
    tenant_id: str
    school_id: str
    index_name: str
    classification: str
    title: str
    text: str = Field(min_length=20)


class CorpusError(Exception):
    pass


def load_corpus(path: str, registry: dict) -> list[SourceDocument]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    documents: list[SourceDocument] = []
    errors: list[str] = []
    for item in raw.get("documents", []):
        try:
            doc = SourceDocument.model_validate(item)
        except ValidationError as exc:
            errors.append(f"{item.get('doc_id', '?')}: {exc.errors()[0]['msg']}")
            continue
        if doc.index_name not in registry["indexes"]:
            errors.append(f"{doc.doc_id}: unknown index '{doc.index_name}'")
        if doc.classification not in CLASSIFICATIONS:
            errors.append(f"{doc.doc_id}: unknown classification '{doc.classification}'")
        documents.append(doc)
    if errors:
        raise CorpusError("; ".join(errors))
    return documents


def run_ingestion(pool, embedder, *, corpus_path: str, registry: dict, embedding_model_id: str) -> IngestReport:
    documents = load_corpus(corpus_path, registry)
    ingested = skipped = chunks_written = 0

    for doc in documents:
        content_hash = hashlib.sha256(doc.text.encode("utf-8")).hexdigest()
        with pool.connection() as conn:
            existing = conn.execute(
                "SELECT content_sha256, embedding_model FROM data.documents WHERE doc_id = %s", (doc.doc_id,)
            ).fetchone()
        if existing and existing["content_sha256"] == content_hash and existing["embedding_model"] == embedding_model_id:
            skipped += 1
            continue

        chunks = chunk_text(doc.text)
        vectors = embedder.embed_documents(chunks)
        index_version = registry["indexes"][doc.index_name]["version"]

        with pool.connection() as conn:
            with conn.transaction():
                conn.execute(
                    """INSERT INTO data.documents
                       (doc_id, tenant_id, school_id, index_name, classification, title, content_sha256,
                        index_version, embedding_model, chunk_count)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (doc_id) DO UPDATE SET
                         tenant_id=EXCLUDED.tenant_id, school_id=EXCLUDED.school_id,
                         index_name=EXCLUDED.index_name, classification=EXCLUDED.classification,
                         title=EXCLUDED.title, content_sha256=EXCLUDED.content_sha256,
                         index_version=EXCLUDED.index_version, embedding_model=EXCLUDED.embedding_model,
                         chunk_count=EXCLUDED.chunk_count, ingested_at=now()""",
                    (
                        doc.doc_id,
                        doc.tenant_id,
                        doc.school_id,
                        doc.index_name,
                        doc.classification,
                        doc.title,
                        content_hash,
                        index_version,
                        embedding_model_id,
                        len(chunks),
                    ),
                )
                conn.execute("DELETE FROM data.chunks WHERE doc_id = %s", (doc.doc_id,))
                for position, (content, vector) in enumerate(zip(chunks, vectors)):
                    conn.execute(
                        """INSERT INTO data.chunks
                           (doc_id, chunk_index, tenant_id, school_id, index_name, classification, title,
                            content, embedding, embedding_model)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector, %s)""",
                        (
                            doc.doc_id,
                            position,
                            doc.tenant_id,
                            doc.school_id,
                            doc.index_name,
                            doc.classification,
                            doc.title,
                            content,
                            "[" + ",".join(f"{v:.8f}" for v in vector) + "]",
                            embedding_model_id,
                        ),
                    )
        ingested += 1
        chunks_written += len(chunks)

    return IngestReport(
        documents_seen=len(documents),
        documents_ingested=ingested,
        documents_skipped=skipped,
        chunks_written=chunks_written,
        embedding_model=embedding_model_id,
    )

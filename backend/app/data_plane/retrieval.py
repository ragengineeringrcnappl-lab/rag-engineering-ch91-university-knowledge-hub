"""Permission-filtered vector search over pgvector.

Every filter comes from the enforced decision, never from the request:
tenant, permitted indexes, permitted classifications, the subject's school plus
university-wide documents, and the active embedding model.
"""

from __future__ import annotations

SEARCH_SQL = """
SELECT doc_id, chunk_index, title, index_name, classification, content,
       1 - (embedding <=> %(embedding)s::vector) AS score
FROM data.chunks
WHERE tenant_id = %(tenant_id)s
  AND index_name = ANY(%(indexes)s)
  AND classification = ANY(%(classifications)s)
  AND school_id = ANY(%(schools)s)
  AND embedding_model = %(embedding_model)s
ORDER BY embedding <=> %(embedding)s::vector
LIMIT %(top_k)s
"""

UNIVERSITY_WIDE = "all"


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{value:.8f}" for value in values) + "]"


def search_chunks(
    pool,
    *,
    tenant_id: str,
    school_id: str,
    indexes: list[str],
    classifications: list[str],
    embedding: list[float],
    embedding_model: str,
    top_k: int,
) -> list[dict]:
    if not indexes or not classifications:
        return []
    params = {
        "embedding": vector_literal(embedding),
        "tenant_id": tenant_id,
        "indexes": indexes,
        "classifications": classifications,
        "schools": [school_id, UNIVERSITY_WIDE],
        "embedding_model": embedding_model,
        "top_k": top_k,
    }
    with pool.connection() as conn:
        rows = conn.execute(SEARCH_SQL, params).fetchall()
    return [{**row, "score": float(row["score"])} for row in rows]

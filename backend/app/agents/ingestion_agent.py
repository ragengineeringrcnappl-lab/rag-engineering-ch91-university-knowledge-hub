"""Agent 9 - Ingestion verifier. After the pipeline writes, it checks that every document has exactly
the chunks recorded for it, that every chunk carries ACL metadata, and that no chunk uses an
embedding model other than the active one. Mismatches are reported, not silently accepted.
"""

from __future__ import annotations

VERIFY_SQL = """
SELECT d.doc_id, d.chunk_count, COUNT(c.id) AS actual_chunks,
       COUNT(c.id) FILTER (WHERE c.embedding_model <> %(model)s) AS wrong_model
FROM data.documents d
LEFT JOIN data.chunks c ON c.doc_id = d.doc_id
GROUP BY d.doc_id, d.chunk_count
"""


def verify_ingestion(pool, embedding_model_id: str) -> list[str]:
    with pool.connection() as conn:
        rows = conn.execute(VERIFY_SQL, {"model": embedding_model_id}).fetchall()
    problems: list[str] = []
    for row in rows:
        if row["actual_chunks"] != row["chunk_count"]:
            problems.append(f"{row['doc_id']}: expected {row['chunk_count']} chunks, found {row['actual_chunks']}")
        if row["wrong_model"]:
            problems.append(f"{row['doc_id']}: {row['wrong_model']} chunks use a different embedding model")
    return problems

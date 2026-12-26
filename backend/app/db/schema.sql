-- Chapter 91 schema. Idempotent: safe to run on every deploy (see app/db/migrate.py).
-- Three schemas keep ownership clear: control (policy), data (corpus + vectors), audit (evidence).

CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS control;
CREATE SCHEMA IF NOT EXISTS data;
CREATE SCHEMA IF NOT EXISTS audit;

-- ---------- control plane ----------------------------------------------
CREATE TABLE IF NOT EXISTS control.policy_bundles (
    id              BIGSERIAL PRIMARY KEY,
    version         TEXT NOT NULL UNIQUE,
    status          TEXT NOT NULL CHECK (status IN
                        ('draft','pending_approval','approved','canary','active','retired','rolled_back')),
    content         JSONB NOT NULL,
    created_by      TEXT NOT NULL,
    approved_by     TEXT,
    canary_tenants  TEXT[] NOT NULL DEFAULT '{}',
    previous_id     BIGINT REFERENCES control.policy_bundles(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- At most one stable bundle and one canary bundle at any time.
CREATE UNIQUE INDEX IF NOT EXISTS one_active_bundle ON control.policy_bundles (status) WHERE status = 'active';
CREATE UNIQUE INDEX IF NOT EXISTS one_canary_bundle ON control.policy_bundles (status) WHERE status = 'canary';

CREATE TABLE IF NOT EXISTS control.revoked_subjects (
    subject_id  TEXT PRIMARY KEY,
    reason      TEXT NOT NULL,
    revoked_by  TEXT NOT NULL,
    revoked_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------- audit (append-only evidence) -------------------------------
CREATE TABLE IF NOT EXISTS audit.events (
    id                BIGSERIAL PRIMARY KEY,
    decision_id       TEXT,
    request_id        TEXT NOT NULL,
    subject_id        TEXT,
    tenant_id         TEXT,
    service_identity  TEXT NOT NULL,
    resource          TEXT NOT NULL,
    action            TEXT NOT NULL,
    decision          TEXT NOT NULL,
    policy_version    TEXT,
    reason_code       TEXT,
    question_sha256   TEXT,
    event_time        TIMESTAMPTZ NOT NULL DEFAULT now(),
    detail            JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE OR REPLACE FUNCTION audit.reject_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit events are append-only';
END;
$$;

DROP TRIGGER IF EXISTS audit_append_only ON audit.events;
CREATE TRIGGER audit_append_only
    BEFORE UPDATE OR DELETE ON audit.events
    FOR EACH ROW EXECUTE FUNCTION audit.reject_mutation();

-- ---------- data plane (corpus and vectors) -----------------------------
CREATE TABLE IF NOT EXISTS data.documents (
    doc_id          TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL,
    school_id       TEXT NOT NULL,
    index_name      TEXT NOT NULL,
    classification  TEXT NOT NULL,
    title           TEXT NOT NULL,
    content_sha256  TEXT NOT NULL,
    index_version   TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    chunk_count     INT NOT NULL,
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Dimension 1536 = text-embedding-3-large with `dimensions=1536` (pgvector HNSW limit is 2000).
CREATE TABLE IF NOT EXISTS data.chunks (
    id               BIGSERIAL PRIMARY KEY,
    doc_id           TEXT NOT NULL REFERENCES data.documents(doc_id) ON DELETE CASCADE,
    chunk_index      INT NOT NULL,
    tenant_id        TEXT NOT NULL,
    school_id        TEXT NOT NULL,
    index_name       TEXT NOT NULL,
    classification   TEXT NOT NULL,
    title            TEXT NOT NULL,
    content          TEXT NOT NULL,
    embedding        vector(1536) NOT NULL,
    embedding_model  TEXT NOT NULL,
    UNIQUE (doc_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS chunks_acl_idx ON data.chunks (tenant_id, index_name, classification, school_id);
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON data.chunks USING hnsw (embedding vector_cosine_ops);

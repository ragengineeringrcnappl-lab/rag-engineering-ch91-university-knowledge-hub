"""Data plane API: the query gateway, ingestion and document metadata. Retrieval and generation live here,
but every request first needs a control-plane decision that this service verifies itself.

Run: uvicorn app.data_plane.api:app --port 8000
Docs: http://localhost:8000/docs  (Swagger)   http://localhost:8000/redoc
"""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.audit.store import AuditStore
from app.config import load_settings
from app.control_plane.capability_registry import build_registry
from app.data_plane.control_plane_client import ControlPlaneClient
from app.data_plane.decision_cache import BoundedDecisionCache
from app.feature_flags import load_flags
from app.agents.ingestion_agent import verify_ingestion
from app.ingestion.pipeline import CorpusError, run_ingestion
from app.llm.answerer import build_answerer
from app.llm.embeddings import build_embedder
from app.models import IngestReport, QueryRequest, QueryResponse
from app.runtime import Deps
from app.security.tokens import TokenError, verify_token
from app.workflows.query_graph import build_query_graph

TAGS = [
    {"name": "query", "description": "Permission-filtered question answering with citations."},
    {"name": "ingestion", "description": "Corpus ingestion pipeline: validate, chunk, embed, upsert."},
    {"name": "documents", "description": "Document and chunk metadata. No document content is returned here."},
    {"name": "status", "description": "Cache statistics, feature flags and control-plane reachability."},
    {"name": "health", "description": "Liveness."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    flags = load_flags()
    pool = ConnectionPool(
        settings.database_url,
        min_size=1,
        max_size=10,
        open=True,
        timeout=30,
        kwargs={"row_factory": dict_row},
    )
    control_plane = ControlPlaneClient(
        settings.control_plane_url, settings.service_secret, settings.control_plane_timeout_seconds
    )
    registry = build_registry(settings.embedding_model_id, settings.embedding_dimensions)
    deps = Deps(
        settings=settings,
        flags=flags,
        pool=pool,
        cache=BoundedDecisionCache(settings.cache_max_entries, settings.cache_max_staleness_seconds),
        control_plane=control_plane,
        embedder=build_embedder(settings, flags),
        answerer=build_answerer(flags),
        audit=AuditStore(pool),
        registry=registry,
    )
    app.state.deps = deps
    app.state.graph = build_query_graph(deps)
    if settings.ingest_on_start:
        run_ingestion(
            pool,
            deps.embedder,
            corpus_path=settings.corpus_path,
            registry=registry,
            embedding_model_id=settings.embedding_model_id,
        )
    yield
    await control_plane.close()
    pool.close()


app = FastAPI(
    title="University Knowledge Hub — Data Plane",
    version="1.0.0",
    summary="Query gateway, permission-filtered retrieval, generation under budgets, ingestion (Chapter 91).",
    description=(
        "Every query is checked against a signed control-plane decision before retrieval. "
        "Denied, expired, forged, replayed or cross-tenant decisions never reach the index."
    ),
    openapi_tags=TAGS,
    lifespan=lifespan,
)


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    return authorization[len("Bearer "):]


def require_platform_operator(request: Request, authorization: str | None = Header(default=None)) -> dict:
    token = _bearer(authorization)
    try:
        claims = verify_token(token, request.app.state.deps.settings.identity_secret)
    except TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    if "platform_operator" not in claims.get("roles", []):
        raise HTTPException(status_code=403, detail="role 'platform_operator' is required")
    return claims


@app.get("/health", tags=["health"], summary="Liveness")
def health() -> dict:
    return {"status": "ok", "service": "data-plane"}


@app.post(
    "/v1/query",
    tags=["query"],
    response_model=QueryResponse,
    summary="Ask a question over the sources the caller may access",
    responses={
        200: {"description": "Allowed. Answer and citations are permission-filtered."},
        401: {"description": "Missing, invalid or expired user token"},
        403: {"description": "Denied by policy, enforcement or budget. The body explains why (reason_code)."},
    },
)
async def query(
    body: QueryRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    """Runs the LangGraph workflow: identity, policy, enforcement, retrieval, generation, audit.

    Degraded mode: if the control plane is unreachable, a LOW-risk question may use a cached
    decision that is still within CACHE_MAX_STALENESS_SECONDS. The response then sets
    `degraded=true` and gives the reason. High-risk questions fail closed.
    """
    started = time.perf_counter()
    state = await request.app.state.graph.ainvoke(
        {
            "request_id": str(uuid.uuid4()),
            "token": _bearer(authorization),
            "question": body.question,
            "classification": body.classification,
            "top_k": body.top_k,
            "allowed": None,
            "reason_code": "",
            "degraded": False,
            "passages": [],
            "citations": [],
            "index_versions": {},
        }
    )
    if state.get("reason_code") == "UNAUTHENTICATED":
        raise HTTPException(status_code=401, detail=state.get("error", "unauthenticated"))

    envelope = state.get("decision")
    decision = envelope.decision if envelope is not None else None
    allowed = bool(state.get("allowed"))
    response = QueryResponse(
        request_id=state["request_id"],
        allowed=allowed,
        reason_code=state.get("reason_code") or "UNKNOWN",
        decision_id=decision.decision_id if decision else None,
        policy_version=decision.policy_version if decision else None,
        decision_source=state.get("decision_source"),
        degraded=bool(state.get("degraded")),
        degraded_reason=state.get("degraded_reason"),
        answer=state.get("answer") if allowed else None,
        model_id=state.get("model_id"),
        citations=state.get("citations", []) if allowed else [],
        index_versions=state.get("index_versions", {}),
        latency_ms=round((time.perf_counter() - started) * 1000, 2),
    )
    return JSONResponse(status_code=200 if allowed else 403, content=response.model_dump())


@app.post(
    "/v1/ingest",
    tags=["ingestion"],
    response_model=IngestReport,
    summary="Run the ingestion pipeline on the configured corpus",
    responses={403: {"description": "platform_operator role required"}, 422: {"description": "Corpus failed validation"}},
)
def ingest(request: Request, _claims: dict = Depends(require_platform_operator)) -> IngestReport:
    deps: Deps = request.app.state.deps
    try:
        return run_ingestion(
            deps.pool,
            deps.embedder,
            corpus_path=deps.settings.corpus_path,
            registry=deps.registry,
            embedding_model_id=deps.settings.embedding_model_id,
        )
    except CorpusError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/v1/ingest/verify", tags=["ingestion"], summary="Verify chunk counts and embedding model consistency")
def ingest_verify(request: Request, _claims: dict = Depends(require_platform_operator)) -> dict:
    deps: Deps = request.app.state.deps
    problems = verify_ingestion(deps.pool, deps.settings.embedding_model_id)
    return {"ok": not problems, "problems": problems}


@app.get("/v1/documents", tags=["documents"], summary="Document metadata (titles, owners, versions, chunk counts)")
def documents(request: Request, _claims: dict = Depends(require_platform_operator)) -> list[dict]:
    with request.app.state.deps.pool.connection() as conn:
        rows = conn.execute(
            """SELECT doc_id, tenant_id, school_id, index_name, classification, title,
                      index_version, embedding_model, chunk_count, ingested_at
               FROM data.documents ORDER BY index_name, doc_id"""
        ).fetchall()
    for row in rows:
        row["ingested_at"] = row["ingested_at"].isoformat()
    return rows


@app.get("/v1/status", tags=["status"], summary="Cache stats, feature flags and control-plane reachability")
async def status(request: Request) -> dict:
    deps: Deps = request.app.state.deps
    reachable = await deps.control_plane.health()
    return {
        "service": "data-plane",
        "control_plane_reachable": reachable,
        "mode": "normal" if reachable else "degraded (cached low-risk decisions only)",
        "embedding_model": deps.settings.embedding_model_id,
        "flags": deps.flags,
        "decision_cache": deps.cache.stats(),
    }

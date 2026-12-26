"""Control plane API: identity login, capability registry, policy decisions, bundle lifecycle,
subject revocation and audit reads. It never executes retrieval or generation.

Run: uvicorn app.control_plane.api:app --port 8001
Docs: http://localhost:8001/docs  (Swagger)   http://localhost:8001/redoc
"""

from __future__ import annotations

import hmac
import json
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from psycopg.types.json import Jsonb

from app.audit.store import AuditStore
from app.config import load_settings
from app.control_plane.capability_registry import build_registry
from app.control_plane.identity_store import load_identities
from app.control_plane.policy_engine import evaluate
from app.control_plane.policy_store import BundleError, PolicyStore
from app.feature_flags import load_flags
from app.models import (
    BundleCreate,
    CanaryRequest,
    DecisionRequest,
    LoginRequest,
    RevokeRequest,
    SignedDecision,
    TokenResponse,
)
from app.agents.promotion_assessment_agent import assess
from app.security.envelope import sign_decision
from app.security.tokens import TokenError, issue_token, verify_token

SERVICE_IDENTITY = "data-plane"
TOKEN_TTL_SECONDS = 3600

TAGS = [
    {"name": "auth", "description": "Demo identity login. Replace with OIDC in production."},
    {"name": "registry", "description": "Versioned capabilities: retrievers, embedding and generation models."},
    {"name": "decisions", "description": "Policy decisions. Called by the data plane, signed by the control plane."},
    {"name": "bundles", "description": "Policy bundle lifecycle: draft, submit, approve, canary, promote, rollback."},
    {"name": "subjects", "description": "Entitlement revocation for individual subjects."},
    {"name": "audit", "description": "Read-only access to the append-only audit trail."},
    {"name": "health", "description": "Liveness."},
]


def _bootstrap_policy(app: FastAPI) -> None:
    """Install the first policy bundle if none is active. Recorded in the audit trail."""
    store: PolicyStore = app.state.store
    if store.active() is not None:
        return
    path = Path(app.state.settings.policy_bootstrap_path)
    if not path.exists():
        return
    content = json.loads(path.read_text(encoding="utf-8"))
    with app.state.pool.connection() as conn:
        conn.execute(
            """INSERT INTO control.policy_bundles (version, status, content, created_by, approved_by)
               VALUES (%s, 'active', %s, 'system:bootstrap', 'system:bootstrap')
               ON CONFLICT (version) DO NOTHING""",
            (content["version"], Jsonb(content)),
        )
    app.state.audit.record(
        request_id=f"bootstrap-{content['version']}",
        service_identity="control-plane",
        resource=f"policy_bundle:{content['version']}",
        action="bundle.bootstrap",
        decision="allow",
        policy_version=content["version"],
        reason_code="BOOTSTRAP",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    pool = ConnectionPool(
        settings.database_url,
        min_size=1,
        max_size=10,
        open=True,
        timeout=30,
        kwargs={"row_factory": dict_row},
    )
    app.state.settings = settings
    app.state.flags = load_flags()
    app.state.pool = pool
    app.state.store = PolicyStore(pool)
    app.state.audit = AuditStore(pool)
    app.state.identities = load_identities(settings.identity_fixture_path)
    app.state.registry = build_registry(settings.embedding_model_id, settings.embedding_dimensions)
    _bootstrap_policy(app)
    yield
    pool.close()


app = FastAPI(
    title="University Knowledge Hub — Control Plane",
    version="1.0.0",
    summary="Policy decisions, capability registry, bundle lifecycle and audit (Chapter 91).",
    description=(
        "The control plane decides what a caller may access and signs that decision. "
        "It never retrieves documents. Data-plane services verify each decision before they act."
    ),
    openapi_tags=TAGS,
    lifespan=lifespan,
)


# ----- auth dependencies -------------------------------------------------
def current_claims(request: Request, authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    try:
        return verify_token(authorization[len("Bearer "):], request.app.state.settings.identity_secret)
    except TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def require_role(role: str):
    def dependency(claims: dict = Depends(current_claims)) -> dict:
        if role not in claims.get("roles", []):
            raise HTTPException(status_code=403, detail=f"role '{role}' is required")
        return claims

    return dependency


def _bundle_error(exc: BundleError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.detail)


def _public_bundle(row: dict) -> dict:
    row = dict(row)
    for key in ("created_at", "updated_at"):
        if row.get(key) is not None:
            row[key] = row[key].isoformat()
    return row


# ----- health and auth -----------------------------------------------------
@app.get("/health", tags=["health"], summary="Liveness and database check")
def health(request: Request) -> dict:
    with request.app.state.pool.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "service": "control-plane", "policy_active": request.app.state.store.active() is not None}


@app.post("/v1/auth/login", tags=["auth"], response_model=TokenResponse, summary="Demo login (no password)")
def login(body: LoginRequest, request: Request) -> TokenResponse:
    """Issues a signed token for a demo identity from identities.json.

    Disabled when DEMO_IDENTITY_ENABLED=false. Never enable in production.
    """
    settings = request.app.state.settings
    if not settings.demo_identity_enabled:
        raise HTTPException(status_code=404, detail="demo identities are disabled")
    identity = request.app.state.identities.get(body.user_id)
    if identity is None:
        raise HTTPException(status_code=404, detail="unknown demo identity")
    token = issue_token(
        {
            "sub": identity["user_id"],
            "name": identity["name"],
            "tenant_id": identity["tenant_id"],
            "school_id": identity["school_id"],
            "roles": identity["roles"],
        },
        settings.identity_secret,
        TOKEN_TTL_SECONDS,
    )
    return TokenResponse(
        access_token=token,
        expires_in=TOKEN_TTL_SECONDS,
        subject_id=identity["user_id"],
        display_name=identity["name"],
        tenant_id=identity["tenant_id"],
        school_id=identity["school_id"],
        roles=identity["roles"],
    )


# ----- registry ------------------------------------------------------------
@app.get("/v1/registry", tags=["registry"], summary="Retrievers, embedding model and generation models")
def registry(request: Request, _claims: dict = Depends(current_claims)) -> dict:
    return request.app.state.registry


# ----- decisions (service-to-service) -------------------------------------
@app.post(
    "/v1/decisions",
    tags=["decisions"],
    response_model=SignedDecision,
    summary="Evaluate and sign a policy decision for the calling subject",
    responses={401: {"description": "Missing or invalid user token or service credentials"}},
)
def decide(
    body: DecisionRequest,
    request: Request,
    claims: dict = Depends(current_claims),
    x_service_identity: str | None = Header(default=None),
    x_service_key: str | None = Header(default=None),
) -> SignedDecision:
    """The subject comes from the verified user token, not from the body.

    A service presenting only its own credential (no user token) is rejected. This blocks
    the confused-deputy case where a service uses its own broad role on behalf of a student.
    """
    settings = request.app.state.settings
    if x_service_identity != SERVICE_IDENTITY or not x_service_key or not hmac.compare_digest(
        x_service_key, settings.service_secret
    ):
        raise HTTPException(status_code=401, detail="service credentials rejected")

    bundle_row = request.app.state.store.resolve_for_tenant(claims["tenant_id"])
    if bundle_row is None:
        raise HTTPException(status_code=503, detail="no active policy bundle")

    bundle = {**bundle_row["content"], "version": bundle_row["version"]}
    decision = evaluate(
        bundle,
        subject=claims,
        request=body,
        registry=request.app.state.registry,
        now=time.time(),
        revoked=request.app.state.store.is_revoked(claims["sub"]),
        high_risk_ttl_seconds=settings.high_risk_ttl_seconds,
    )
    request.app.state.audit.record(
        request_id=body.request_id,
        service_identity=SERVICE_IDENTITY,
        resource=body.resource,
        action=body.action,
        decision="allow" if decision.allow else "deny",
        subject_id=claims["sub"],
        tenant_id=claims["tenant_id"],
        decision_id=decision.decision_id,
        policy_version=decision.policy_version,
        reason_code=decision.reason_code,
        detail={"classification": body.data_classification, "risk_tier": decision.risk_tier},
    )
    return sign_decision(decision, settings.decision_signing_key)


# ----- bundles -------------------------------------------------------------
@app.get("/v1/bundles/template", tags=["bundles"], summary="Example policy bundle document")
def bundle_template(_claims: dict = Depends(require_role("platform_operator"))) -> dict:
    path = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "policy_bundle_v1.json"
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/v1/bundles", tags=["bundles"], summary="List policy bundles (newest first)")
def list_bundles(request: Request, _claims: dict = Depends(current_claims)) -> list[dict]:
    return [_public_bundle(row) for row in request.app.state.store.list_bundles()]


@app.get("/v1/bundles/active", tags=["bundles"], summary="Stable active bundle")
def active_bundle(request: Request, _claims: dict = Depends(current_claims)) -> dict:
    row = request.app.state.store.active()
    if row is None:
        raise HTTPException(status_code=404, detail="no active bundle")
    return _public_bundle(row)


@app.post("/v1/bundles", tags=["bundles"], status_code=201, summary="Create a draft bundle (validated)")
def create_bundle(body: BundleCreate, request: Request, claims: dict = Depends(require_role("platform_operator"))) -> dict:
    try:
        row = request.app.state.store.create_draft(body.content, claims["sub"], request.app.state.registry)
    except BundleError as exc:
        raise _bundle_error(exc) from exc
    request.app.state.audit.record(
        request_id=f"bundle-create-{row['id']}",
        service_identity="control-plane",
        resource=f"policy_bundle:{row['id']}",
        action="bundle.create",
        decision="allow",
        subject_id=claims["sub"],
        policy_version=row["version"],
    )
    return _public_bundle(row)


def _lifecycle(request: Request, bundle_id: int, actor: str, action: str, fn) -> dict:
    try:
        row = fn()
    except BundleError as exc:
        request.app.state.audit.record(
            request_id=f"bundle-{action}-{bundle_id}",
            service_identity="control-plane",
            resource=f"policy_bundle:{bundle_id}",
            action=f"bundle.{action}",
            decision="deny",
            subject_id=actor,
            reason_code=str(exc.status),
            detail={"detail": exc.detail},
        )
        raise _bundle_error(exc) from exc
    request.app.state.audit.record(
        request_id=f"bundle-{action}-{bundle_id}",
        service_identity="control-plane",
        resource=f"policy_bundle:{bundle_id}",
        action=f"bundle.{action}",
        decision="allow",
        subject_id=actor,
        policy_version=row["version"],
        reason_code=row["status"],
    )
    return _public_bundle(row)


@app.post("/v1/bundles/{bundle_id}/submit", tags=["bundles"], summary="Submit a draft for approval")
def submit_bundle(bundle_id: int, request: Request, claims: dict = Depends(require_role("platform_operator"))) -> dict:
    return _lifecycle(request, bundle_id, claims["sub"], "submit", lambda: request.app.state.store.submit(bundle_id, claims["sub"]))


@app.post("/v1/bundles/{bundle_id}/approve", tags=["bundles"], summary="Approve a pending bundle (separation of duties)")
def approve_bundle(bundle_id: int, request: Request, claims: dict = Depends(require_role("policy_approver"))) -> dict:
    """The approver must hold policy_approver and must not be the creator."""
    return _lifecycle(request, bundle_id, claims["sub"], "approve", lambda: request.app.state.store.approve(bundle_id, claims["sub"]))


def _assert_promotable(request: Request, bundle_id: int) -> dict:
    """Promotion gate: the promotion assessment agent must allow the bundle against the active one."""
    candidate = request.app.state.store.get(bundle_id)
    active = request.app.state.store.active()
    result = assess(
        {**candidate["content"], "version": candidate["version"]},
        {**active["content"], "version": active["version"]} if active else None,
        request.app.state.registry,
    )
    if not result["may_promote"]:
        raise HTTPException(status_code=422, detail={"message": "promotion blocked", "errors": result["errors"]})
    return result


@app.get("/v1/bundles/{bundle_id}/assessment", tags=["bundles"], summary="Promotion assessment against the active bundle")
def bundle_assessment(bundle_id: int, request: Request, _claims: dict = Depends(current_claims)) -> dict:
    candidate = request.app.state.store.get(bundle_id)
    active = request.app.state.store.active()
    return assess(
        {**candidate["content"], "version": candidate["version"]},
        {**active["content"], "version": active["version"]} if active else None,
        request.app.state.registry,
    )


@app.post("/v1/bundles/{bundle_id}/canary", tags=["bundles"], summary="Start a canary for selected tenants")
def canary_bundle(bundle_id: int, body: CanaryRequest, request: Request, claims: dict = Depends(require_role("platform_operator"))) -> dict:
    _assert_promotable(request, bundle_id)
    return _lifecycle(
        request,
        bundle_id,
        claims["sub"],
        "canary",
        lambda: request.app.state.store.start_canary(bundle_id, body.tenants, claims["sub"]),
    )


@app.post("/v1/bundles/{bundle_id}/promote", tags=["bundles"], summary="Promote an approved or canary bundle to stable")
def promote_bundle(bundle_id: int, request: Request, claims: dict = Depends(require_role("platform_operator"))) -> dict:
    _assert_promotable(request, bundle_id)
    return _lifecycle(request, bundle_id, claims["sub"], "promote", lambda: request.app.state.store.promote(bundle_id, claims["sub"]))


@app.post("/v1/bundles/rollback", tags=["bundles"], summary="Roll back the canary, or restore the previous stable bundle")
def rollback_bundle(request: Request, claims: dict = Depends(require_role("platform_operator"))) -> dict:
    try:
        row = request.app.state.store.rollback(claims["sub"])
    except BundleError as exc:
        raise _bundle_error(exc) from exc
    request.app.state.audit.record(
        request_id=f"bundle-rollback-{row['id']}",
        service_identity="control-plane",
        resource=f"policy_bundle:{row['id']}",
        action="bundle.rollback",
        decision="allow",
        subject_id=claims["sub"],
        policy_version=row["version"],
        reason_code=row["status"],
    )
    return _public_bundle(row)


# ----- subjects ------------------------------------------------------------
@app.post("/v1/subjects/{subject_id}/revoke", tags=["subjects"], summary="Revoke a subject's entitlements immediately")
def revoke_subject(subject_id: str, body: RevokeRequest, request: Request, claims: dict = Depends(require_role("policy_approver"))) -> dict:
    request.app.state.store.revoke_subject(subject_id, body.reason, claims["sub"])
    request.app.state.audit.record(
        request_id=f"revoke-{subject_id}-{int(time.time())}",
        service_identity="control-plane",
        resource=f"subject:{subject_id}",
        action="subject.revoke",
        decision="allow",
        subject_id=claims["sub"],
        reason_code="REVOKED",
        detail={"reason": body.reason},
    )
    return {"subject_id": subject_id, "revoked": True}


@app.delete("/v1/subjects/{subject_id}/revoke", tags=["subjects"], summary="Restore a revoked subject")
def restore_subject(subject_id: str, request: Request, claims: dict = Depends(require_role("policy_approver"))) -> dict:
    request.app.state.store.restore_subject(subject_id)
    request.app.state.audit.record(
        request_id=f"restore-{subject_id}-{int(time.time())}",
        service_identity="control-plane",
        resource=f"subject:{subject_id}",
        action="subject.restore",
        decision="allow",
        subject_id=claims["sub"],
    )
    return {"subject_id": subject_id, "revoked": False}


# ----- audit ---------------------------------------------------------------
@app.get("/v1/audit/events", tags=["audit"], summary="Recent audit events (newest first)")
def audit_events(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    _claims: dict = Depends(require_role("auditor")),
) -> list[dict]:
    return request.app.state.audit.list_events(limit)


# Keep the response shape consistent for unexpected errors inside the control plane.
@app.exception_handler(Exception)
async def unhandled(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": f"internal error: {type(exc).__name__}"})

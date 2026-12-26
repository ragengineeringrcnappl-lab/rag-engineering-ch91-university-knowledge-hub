"""Typed contracts shared by the control plane and the data plane.

Names follow the PRD (Chapter 91, section 7). Extra fields are documented in
docs/adr/ADR-001-centralized-decision-distributed-enforcement.md.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Classification = Literal["public", "internal", "faculty", "registrar"]


class LoginRequest(BaseModel):
    user_id: str = Field(description="Demo identity id, e.g. stu-amara", examples=["stu-amara"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    subject_id: str
    display_name: str
    tenant_id: str
    school_id: str
    roles: list[str]


class DecisionRequest(BaseModel):
    """Body of POST /v1/decisions. The subject is taken from the verified user token, never from the body."""

    request_id: str
    resource: str = "knowledge_base"
    action: str = "query"
    data_classification: Classification = "public"
    requested_capabilities: list[str] = Field(default_factory=list)


class PolicyDecision(BaseModel):
    decision_id: str
    subject_id: str
    tenant_id: str
    school_id: str
    allow: bool
    policy_version: str
    risk_tier: Literal["low", "high"]
    allowed_retrievers: list[str]
    allowed_classifications: list[Classification]
    allowed_model_ids: list[str]
    max_input_tokens: int
    max_output_tokens: int
    max_cost: float
    issued_at: float
    expires_at: float
    obligations: list[str]
    reason_code: str


class SignedDecision(BaseModel):
    """Integrity-protected decision envelope. The data plane verifies it before any retrieval or cache access."""

    decision: PolicyDecision
    alg: str = "HMAC-SHA256"
    kid: str
    signature: str


class Citation(BaseModel):
    doc_id: str
    title: str
    index_name: str
    classification: str
    chunk_index: int
    score: float


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000, examples=["What are the prerequisites for CS201?"])
    classification: Classification = Field(
        default="public", description="Highest classification the caller wants to search."
    )
    top_k: int = Field(default=4, ge=1, le=10)


class QueryResponse(BaseModel):
    request_id: str
    allowed: bool
    reason_code: str
    decision_id: str | None = None
    policy_version: str | None = None
    decision_source: str | None = Field(
        default=None, description="control_plane | cache | cache_fallback (degraded) | none"
    )
    degraded: bool = False
    degraded_reason: str | None = None
    answer: str | None = None
    model_id: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    index_versions: dict[str, str] = Field(default_factory=dict)
    latency_ms: float


class BundleCreate(BaseModel):
    content: dict[str, Any] = Field(description="Policy bundle document. See GET /v1/bundles/template.")


class CanaryRequest(BaseModel):
    tenants: list[str] = Field(min_length=1, description="Tenants that receive the canary bundle first.")


class RevokeRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


class IngestReport(BaseModel):
    documents_seen: int
    documents_ingested: int
    documents_skipped: int
    chunks_written: int
    embedding_model: str

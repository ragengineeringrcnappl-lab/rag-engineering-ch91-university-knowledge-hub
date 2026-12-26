"""Runtime configuration, loaded from environment variables (12-factor style).

Every secret has a development default so `docker compose up` works out of the box.
`validate()` refuses those defaults when ENVIRONMENT=production.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEV_SECRET_MARKER = "change-me"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    service_name: str
    environment: str
    database_url: str
    identity_secret: str
    decision_signing_key: str
    service_secret: str
    control_plane_url: str
    control_plane_timeout_seconds: float
    decision_ttl_seconds: int
    high_risk_ttl_seconds: int
    cache_max_entries: int
    cache_fresh_seconds: float
    cache_max_staleness_seconds: float
    embedding_model_id: str
    embedding_dimensions: int
    corpus_path: str
    identity_fixture_path: str
    policy_bootstrap_path: str
    ingest_on_start: bool
    demo_identity_enabled: bool

    def validate(self) -> None:
        if self.environment != "production":
            return
        for name, value in (
            ("IDENTITY_SECRET", self.identity_secret),
            ("DECISION_SIGNING_KEY", self.decision_signing_key),
            ("SERVICE_SECRET", self.service_secret),
        ):
            if value == DEV_SECRET_MARKER or len(value) < 32:
                raise RuntimeError(f"{name} must be a strong secret (32+ chars) in production")
        if self.demo_identity_enabled:
            raise RuntimeError("DEMO_IDENTITY_ENABLED must be false in production")


def load_settings() -> Settings:
    settings = Settings(
        service_name=os.getenv("SERVICE_NAME", "data-plane"),
        environment=os.getenv("ENVIRONMENT", "development"),
        database_url=os.getenv("DATABASE_URL", "postgresql://kh:kh@localhost:5432/knowledge_hub"),
        identity_secret=os.getenv("IDENTITY_SECRET", DEV_SECRET_MARKER),
        decision_signing_key=os.getenv("DECISION_SIGNING_KEY", DEV_SECRET_MARKER),
        service_secret=os.getenv("SERVICE_SECRET", DEV_SECRET_MARKER),
        control_plane_url=os.getenv("CONTROL_PLANE_URL", "http://localhost:8001"),
        control_plane_timeout_seconds=float(os.getenv("CONTROL_PLANE_TIMEOUT_SECONDS", "0.5")),
        decision_ttl_seconds=int(os.getenv("DECISION_TTL_SECONDS", "300")),
        high_risk_ttl_seconds=int(os.getenv("HIGH_RISK_TTL_SECONDS", "60")),
        cache_max_entries=int(os.getenv("CACHE_MAX_ENTRIES", "1000")),
        cache_fresh_seconds=float(os.getenv("CACHE_FRESH_SECONDS", "30")),
        cache_max_staleness_seconds=float(os.getenv("CACHE_MAX_STALENESS_SECONDS", "120")),
        embedding_model_id=os.getenv("EMBEDDING_MODEL_ID", "local-hash-1536"),
        embedding_dimensions=int(os.getenv("EMBEDDING_DIMENSIONS", "1536")),
        corpus_path=os.getenv("CORPUS_PATH", "/app/data/fixtures/university_corpus.json"),
        identity_fixture_path=os.getenv("IDENTITY_FIXTURE_PATH", "/app/data/fixtures/identities.json"),
        policy_bootstrap_path=os.getenv("POLICY_BOOTSTRAP_PATH", "/app/data/fixtures/policy_bundle_v1.json"),
        ingest_on_start=_env_bool("INGEST_ON_START", False),
        demo_identity_enabled=_env_bool("DEMO_IDENTITY_ENABLED", True),
    )
    settings.validate()
    return settings

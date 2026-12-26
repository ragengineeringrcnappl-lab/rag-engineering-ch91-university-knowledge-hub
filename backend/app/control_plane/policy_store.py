"""Versioned policy bundle lifecycle and subject revocation, backed by PostgreSQL.

Lifecycle:  draft -> pending_approval -> approved -> canary -> active -> retired | rolled_back

Rules enforced here (not only in the API layer):
  * the approver must differ from the creator (separation of duties);
  * only one active and one canary bundle can exist (partial unique indexes);
  * rollback re-activates the previous bundle inside one transaction, with no data-plane restart.
"""

from __future__ import annotations

import psycopg
from psycopg.types.json import Jsonb

from app.control_plane.bundle_validation import validate_bundle


class BundleError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class PolicyStore:
    def __init__(self, pool):
        self.pool = pool

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _lock_by_id(conn, bundle_id: int) -> dict:
        row = conn.execute("SELECT * FROM control.policy_bundles WHERE id = %s FOR UPDATE", (bundle_id,)).fetchone()
        if row is None:
            raise BundleError(404, f"bundle {bundle_id} not found")
        return row

    @staticmethod
    def _lock_status(conn, status: str) -> dict | None:
        return conn.execute(
            "SELECT * FROM control.policy_bundles WHERE status = %s FOR UPDATE", (status,)
        ).fetchone()

    # ----- lifecycle -----------------------------------------------------
    def create_draft(self, content: dict, actor: str, registry: dict) -> dict:
        errors = validate_bundle(content, registry)
        if errors:
            raise BundleError(422, "; ".join(errors))
        version = content["version"]
        try:
            with self.pool.connection() as conn:
                row = conn.execute(
                    """INSERT INTO control.policy_bundles (version, status, content, created_by)
                       VALUES (%s, 'draft', %s, %s) RETURNING *""",
                    (version, Jsonb(content), actor),
                ).fetchone()
        except psycopg.errors.UniqueViolation as exc:
            raise BundleError(409, f"version '{version}' already exists") from exc
        return row

    def submit(self, bundle_id: int, actor: str) -> dict:
        with self.pool.connection() as conn:
            row = self._lock_by_id(conn, bundle_id)
            if row["status"] != "draft":
                raise BundleError(409, f"only drafts can be submitted (status is {row['status']})")
            if row["created_by"] != actor:
                raise BundleError(403, "only the creator can submit a bundle")
            return conn.execute(
                "UPDATE control.policy_bundles SET status='pending_approval', updated_at=now() WHERE id=%s RETURNING *",
                (bundle_id,),
            ).fetchone()

    def approve(self, bundle_id: int, approver: str) -> dict:
        with self.pool.connection() as conn:
            row = self._lock_by_id(conn, bundle_id)
            if row["status"] != "pending_approval":
                raise BundleError(409, f"bundle is not pending approval (status is {row['status']})")
            if row["created_by"] == approver:
                raise BundleError(403, "separation of duties: the approver must differ from the creator")
            return conn.execute(
                """UPDATE control.policy_bundles
                   SET status='approved', approved_by=%s, updated_at=now() WHERE id=%s RETURNING *""",
                (approver, bundle_id),
            ).fetchone()

    def start_canary(self, bundle_id: int, tenants: list[str], actor: str) -> dict:
        with self.pool.connection() as conn:
            row = self._lock_by_id(conn, bundle_id)
            if row["status"] != "approved":
                raise BundleError(409, f"only approved bundles can be canaried (status is {row['status']})")
            if self._lock_status(conn, "canary") is not None:
                raise BundleError(409, "another canary is already running; promote or roll it back first")
            return conn.execute(
                """UPDATE control.policy_bundles
                   SET status='canary', canary_tenants=%s, updated_at=now() WHERE id=%s RETURNING *""",
                (tenants, bundle_id),
            ).fetchone()

    def promote(self, bundle_id: int, actor: str) -> dict:
        with self.pool.connection() as conn:
            row = self._lock_by_id(conn, bundle_id)
            if row["status"] not in ("approved", "canary"):
                raise BundleError(409, f"only approved or canary bundles can be promoted (status is {row['status']})")
            current = self._lock_status(conn, "active")
            conn.execute(
                "UPDATE control.policy_bundles SET status='retired', updated_at=now() WHERE status='canary' AND id<>%s",
                (bundle_id,),
            )
            if current is not None:
                conn.execute(
                    "UPDATE control.policy_bundles SET status='retired', updated_at=now() WHERE id=%s",
                    (current["id"],),
                )
            return conn.execute(
                """UPDATE control.policy_bundles
                   SET status='active', previous_id=%s, canary_tenants='{}', updated_at=now()
                   WHERE id=%s RETURNING *""",
                (current["id"] if current else None, bundle_id),
            ).fetchone()

    def rollback(self, actor: str) -> dict:
        with self.pool.connection() as conn:
            canary = self._lock_status(conn, "canary")
            if canary is not None:
                return conn.execute(
                    """UPDATE control.policy_bundles
                       SET status='rolled_back', canary_tenants='{}', updated_at=now()
                       WHERE id=%s RETURNING *""",
                    (canary["id"],),
                ).fetchone()
            active = self._lock_status(conn, "active")
            if active is None or active["previous_id"] is None:
                raise BundleError(409, "no previous bundle to roll back to")
            previous = self._lock_by_id(conn, active["previous_id"])
            conn.execute(
                "UPDATE control.policy_bundles SET status='rolled_back', updated_at=now() WHERE id=%s",
                (active["id"],),
            )
            return conn.execute(
                "UPDATE control.policy_bundles SET status='active', updated_at=now() WHERE id=%s RETURNING *",
                (previous["id"],),
            ).fetchone()

    # ----- reads ---------------------------------------------------------
    def list_bundles(self, limit: int = 100) -> list[dict]:
        with self.pool.connection() as conn:
            return conn.execute(
                "SELECT * FROM control.policy_bundles ORDER BY id DESC LIMIT %s", (limit,)
            ).fetchall()

    def get(self, bundle_id: int) -> dict:
        with self.pool.connection() as conn:
            row = conn.execute("SELECT * FROM control.policy_bundles WHERE id=%s", (bundle_id,)).fetchone()
        if row is None:
            raise BundleError(404, f"bundle {bundle_id} not found")
        return row

    def active(self) -> dict | None:
        with self.pool.connection() as conn:
            return conn.execute("SELECT * FROM control.policy_bundles WHERE status='active'").fetchone()

    def resolve_for_tenant(self, tenant_id: str) -> dict | None:
        """Canary bundle for listed tenants, otherwise the stable active bundle."""
        with self.pool.connection() as conn:
            canary = conn.execute(
                "SELECT * FROM control.policy_bundles WHERE status='canary' AND %s = ANY(canary_tenants)",
                (tenant_id,),
            ).fetchone()
            if canary is not None:
                return canary
            return conn.execute("SELECT * FROM control.policy_bundles WHERE status='active'").fetchone()

    # ----- subject revocation --------------------------------------------
    def revoke_subject(self, subject_id: str, reason: str, actor: str) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                """INSERT INTO control.revoked_subjects (subject_id, reason, revoked_by)
                   VALUES (%s, %s, %s)
                   ON CONFLICT (subject_id) DO UPDATE SET reason=EXCLUDED.reason, revoked_by=EXCLUDED.revoked_by,
                   revoked_at=now()""",
                (subject_id, reason, actor),
            )

    def restore_subject(self, subject_id: str) -> None:
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM control.revoked_subjects WHERE subject_id=%s", (subject_id,))

    def is_revoked(self, subject_id: str) -> bool:
        with self.pool.connection() as conn:
            row = conn.execute("SELECT 1 FROM control.revoked_subjects WHERE subject_id=%s", (subject_id,)).fetchone()
        return row is not None

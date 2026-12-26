"""Agent 1 — Identity. Verifies the caller's token locally and extracts the claims every later step relies on."""

from __future__ import annotations

from app.security.tokens import TokenError, verify_token


async def run(state: dict, deps) -> dict:
    try:
        claims = verify_token(state["token"], deps.settings.identity_secret)
    except TokenError as exc:
        return {"allowed": False, "reason_code": "UNAUTHENTICATED", "error": str(exc)}
    return {"claims": claims, "allowed": True, "reason_code": ""}

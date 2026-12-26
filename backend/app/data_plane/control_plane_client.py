"""HTTP client the data plane uses to ask the control plane for a signed decision.

It forwards the caller's own token and presents the service credential. Both are needed:
the control plane derives the subject from the user token, never from the service.
"""

from __future__ import annotations

import httpx

from app.models import SignedDecision


class ControlPlaneUnavailable(Exception):
    """Network failure, timeout or 5xx. Eligible for the degraded-mode fallback."""


class DecisionRejected(Exception):
    """The control plane refused the credentials (401/403). Not eligible for fallback: fail closed."""


class ControlPlaneClient:
    def __init__(self, base_url: str, service_secret: str, timeout_seconds: float, transport=None):
        self._service_secret = service_secret
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout_seconds, transport=transport)

    async def decide(self, *, user_token: str, request_id: str, classification: str) -> SignedDecision:
        try:
            response = await self._client.post(
                "/v1/decisions",
                json={
                    "request_id": request_id,
                    "resource": "knowledge_base",
                    "action": "query",
                    "data_classification": classification,
                    "requested_capabilities": [],
                },
                headers={
                    "Authorization": f"Bearer {user_token}",
                    "X-Service-Identity": "data-plane",
                    "X-Service-Key": self._service_secret,
                },
            )
        except httpx.HTTPError as exc:
            raise ControlPlaneUnavailable(type(exc).__name__) from exc
        if response.status_code in (401, 403):
            raise DecisionRejected(f"control plane returned {response.status_code}")
        if response.status_code >= 500:
            raise ControlPlaneUnavailable(f"control plane returned {response.status_code}")
        response.raise_for_status()
        return SignedDecision.model_validate(response.json())

    async def health(self) -> bool:
        try:
            response = await self._client.get("/health")
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def close(self) -> None:
        await self._client.aclose()

"""Demo identity provider. Reads identities.json and issues signed tokens.

This is a demo only: login needs no password. The API refuses to start with
DEMO_IDENTITY_ENABLED=true when ENVIRONMENT=production. Production should use OIDC.
"""

from __future__ import annotations

import json
from pathlib import Path


def load_identities(path: str) -> dict[str, dict]:
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    return {record["user_id"]: record for record in records}

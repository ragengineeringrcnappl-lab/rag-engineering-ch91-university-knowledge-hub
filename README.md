# University Knowledge Hub — Chapter 91: Enterprise RAG Control Planes and Policy-Driven Orchestration

A multi-school university assistant. Students, faculty, registrars and administrators ask questions over
policy, curriculum and campus knowledge. A **control plane** decides what each caller may access and signs that
decision. **Data-plane services** verify the decision before they retrieve or generate anything. Source: the
Chapter 91 PRD in `../Complete_RAG_Engineering_Chapter_91-100_Project_PRDs/`.

## Run it

Requirements: Docker Desktop (Compose v2). Nothing else is needed for the default offline mode.

```bash
docker compose up --build
```

Wait for the health checks (about 30 s), then open:

| What | URL |
|---|---|
| UI | http://localhost:8090 |
| Control plane Swagger | http://localhost:8011/docs |
| Data plane Swagger | http://localhost:8010/docs |

Host ports were chosen to avoid clashes with other local stacks: control 8011, data 8010, UI 8090, PostgreSQL 5433.
Change them in `docker-compose.yml`, and in `frontend/vite.config.js` if you run the dev server.

Copy `.env.example` to `.env` to change secrets and feature flags. Use 32+ character secrets outside development.

### Demo sign-in
The top bar lists demo identities (no password). Useful ones:
- **Amara Osei** (student, engineering): reads public and internal material.
- **Dr Ada Okafor** (faculty, engineering): also reads faculty notes for her school.
- **Sam Morales** (registrar): reads registrar records.
- **Jordan Chen** (platform operator): drafts policy and runs ingestion. Cannot read content.
- **Priya Patel** (auditor and policy approver): approves bundles and reads the audit trail.

### Tests

```bash
# Unit tests (78) and live end-to-end tests (9) against the running stack
docker compose --profile test run --rm tests
```

Last run: **87 passed** (78 unit, 9 live).

### Isolation evaluation

```bash
python scripts/run_isolation_eval.py      # writes docs/evaluation/isolation-report.{md,json}
```

Result on the fixed 13-query set: **0 unauthorized evidence**, decision accuracy **1.0**, answer coverage **1.0**.

### Outage drill (verified)
1. Warm the cache with a public question (control plane up).
2. Wait 35 s (the 30 s fresh window passes).
3. `docker compose stop control-plane`.
4. Public question: **200, allowed, `decision_source=cache_fallback`, `degraded=true`**.
5. Registrar question: **403, `HIGH_RISK_REQUIRES_CONTROL_PLANE`**.
6. `docker compose start control-plane`: status returns to `normal`.

## Screenshots

**Ask: student question allowed, with the decision, pipeline and citations**
![Allowed answer](docs/screenshots/01-ask-student-allowed.png)

**Ask: faculty-only question denied for a student**
![Denied](docs/screenshots/02-ask-student-denied.png)

**Policy control plane: bundles, registry and maker-checker actions**
![Control plane](docs/screenshots/03-control-plane-bundles.png)

**Audit trail: append-only evidence**
![Audit](docs/screenshots/04-audit-trail.png)

**Ingestion pipeline: stages, counts and verification**
![Ingestion](docs/screenshots/05-ingestion.png)

**API reference: generated from the live OpenAPI documents**
![API reference](docs/screenshots/06-api-reference.png)

**Knowledge Base: About this Project (animated architecture)**
![About](docs/screenshots/07-kb-about.png)

**Knowledge Base: Term Glossary**
![Glossary](docs/screenshots/08-kb-glossary.png)

**Knowledge Base: Tools & Frameworks**
![Tools](docs/screenshots/09-kb-tools.png)

**Knowledge Base: Explain the Code**
![Code](docs/screenshots/10-kb-code.png)

**Check My Understanding: seven questions per topic, with explanations**
![Check my understanding](docs/screenshots/11-check-understanding.png)

Regenerate: `python scripts/take_screenshots.py` (needs Playwright and the stack running).

## Architecture

- **Control plane** (`backend/app/control_plane/`, port 8001): identity login, capability registry, signed policy
  decisions, bundle lifecycle (draft, submit, approve, canary, promote, rollback), subject revocation, audit reads.
- **Data plane** (`backend/app/data_plane/`, port 8000): LangGraph query workflow, enforcement, pgvector retrieval,
  budgeted generation, citation verification, ingestion.
- **Agents** (`backend/app/agents/`, one file each): identity, policy, enforcement, retrieval, generation,
  citation verifier, audit, promotion assessment, ingestion verifier, evaluation.
- **PostgreSQL 17 + pgvector**: schemas `control` (policy, revocation), `data` (documents, chunks), `audit`
  (append-only trigger).
- **Frontend** (`frontend/`): React 18 + Vite, served by nginx, which proxies `/api/control/` and `/api/data/`.

Decision and trade-offs: `docs/adr/ADR-001-centralized-decision-distributed-enforcement.md`.
Azure: `docs/azure-deployment.md` and `deploy/azure/main.bicep`.

### Query path (one request)

identity → policy (cache or control plane) → enforcement (signature, expiry, subject and tenant binding) →
retrieval (pgvector with ACL filters from the decision) → generation (token and cost budgets) → citation
verification → audit. Denied requests stop at the first failing step and are still audited.

## Feature flags (Azure flags)

| Flag | Default | Effect |
|---|---|---|
| `FF_AZURE_EMBEDDINGS_ENABLED` | false | Azure OpenAI `text-embedding-3-large` at 1536 dimensions. Off: offline hashing embedder. |
| `FF_AZURE_CHAT_ENABLED` | false | Azure OpenAI chat deployment for answers. Off: extractive answers with citations. |
| `FF_POLICY_CACHE_ENABLED` | true | Bounded decision cache. |
| `FF_DEGRADED_MODE_ENABLED` | true | Low-risk fallback when the control plane is down. |

Azure settings: `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_EMBEDDING_DEPLOYMENT`, `AZURE_CHAT_DEPLOYMENT`.
Set `EMBEDDING_MODEL_ID=text-embedding-3-large` when the embedding flag is on. The service refuses to start otherwise.

## Knowledge Base (in the UI)

- **About this Project**: summary, goals, personas, PRD acceptance criteria mapped to tests, and the architecture diagram.
- **Term Glossary**: searchable terms used in the code, UI and book.
- **Tools & Frameworks**: each technology, its purpose and where it lives in the code.
- **Explain the Code**: one request traced through 14 steps, each with its file.
- **Check My Understanding** (bottom of the left menu): seven questions for each of the four topics, with explanations.

## Limitations (read before reuse)

- **Synthetic data only.** The corpus describes a fictional university. No real records.
- **Demo identity provider.** Logins need no password. Production must use Microsoft Entra ID (OIDC). The API refuses
  demo identities when `ENVIRONMENT=production`.
- **HMAC decision signing.** Production should use an asymmetric signature with the key in Key Vault (see the ADR).
- **Offline embedder is lexical, not semantic.** It keeps the stack runnable without Azure. Answer quality with
  the extractive answerer is limited. Use Azure flags for real semantic retrieval.
- **Revocation lag.** Up to 30 s while the control plane is reachable (the fresh window), by design.
- **Azure is a template, not a deployment.** `deploy/azure/main.bicep` has not been validated or deployed here (no
  Azure CLI or subscription). The UI container's nginx proxy targets the compose service names, so it would need
  the internal Container Apps FQDNs before the UI can reach the APIs on Azure.
- **Single-replica demo.** In-process decision cache; the control plane has no distributed locking across replicas.
- **Live drift test covers unknown retrievers**, not embedding-model drift. Embedding drift is covered by a unit test
  (`test_model_index_drift_is_rejected_before_promotion`).

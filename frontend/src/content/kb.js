// Knowledge Base content: about, glossary, tools and frameworks, code walkthrough, and quizzes.

export const ABOUT = {
  title: "University Knowledge Hub",
  summary:
    "A multi-school assistant for students, faculty, registrars and administrators. A central control plane decides what each caller may read. Separate data-plane services enforce that decision before any index is searched. Based on Chapter 91 of Complete RAG Engineering (control planes and policy-driven orchestration).",
  goals: [
    "Centralise policy without centralising query execution.",
    "Enforce subject, tenant, school, classification and action at the data plane.",
    "Keep every decision traceable to a policy version and the evidence that produced it.",
    "Fail closed for privileged reads when the control plane is unavailable.",
  ],
  personas: [
    ["Student", "Asks about prerequisites, campus services and their own records."],
    ["Faculty", "Searches course material in their own school, including faculty-only notes."],
    ["Registrar", "Reads academic regulations and restricted case records."],
    ["Platform operator", "Drafts policy bundles, runs ingestion and manages rollout."],
    ["Security auditor", "Approves policy changes and reads the audit trail."],
  ],
  acceptance: [
    ["Positive", "Authorised student retrieves public course rules.", "stu-amara asks EQ-01"],
    ["Negative", "Student cannot retrieve faculty-only exam moderation notes.", "EQ-03"],
    ["Cross-tenant", "A caller from a tenant that is not enabled gets no evidence.", "EQ-09"],
    ["Cache", "Revoked entitlements stop after the fresh window.", "unit test: revocation after fresh window"],
    ["Outage", "High-risk reads fail closed. Low-risk reads use a bounded cache.", "unit tests: degraded mode"],
    ["Drift", "An incompatible model/index pair is rejected before promotion.", "unit test: model/index drift"],
    ["Audit", "Every allow and deny has a row with policy version and reason.", "live test"],
    ["Rollback", "The previous bundle is restored without restarting the data plane.", "live test"],
  ],
  architecture: [
    "Identity: demo tokens are HMAC-signed here; Entra ID (OIDC) in production.",
    "Control plane (FastAPI, :8001): decisions, bundles, approvals, revocation, audit reads.",
    "Data plane (FastAPI, :8000): LangGraph workflow, enforcement, pgvector retrieval, generation.",
    "PostgreSQL 17 with pgvector: three schemas, control, data and audit.",
    "Frontend (React + nginx, :8080): this UI, calling both services through /api/control and /api/data.",
  ],
};

export const GLOSSARY = [
  ["Control plane", "The service that decides and signs access. It never retrieves documents."],
  ["Data plane", "The services that search, generate and return answers. They act only on verified decisions."],
  ["Policy decision", "The control plane's answer for one caller: allow or deny, retrievers, classifications, budgets and expiry."],
  ["Decision envelope", "A decision plus an HMAC signature. Any change to the content invalidates it."],
  ["Enforcement", "The data plane's checks before retrieval: signature, expiry, subject binding, tenant binding, classification."],
  ["Subject binding", "A decision is valid only for the subject it was issued to. Using it for another person is a replay."],
  ["Policy bundle", "A versioned JSON document of roles, permissions, budgets, risk tiers and tenants."],
  ["Maker-checker", "A separation-of-duties rule. The person who creates a bundle cannot approve it."],
  ["Canary", "A bundle that serves only selected tenants before it becomes the stable policy."],
  ["Rollback", "Re-activating the previous stable bundle. The data plane does not restart."],
  ["Capability registry", "The list of retrievers, embedding models and generation models, with their build versions."],
  ["Model/index drift", "An index built with one embedding model is queried with another. Its scores are meaningless."],
  ["Embedding", "A vector that represents the meaning of text. Similar texts have nearby vectors."],
  ["text-embedding-3-large", "Azure OpenAI's large embedding model. It runs at 1536 dimensions here to fit the pgvector HNSW limit."],
  ["pgvector", "A PostgreSQL extension that stores vectors and searches them with <=> (cosine distance)."],
  ["HNSW", "A graph index for approximate nearest-neighbour search. It makes large vector search fast."],
  ["ACL filter", "A WHERE clause that limits search to rows the caller may read. It runs inside the database."],
  ["Classification", "A sensitivity label: public, internal, faculty or registrar."],
  ["Risk tier", "low or high. High-risk decisions have a short TTL and cannot be served from cache during an outage."],
  ["Fresh window", "The period in which a cached decision is used without asking the control plane (30 s by default)."],
  ["Max staleness", "The oldest cached decision that may be used during an outage (120 s by default), for low-risk reads only."],
  ["Degraded mode", "Operating without the control plane, using bounded cached decisions for low-risk reads only."],
  ["Fail closed", "On uncertainty, deny. An outage must never open access."],
  ["Budget", "Limits on input tokens, output tokens and estimated cost per request, taken from the decision."],
  ["Citation", "A reference to the passage an answer used. Only permitted passages can be cited."],
  ["Append-only audit", "Audit rows that the database refuses to update or delete."],
  ["LangGraph", "A library for stateful agent workflows. Here it links the six query stages."],
  ["LangChain", "A library of model, embedding and text-splitting components. Used for Azure models and chunking."],
  ["Ingestion", "Load, validate, chunk, embed and store documents with their access metadata."],
  ["Idempotent", "Running the same step twice gives the same result. Re-ingesting unchanged documents writes nothing."],
  ["RACI", "Responsible, accountable, consulted, informed. Who owns each part of a policy change."],
];

export const TOOLS = [
  { group: "Backend", items: [
    ["Python 3.12", "Runtime for both services.", "backend/Dockerfile"],
    ["FastAPI", "HTTP APIs with generated OpenAPI and Swagger UI.", "app/*/api.py"],
    ["Pydantic v2", "Typed contracts and validation of every request and response.", "app/models.py"],
    ["LangGraph", "Stateful workflow for the query path, one node per agent.", "app/workflows/query_graph.py"],
    ["LangChain", "Azure OpenAI chat and embeddings, and the recursive text splitter.", "app/llm/, app/ingestion/chunking.py"],
    ["psycopg 3 + psycopg-pool", "PostgreSQL driver and connection pooling.", "app/db/, app/*/store.py"],
    ["httpx", "Async client from the data plane to the control plane, with timeouts.", "app/data_plane/control_plane_client.py"],
    ["pytest", "Unit tests (72+) and live end-to-end tests.", "backend/tests/"],
  ]},
  { group: "Data", items: [
    ["PostgreSQL 17", "System of record: policy bundles, audit events, documents and chunks.", "app/db/schema.sql"],
    ["pgvector", "Vector type and HNSW index for embeddings.", "data.chunks"],
  ]},
  { group: "Frontend", items: [
    ["React 18", "Component UI for all pages.", "frontend/src/"],
    ["Vite", "Development server and production build.", "frontend/vite.config.js"],
    ["nginx", "Serves the build and routes /api/control and /api/data to the services.", "frontend/nginx.conf"],
    ["SVG + CSS animation", "Architecture diagram, stepper and count-up. No chart library.", "components/Architecture.jsx"],
  ]},
  { group: "Platform and Azure", items: [
    ["Docker Compose", "One command starts the stack, with a one-shot migration and health checks.", "docker-compose.yml"],
    ["Azure OpenAI", "text-embedding-3-large for embeddings and a chat deployment for answers.", "FF_AZURE_EMBEDDINGS_ENABLED"],
    ["Azure Container Apps", "Hosts the three containers in production.", "deploy/azure/main.bicep"],
    ["Azure Database for PostgreSQL", "Managed PostgreSQL with the vector extension allow-listed.", "deploy/azure/main.bicep"],
    ["Azure feature flags", "FF_* settings switch Azure resources on and off per revision.", "app/feature_flags.py"],
  ]},
];

export const CODE_GUIDE = [
  { title: "1. A question arrives", file: "app/data_plane/api.py", text: "POST /v1/query takes the bearer token and the question, and starts the LangGraph workflow. The response is 200 when allowed and 403 with a reason when denied." },
  { title: "2. Identity", file: "app/agents/identity_agent.py", text: "The token signature and expiry are checked locally with the shared identity secret. Failure returns 401 before any policy work." },
  { title: "3. Policy", file: "app/agents/policy_agent.py", text: "A cache hit inside the fresh window is used directly. Otherwise the agent asks the control plane. If the control plane is down, a low-risk cached decision may be used within the staleness bound. Anything else is denied." },
  { title: "4. The decision engine", file: "app/control_plane/policy_engine.py", text: "A pure function. It takes the subject from the verified token, applies revocation, tenant, role and classification rules, and intersects the permitted retrievers with the registry. Budgets are the minimum across granted roles." },
  { title: "5. Signing", file: "app/security/envelope.py", text: "The decision is serialised canonically and signed with HMAC-SHA256. The data plane recomputes the signature with the same key and rejects any mismatch." },
  { title: "6. Enforcement", file: "app/data_plane/enforcer.py", text: "The data plane checks the signature, the expiry, that the decision belongs to this subject and tenant, and that the classification is allowed. Any failure stops the request before retrieval." },
  { title: "7. Retrieval", file: "app/data_plane/retrieval.py", text: "One SQL statement searches pgvector. Tenant, index, classification, school (plus university-wide documents) and embedding model are all WHERE filters, so the database enforces them." },
  { title: "8. Generation under budget", file: "app/agents/generation_agent.py", text: "Passages are trimmed to the input-token budget. The estimated cost is compared with the decision's max_cost, and generation is blocked if it exceeds it. The model must be on the decision's list." },
  { title: "9. Citation verification", file: "app/agents/citation_verifier_agent.py", text: "Every citation is checked against the decision's indexes and classifications. Citations that fail are dropped, and the answer is withheld if none remain." },
  { title: "10. Audit", file: "app/agents/audit_agent.py", text: "One row per request, allowed or denied. The row holds identifiers, the decision, the reason and a hash of the question. The database trigger blocks any later change." },
  { title: "11. Policy lifecycle", file: "app/control_plane/policy_store.py", text: "Draft, submit, approve, canary, promote and rollback are database transactions. Unique partial indexes guarantee one stable and one canary bundle." },
  { title: "12. Promotion gate", file: "app/agents/promotion_assessment_agent.py", text: "Before a canary or promotion, the candidate is compared with the active bundle. Drift or unknown capabilities block it. New grants of classifications or retrievers require a second review." },
  { title: "13. Ingestion", file: "app/ingestion/pipeline.py", text: "Validate, hash, chunk, embed and upsert in one transaction per document. Unchanged documents are skipped. The ingestion verifier then checks counts and the embedding model." },
  { title: "14. Evaluation", file: "app/agents/evaluation_agent.py", text: "A fixed query set runs against the live data plane. The score counts unauthorised evidence, which must be zero, along with decision accuracy and answer coverage." },
];

export const QUIZZES = {
  about: {
    title: "About this Project",
    questions: [
      { question: "Which service decides whether a caller may read a document?", options: ["The data plane", "The control plane", "The frontend", "The database"], answer: 1, explain: "The control plane decides and signs. The data plane enforces the decision it verifies." },
      { question: "Why does the data plane check a decision even though it came from the control plane?", options: ["The control plane is slow", "A forged, expired, replayed or cross-tenant decision must never reach the index", "Pydantic requires it", "To cache it"], answer: 1, explain: "Enforcement assumes nothing about transport. The signature, expiry and bindings are all checked." },
      { question: "What should happen to a high-risk query when the control plane is down?", options: ["Use any cached decision", "Fail closed", "Retry forever", "Ask the frontend"], answer: 1, explain: "High-risk reads have no fallback. Only low-risk reads may use a bounded cache." },
      { question: "Which student is allowed to see faculty-only exam moderation notes?", options: ["Any student in engineering", "Any student with the right password", "None; the student role grants only public and internal", "Students after graduation"], answer: 2, explain: "The student role lists public and internal. Faculty material needs the faculty role." },
      { question: "What does the cross-tenant acceptance test prove?", options: ["Tenants share one index", "A caller from a tenant that is not enabled receives no evidence", "Tenants can use each other's tokens", "Caching is faster"], answer: 1, explain: "The decision is denied with TENANT_DISABLED, so retrieval never runs." },
      { question: "What is the purpose of the drift acceptance test?", options: ["Measure latency", "Reject a bundle whose index was built with a different embedding model before it is promoted", "Check fonts", "Count documents"], answer: 1, explain: "Scores from different embedding models cannot be compared, so the bundle is blocked." },
      { question: "Which statement about the audit trail is true?", options: ["It stores full question text for debugging", "Rows can be edited by administrators", "Rows are append-only and store a hash of the question, not its text or document content", "It is kept only in memory"], answer: 2, explain: "The database trigger rejects updates and deletes. Hashes keep restricted content out of the trail." },
    ],
  },
  glossary: {
    title: "Term Glossary",
    questions: [
      { question: "What is a decision envelope?", options: ["A paper form", "A decision plus an HMAC signature", "A cache key", "A Swagger page"], answer: 1, explain: "The signature covers the decision content, so any change breaks verification." },
      { question: "What does 'fail closed' mean?", options: ["Close the database", "On uncertainty, deny", "Log out users", "Stop the frontend"], answer: 1, explain: "Uncertainty leads to denial, so an outage cannot open access." },
      { question: "What is a canary bundle?", options: ["A bird", "A bundle that serves only selected tenants before it becomes stable", "A backup file", "A test fixture"], answer: 1, explain: "Canary limits the blast radius of a policy change." },
      { question: "What does maker-checker require?", options: ["Two servers", "The creator cannot approve their own bundle", "Two passwords", "Daily reviews"], answer: 1, explain: "Separation of duties is enforced in the store, not only in the UI." },
      { question: "What does pgvector's <=> operator compute?", options: ["Equality", "Cosine distance between vectors", "A SQL join", "A hash"], answer: 1, explain: "Smaller distance means more similar text." },
      { question: "Why is text-embedding-3-large used at 1536 dimensions here?", options: ["It is cheaper", "The pgvector HNSW index is limited to 2000 dimensions and 1536 fits", "It is the default", "The UI needs it"], answer: 1, explain: "Requesting fewer dimensions keeps the index usable." },
      { question: "What is degraded mode?", options: ["The database is offline", "Operating without the control plane, using bounded cached decisions for low-risk reads only", "A slow screen", "A test mode"], answer: 1, explain: "The response sets degraded=true and gives the reason." },
    ],
  },
  tools: {
    title: "Tools & Frameworks",
    questions: [
      { question: "Which library builds the query workflow as nodes?", options: ["pytest", "LangGraph", "nginx", "Vite"], answer: 1, explain: "LangGraph connects the agents in query_graph.py." },
      { question: "Which component serves the React build and routes /api paths?", options: ["pgvector", "nginx", "psycopg", "httpx"], answer: 1, explain: "frontend/nginx.conf does both." },
      { question: "What does pydantic provide in this project?", options: ["Charts", "Typed, validated request and response models", "Database backups", "Email"], answer: 1, explain: "Every API contract is a pydantic model, which also feeds OpenAPI." },
      { question: "Why is httpx configured with a timeout?", options: ["For style", "So a slow control plane does not block the query path", "To cache responses", "It is required by Docker"], answer: 1, explain: "A timeout turns a slow dependency into a degraded-mode decision." },
      { question: "Which file starts all services in the right order?", options: ["package.json", "docker-compose.yml", "schema.sql", "epub.css"], answer: 1, explain: "Health checks and service_completed_successfully order the migration before the APIs." },
      { question: "What does psycopg-pool provide?", options: ["Email sending", "Reusable database connections", "Image processing", "Token signing"], answer: 1, explain: "Connections are reused instead of opened on every request." },
      { question: "Which feature flag enables Azure chat generation?", options: ["FF_POLICY_CACHE_ENABLED", "FF_AZURE_CHAT_ENABLED", "FF_DEGRADED_MODE_ENABLED", "CACHE_MAX_ENTRIES"], answer: 1, explain: "FF_AZURE_CHAT_ENABLED switches to the Azure OpenAI chat deployment." },
    ],
  },
  code: {
    title: "Explain the Code",
    questions: [
      { question: "Where is the signature checked before retrieval?", options: ["policy_engine.py", "enforcer.py via envelope.py", "retrieval.py", "api.py only"], answer: 1, explain: "enforce() calls verify_envelope() before any search." },
      { question: "Why does the policy engine take the subject from the token and not the request body?", options: ["Bodies are too large", "A caller must not choose their own identity or roles", "It is faster", "FastAPI requires it"], answer: 1, explain: "The subject comes from verified claims, which blocks spoofing." },
      { question: "What does the retrieval SQL filter on?", options: ["Only the question text", "Tenant, index, classification, school plus university-wide, and embedding model", "Only the top score", "Nothing"], answer: 1, explain: "The filters come from the enforced decision, so the database applies the policy." },
      { question: "Which agent blocks an answer whose citations are outside the decision?", options: ["identity_agent", "citation_verifier_agent", "ingestion_agent", "evaluation_agent"], answer: 1, explain: "It runs after generation and before audit." },
      { question: "What does build_registry produce?", options: ["A list of users", "The retrievers, embedding and generation models with build versions", "A Swagger page", "A bundle"], answer: 1, explain: "Bundles may reference only what the registry lists." },
      { question: "Why is the audit table protected by a trigger?", options: ["To speed up inserts", "So rows cannot be updated or deleted after they are written", "To store images", "To rebuild indexes"], answer: 1, explain: "Append-only evidence is part of the acceptance criteria." },
      { question: "What is the role of the LangGraph conditional edges?", options: ["They style the UI", "They send any denied request straight to audit, skipping retrieval and generation", "They cache embeddings", "They rebuild the database"], answer: 1, explain: "_continue_if_allowed routes denials to audit." },
    ],
  },
};

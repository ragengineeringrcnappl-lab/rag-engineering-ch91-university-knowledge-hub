// Thin client for both services. Paths go through the nginx prefixes /api/control and /api/data.
const CONTROL = "/api/control";
const DATA = "/api/data";

async function call(base, path, { method = "GET", token, body } = {}) {
  const headers = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(`${base}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  return { ok: response.ok, status: response.status, data };
}

export const control = {
  login: (user_id) => call(CONTROL, "/v1/auth/login", { method: "POST", body: { user_id } }),
  registry: (token) => call(CONTROL, "/v1/registry", { token }),
  bundles: (token) => call(CONTROL, "/v1/bundles", { token }),
  bundleTemplate: (token) => call(CONTROL, "/v1/bundles/template", { token }),
  createBundle: (token, content) => call(CONTROL, "/v1/bundles", { method: "POST", token, body: { content } }),
  submit: (token, id) => call(CONTROL, `/v1/bundles/${id}/submit`, { method: "POST", token }),
  approve: (token, id) => call(CONTROL, `/v1/bundles/${id}/approve`, { method: "POST", token }),
  assessment: (token, id) => call(CONTROL, `/v1/bundles/${id}/assessment`, { token }),
  canary: (token, id, tenants) => call(CONTROL, `/v1/bundles/${id}/canary`, { method: "POST", token, body: { tenants } }),
  promote: (token, id) => call(CONTROL, `/v1/bundles/${id}/promote`, { method: "POST", token }),
  rollback: (token) => call(CONTROL, "/v1/bundles/rollback", { method: "POST", token }),
  revoke: (token, subject, reason) => call(CONTROL, `/v1/subjects/${subject}/revoke`, { method: "POST", token, body: { reason } }),
  audit: (token) => call(CONTROL, "/v1/audit/events?limit=100", { token }),
  openapi: () => call(CONTROL, "/openapi.json"),
  health: () => call(CONTROL, "/health"),
};

export const data = {
  query: (token, question, classification, top_k = 4) =>
    call(DATA, "/v1/query", { method: "POST", token, body: { question, classification, top_k } }),
  status: () => call(DATA, "/v1/status"),
  documents: (token) => call(DATA, "/v1/documents", { token }),
  ingest: (token) => call(DATA, "/v1/ingest", { method: "POST", token }),
  ingestVerify: (token) => call(DATA, "/v1/ingest/verify", { token }),
  openapi: () => call(DATA, "/openapi.json"),
};

import React, { useEffect, useState } from "react";
import { control } from "../api.js";

// Maker-checker workflow over policy bundles: draft -> submit -> approve -> canary -> promote -> rollback.
export default function Control({ session, canOperate }) {
  const [bundles, setBundles] = useState([]);
  const [registry, setRegistry] = useState(null);
  const [draft, setDraft] = useState("");
  const [message, setMessage] = useState(null);
  const [assessment, setAssessment] = useState({});

  const token = session?.access_token;

  async function refresh() {
    if (!token) return;
    const [b, r] = await Promise.all([control.bundles(token), control.registry(token)]);
    if (b.ok) setBundles(b.data);
    if (r.ok) setRegistry(r.data);
  }

  useEffect(() => { refresh(); }, [token]);

  async function loadTemplate() {
    const res = await control.bundleTemplate(token);
    if (res.ok) setDraft(JSON.stringify(res.data, null, 2));
    else setMessage({ ok: false, text: res.data?.detail || "template unavailable" });
  }

  async function run(label, fn) {
    const res = await fn();
    const detail = res.data?.detail;
    setMessage({
      ok: res.ok,
      text: res.ok ? `${label}: done` : `${label} refused (${res.status}): ${typeof detail === "string" ? detail : JSON.stringify(detail)}`,
    });
    await refresh();
  }

  async function assess(id) {
    const res = await control.assessment(token, id);
    setAssessment({ ...assessment, [id]: res.data });
  }

  const readOnly = !canOperate;

  return (
    <section>
      <header className="page-head">
        <h1>Policy control plane</h1>
        <p>Policy changes follow maker-checker rules. The creator cannot approve their own bundle, and a bundle with
          model or index drift cannot be promoted.</p>
      </header>

      {message && <div className={`banner ${message.ok ? "ok" : "warn"}`}>{message.text}</div>}

      <div className="grid-2">
        <div className="card">
          <h3>Capability registry</h3>
          {registry ? (
            <>
              <div className="chips">
                {Object.entries(registry.indexes).map(([name, idx]) => (
                  <span key={name} className="chip">{name} · v{idx.version} · {idx.embedding_model}</span>
                ))}
              </div>
              <div className="chips">
                {Object.keys(registry.models).map((m) => <span key={m} className="chip subtle">{m}</span>)}
              </div>
            </>
          ) : <p className="muted">Sign in to load the registry.</p>}
        </div>

        <div className="card">
          <h3>New draft</h3>
          {readOnly && <p className="muted">Only platform operators can create drafts. Sign in as Jordan Chen.</p>}
          <button className="ghost" onClick={loadTemplate} disabled={readOnly || !token}>Load current template</button>
          <textarea className="json-input" value={draft} onChange={(e) => setDraft(e.target.value)} rows={8} aria-label="bundle json" />
          <button className="primary" disabled={readOnly || !draft.trim()}
            onClick={() => {
              let content;
              try { content = JSON.parse(draft); } catch { setMessage({ ok: false, text: "Draft is not valid JSON" }); return; }
              run("Create draft", () => control.createBundle(token, content));
            }}>Create draft</button>
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h3>Bundles</h3>
          <button className="ghost" onClick={refresh}>Refresh</button>
          <button className="danger" disabled={readOnly} onClick={() => run("Rollback", () => control.rollback(token))}>Roll back</button>
        </div>
        <table>
          <thead>
            <tr><th>id</th><th>version</th><th>status</th><th>created by</th><th>approved by</th><th>actions</th></tr>
          </thead>
          <tbody>
            {bundles.map((b) => (
              <tr key={b.id} className={`row-${b.status}`}>
                <td>{b.id}</td>
                <td className="mono">{b.version}</td>
                <td><span className={`status ${b.status}`}>{b.status}</span></td>
                <td>{b.created_by}</td>
                <td>{b.approved_by || "—"}</td>
                <td className="actions">
                  {b.status === "draft" && <button disabled={readOnly} onClick={() => run("Submit", () => control.submit(token, b.id))}>Submit</button>}
                  {b.status === "pending_approval" && (
                    <button disabled={!session?.roles.includes("policy_approver")} onClick={() => run("Approve", () => control.approve(token, b.id))}>Approve</button>
                  )}
                  {b.status === "approved" && (
                    <>
                      <button disabled={readOnly} onClick={() => assess(b.id)}>Assess</button>
                      <button disabled={readOnly} onClick={() => run("Promote", () => control.promote(token, b.id))}>Promote</button>
                    </>
                  )}
                  {assessment[b.id] && (
                    <div className={`assessment ${assessment[b.id].may_promote ? "ok" : "warn"}`}>
                      {assessment[b.id].may_promote ? "may promote" : "blocked"}
                      {assessment[b.id].review_required && " · second review required"}
                      <ul>
                        {[...assessment[b.id].errors, ...assessment[b.id].changes].map((line) => <li key={line}>{line}</li>)}
                      </ul>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

import React, { useState } from "react";
import { data } from "../api.js";
import Pipeline from "../components/Pipeline.jsx";
import Counter from "../components/Counter.jsx";

const STEPS = [
  { key: "identity", label: "Identity", sub: "verify token" },
  { key: "policy", label: "Policy", sub: "signed decision" },
  { key: "enforce", label: "Enforce", sub: "bind + check" },
  { key: "retrieve", label: "Retrieve", sub: "ACL-filtered pgvector" },
  { key: "generate", label: "Generate", sub: "budgeted answer" },
  { key: "verify", label: "Verify citations", sub: "permitted only" },
  { key: "audit", label: "Audit", sub: "evidence row" },
];

const EXAMPLES = [
  "What are the prerequisites for enrolling in a course?",
  "What are the library opening hours?",
  "Explain the CS101 exam moderation adjustment for question four",
  "What is the outcome of appeal case 2026-114?",
  "How are students classified for degrees?",
];

export default function Ask({ session }) {
  const [question, setQuestion] = useState(EXAMPLES[0]);
  const [classification, setClassification] = useState("public");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [stage, setStage] = useState(-1);

  async function ask(e) {
    e?.preventDefault();
    if (!session) return;
    setBusy(true);
    setResult(null);
    // Visual stepper: the stages animate while the request is in flight.
    let i = 0;
    const timer = setInterval(() => { i = Math.min(i + 1, STEPS.length - 1); setStage(i); }, 260);
    setStage(0);
    const res = await data.query(session.access_token, question, classification);
    clearInterval(timer);
    setStage(res.ok ? STEPS.length : res.data?.reason_code ? STEPS.length - 1 : STEPS.length - 1);
    setResult(res);
    setBusy(false);
  }

  const body = result?.data;
  const failedIndex = result && !result.ok ? STEPS.length - 1 : -1;

  return (
    <section>
      <header className="page-head">
        <h1>Ask the knowledge base</h1>
        <p>Each question passes through a signed policy decision. You only see sources your role and school may read.</p>
      </header>

      <form className="card ask" onSubmit={ask}>
        <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={2} maxLength={1000} aria-label="question" />
        <div className="ask-row">
          <select value={classification} onChange={(e) => setClassification(e.target.value)} aria-label="classification">
            <option value="public">public</option>
            <option value="internal">internal</option>
            <option value="faculty">faculty</option>
            <option value="registrar">registrar</option>
          </select>
          <button className="primary" disabled={busy || !session}>{busy ? "Checking policy…" : "Ask"}</button>
          {!session && <span className="chip warn">Sign in from the top bar first</span>}
        </div>
        <div className="examples">
          {EXAMPLES.map((ex) => (
            <button type="button" key={ex} className="example" onClick={() => setQuestion(ex)}>{ex}</button>
          ))}
        </div>
      </form>

      <div className="grid-2">
        <div className="card">
          <h3>Pipeline</h3>
          <Pipeline steps={STEPS} activeIndex={busy ? stage : result ? (result.ok ? STEPS.length : failedIndex) : -1} failedIndex={failedIndex} />
        </div>

        <div className="card">
          <h3>Decision</h3>
          {!body && !busy && <p className="muted">Ask a question to see the decision and evidence.</p>}
          {body && (
            <div className="decision">
              <div className={`verdict ${body.allowed ? "allow" : "deny"}`}>
                {body.allowed ? "ALLOWED" : "DENIED"} <span className="reason">{body.reason_code}</span>
              </div>
              <dl>
                <dt>policy version</dt><dd>{body.policy_version || "—"}</dd>
                <dt>decision id</dt><dd className="mono">{body.decision_id || "—"}</dd>
                <dt>decision source</dt><dd>{body.decision_source || "—"}</dd>
                <dt>model</dt><dd>{body.model_id || "—"}</dd>
                <dt>latency</dt><dd><Counter value={Math.round(body.latency_ms)} suffix=" ms" /></dd>
              </dl>
              {body.degraded && (
                <div className="banner warn">
                  Degraded mode: {body.degraded_reason}. Only low-risk classifications may use cached decisions.
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {body?.allowed && (
        <div className="card answer">
          <h3>Answer</h3>
          <p className="answer-text">{body.answer}</p>
          {body.citations.length > 0 && (
            <>
              <h4>Citations</h4>
              <ul className="citations">
                {body.citations.map((c, i) => (
                  <li key={c.doc_id + c.chunk_index} style={{ animationDelay: `${i * 80}ms` }}>
                    <span className="qnum">{i + 1}</span>
                    <div>
                      <div className="cite-title">{c.title}</div>
                      <div className="muted small">{c.doc_id} · {c.index_name} · {c.classification} · score {c.score}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      {body && !body.allowed && (
        <div className="card deny-card">
          <h3>Nothing was retrieved</h3>
          <p>The request was stopped before any index was searched. The denial is recorded in the audit trail.</p>
        </div>
      )}

      {body && (
        <details className="card">
          <summary>Raw response (JSON)</summary>
          <pre className="json">{JSON.stringify(body, null, 2)}</pre>
        </details>
      )}
    </section>
  );
}

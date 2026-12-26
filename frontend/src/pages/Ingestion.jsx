import React, { useEffect, useState } from "react";
import { data } from "../api.js";
import Pipeline from "../components/Pipeline.jsx";
import Counter from "../components/Counter.jsx";

const STAGES = [
  { key: "load", label: "Load and validate", sub: "schema + registry" },
  { key: "chunk", label: "Chunk", sub: "LangChain splitter" },
  { key: "embed", label: "Embed", sub: "text-embedding-3-large" },
  { key: "upsert", label: "Upsert", sub: "documents + chunks" },
  { key: "verify", label: "Verify", sub: "counts + model match" },
];

export default function Ingestion({ session, canOperate }) {
  const [docs, setDocs] = useState([]);
  const [report, setReport] = useState(null);
  const [verify, setVerify] = useState(null);
  const [stage, setStage] = useState(-1);
  const [error, setError] = useState("");

  const token = session?.access_token;

  async function refresh() {
    if (!token || !canOperate) return;
    const res = await data.documents(token);
    if (res.ok) setDocs(res.data);
    const v = await data.ingestVerify(token);
    if (v.ok) setVerify(v.data);
  }

  useEffect(() => { refresh(); }, [token, canOperate]);

  async function run() {
    setError("");
    setStage(0);
    const timer = setInterval(() => setStage((s) => Math.min(s + 1, STAGES.length - 1)), 350);
    const res = await data.ingest(token);
    clearInterval(timer);
    setStage(STAGES.length);
    if (res.ok) setReport(res.data);
    else setError(typeof res.data?.detail === "string" ? res.data.detail : JSON.stringify(res.data));
    await refresh();
  }

  return (
    <section>
      <header className="page-head">
        <h1>Ingestion pipeline</h1>
        <p>Idempotent. Unchanged documents are skipped by content hash. Changed documents replace their chunks in one transaction.</p>
      </header>

      <div className="grid-2">
        <div className="card">
          <h3>Stages</h3>
          <Pipeline steps={STAGES} activeIndex={stage} />
          <button className="primary" disabled={!canOperate} onClick={run}>Run ingestion</button>
          {!canOperate && <p className="muted small">Sign in as Jordan Chen (platform operator) to run ingestion.</p>}
          {error && <div className="banner warn">{error}</div>}
        </div>
        <div className="card">
          <h3>Last run</h3>
          {report ? (
            <div className="stats">
              <div><Counter value={report.documents_seen} /><span>documents</span></div>
              <div><Counter value={report.documents_ingested} /><span>ingested</span></div>
              <div><Counter value={report.documents_skipped} /><span>skipped</span></div>
              <div><Counter value={report.chunks_written} /><span>chunks</span></div>
            </div>
          ) : <p className="muted">No run in this session yet.</p>}
          {verify && (
            <div className={`banner ${verify.ok ? "ok" : "warn"}`}>
              {verify.ok ? "Verification passed: chunk counts match and every chunk uses the active embedding model." : verify.problems.join("; ")}
            </div>
          )}
        </div>
      </div>

      <div className="card table-wrap">
        <h3>Documents</h3>
        <table>
          <thead><tr><th>doc</th><th>title</th><th>index</th><th>school</th><th>classification</th><th>chunks</th><th>index version</th></tr></thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.doc_id} className="fade-in">
                <td className="mono">{d.doc_id}</td>
                <td>{d.title}</td>
                <td>{d.index_name}</td>
                <td>{d.school_id}</td>
                <td><span className={`status ${d.classification === "public" ? "active" : "retired"}`}>{d.classification}</span></td>
                <td>{d.chunk_count}</td>
                <td className="mono small">{d.index_version}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

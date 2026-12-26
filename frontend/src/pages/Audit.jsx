import React, { useEffect, useState } from "react";
import { control } from "../api.js";

export default function Audit({ session, canAudit }) {
  const [events, setEvents] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!session || !canAudit) return;
    control.audit(session.access_token).then((res) => {
      if (res.ok) setEvents(res.data);
      else setError(res.data?.detail || "could not load");
    });
  }, [session, canAudit]);

  return (
    <section>
      <header className="page-head">
        <h1>Audit trail</h1>
        <p>Append-only evidence. Rows hold identifiers, decisions and reasons. Question text and document content are never stored; only a SHA-256 of the question.</p>
      </header>
      {!canAudit && <div className="banner warn">Sign in as an auditor (Priya Patel) to read the trail.</div>}
      {error && <div className="banner warn">{error}</div>}
      <div className="card table-wrap">
        <table>
          <thead>
            <tr><th>time</th><th>service</th><th>action</th><th>decision</th><th>reason</th><th>subject</th><th>policy</th><th>question hash</th></tr>
          </thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id} className="fade-in">
                <td className="mono small">{new Date(e.event_time).toLocaleTimeString()}</td>
                <td>{e.service_identity}</td>
                <td>{e.action}</td>
                <td><span className={`status ${e.decision === "allow" ? "active" : "rolled_back"}`}>{e.decision}</span></td>
                <td className="mono small">{e.reason_code}</td>
                <td>{e.subject_id || "—"}</td>
                <td className="mono small">{e.policy_version || "—"}</td>
                <td className="mono small">{e.question_sha256 ? e.question_sha256.slice(0, 12) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

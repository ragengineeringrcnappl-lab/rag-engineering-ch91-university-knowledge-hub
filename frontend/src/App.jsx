import React, { useState } from "react";
import { control } from "./api.js";
import Ask from "./pages/Ask.jsx";
import Control from "./pages/Control.jsx";
import Audit from "./pages/Audit.jsx";
import Ingestion from "./pages/Ingestion.jsx";
import ApiReference from "./pages/ApiReference.jsx";
import KnowledgeBase from "./pages/KnowledgeBase.jsx";
import CheckUnderstanding from "./pages/CheckUnderstanding.jsx";

export const DEMO_USERS = [
  { id: "stu-amara", label: "Amara Osei · Student (Engineering)" },
  { id: "stu-ben", label: "Ben Walker · Student (Business)" },
  { id: "fac-okafor", label: "Dr Ada Okafor · Faculty (Engineering)" },
  { id: "fac-lin", label: "Prof Mei Lin · Faculty (Business)" },
  { id: "reg-morales", label: "Sam Morales · Registrar" },
  { id: "op-chen", label: "Jordan Chen · Platform operator" },
  { id: "aud-patel", label: "Priya Patel · Auditor and policy approver" },
  { id: "stu-other", label: "Partner-university student (tenant not enabled)" },
];

const MENU = [
  { key: "ask", label: "Ask the knowledge base", icon: "◎" },
  { key: "control", label: "Policy control plane", icon: "⛨" },
  { key: "audit", label: "Audit trail", icon: "☰" },
  { key: "ingest", label: "Ingestion pipeline", icon: "⇊" },
  { key: "api", label: "API reference", icon: "</>" },
];

const KB_MENU = [
  { key: "kb-about", label: "About this Project", icon: "ⓘ" },
  { key: "kb-glossary", label: "Term Glossary", icon: "Aa" },
  { key: "kb-tools", label: "Tools & Frameworks", icon: "⚙" },
  { key: "kb-code", label: "Explain the Code", icon: "{ }" },
];

export default function App() {
  const [view, setView] = useState("ask");
  const [userId, setUserId] = useState("stu-amara");
  const [session, setSession] = useState(null);
  const [loginError, setLoginError] = useState("");
  const [menuOpen, setMenuOpen] = useState(true);

  async function signIn(id) {
    setUserId(id);
    const res = await control.login(id);
    if (res.ok) {
      setSession(res.data);
      setLoginError("");
    } else {
      setSession(null);
      setLoginError(res.data?.detail || "login failed");
    }
  }

  const roles = session?.roles || [];
  const canOperate = roles.includes("platform_operator");
  const canAudit = roles.includes("auditor");

  function Item({ item }) {
    const active = view === item.key;
    return (
      <button className={`nav-item ${active ? "active" : ""}`} onClick={() => setView(item.key)}>
        <span className="nav-icon">{item.icon}</span>
        <span>{item.label}</span>
      </button>
    );
  }

  const kbActive = KB_MENU.some((k) => k.key === view);

  return (
    <div className={`shell ${menuOpen ? "" : "collapsed"}`}>
      <aside className="sidebar">
        <div className="brand">
          <div className="logo">UKH</div>
          <div>
            <div className="brand-title">University Knowledge Hub</div>
            <div className="brand-sub">Chapter 91 · Control plane</div>
          </div>
        </div>

        <nav className="menu">
          <div className="menu-label">Workspace</div>
          {MENU.map((item) => <Item key={item.key} item={item} />)}

          <div className="menu-label">Knowledge Base</div>
          <div className={`kb-group ${kbActive ? "open" : ""}`}>
            {KB_MENU.map((item) => <Item key={item.key} item={item} />)}
          </div>
        </nav>

        <div className="menu-bottom">
          <button className={`nav-item ${view === "check" ? "active" : ""}`} onClick={() => setView("check")}>
            <span className="nav-icon">✓</span>
            <span>Check My Understanding</span>
          </button>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <button className="ghost" onClick={() => setMenuOpen(!menuOpen)} aria-label="toggle menu">☰</button>
          <div className="signin">
            <select value={userId} onChange={(e) => signIn(e.target.value)} aria-label="demo identity">
              {DEMO_USERS.map((u) => <option key={u.id} value={u.id}>{u.label}</option>)}
            </select>
            {session ? (
              <span className="chip">
                {session.display_name} · {roles.join(", ")} · {session.tenant_id}/{session.school_id}
              </span>
            ) : (
              <span className="chip warn">{loginError || "signing in…"}</span>
            )}
            <span className="chip subtle">
              <a href="http://localhost:8011/docs" target="_blank" rel="noreferrer">Control Swagger</a>
            </span>
            <span className="chip subtle">
              <a href="http://localhost:8010/docs" target="_blank" rel="noreferrer">Data Swagger</a>
            </span>
          </div>
        </header>

        <main className="content" key={view}>
          {view === "ask" && <Ask session={session} />}
          {view === "control" && <Control session={session} canOperate={canOperate} />}
          {view === "audit" && <Audit session={session} canAudit={canAudit} />}
          {view === "ingest" && <Ingestion session={session} canOperate={canOperate} />}
          {view === "api" && <ApiReference />}
          {view.startsWith("kb-") && <KnowledgeBase section={view} onNavigate={setView} />}
          {view === "check" && <CheckUnderstanding />}
        </main>
      </div>
    </div>
  );
}

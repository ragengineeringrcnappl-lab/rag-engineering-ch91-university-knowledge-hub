import React from "react";

// Animated architecture diagram. Packets travel along the paths; the control plane never sits on the
// retrieval path itself, only on the decision path.
export default function Architecture() {
  return (
    <svg className="arch" viewBox="0 0 900 340" role="img" aria-label="Control plane and data plane architecture">
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="#64748b" />
        </marker>
        <linearGradient id="cp" x1="0" x2="1"><stop offset="0" stopColor="#6366f1" /><stop offset="1" stopColor="#8b5cf6" /></linearGradient>
        <linearGradient id="dp" x1="0" x2="1"><stop offset="0" stopColor="#0ea5e9" /><stop offset="1" stopColor="#14b8a6" /></linearGradient>
      </defs>

      <rect x="20" y="20" width="400" height="300" rx="18" className="zone" />
      <text x="40" y="50" className="zone-label">CONTROL PLANE · :8001</text>
      <rect x="480" y="20" width="400" height="300" rx="18" className="zone" />
      <text x="500" y="50" className="zone-label">DATA PLANE · :8000</text>

      <g className="node"><rect x="50" y="80" width="150" height="56" rx="12" fill="url(#cp)" /><text x="125" y="104" textAnchor="middle">Identity</text><text x="125" y="122" textAnchor="middle" className="sub">signed tokens</text></g>
      <g className="node"><rect x="230" y="80" width="170" height="56" rx="12" fill="url(#cp)" /><text x="315" y="104" textAnchor="middle">Policy decision</text><text x="315" y="122" textAnchor="middle" className="sub">signs envelope</text></g>
      <g className="node"><rect x="50" y="180" width="150" height="56" rx="12" fill="url(#cp)" /><text x="125" y="204" textAnchor="middle">Bundles &amp; approvals</text><text x="125" y="222" textAnchor="middle" className="sub">separation of duties</text></g>
      <g className="node"><rect x="230" y="180" width="170" height="56" rx="12" fill="url(#cp)" /><text x="315" y="204" textAnchor="middle">Audit (append-only)</text><text x="315" y="222" textAnchor="middle" className="sub">no payloads</text></g>

      <g className="node"><rect x="500" y="80" width="130" height="56" rx="12" fill="url(#dp)" /><text x="565" y="104" textAnchor="middle">Gateway</text><text x="565" y="122" textAnchor="middle" className="sub">LangGraph</text></g>
      <g className="node"><rect x="650" y="80" width="200" height="56" rx="12" fill="url(#dp)" /><text x="750" y="104" textAnchor="middle">Enforcement</text><text x="750" y="122" textAnchor="middle" className="sub">verify before retrieval</text></g>
      <g className="node"><rect x="500" y="180" width="130" height="56" rx="12" fill="url(#dp)" /><text x="565" y="204" textAnchor="middle">pgvector</text><text x="565" y="222" textAnchor="middle" className="sub">ACL-filtered</text></g>
      <g className="node"><rect x="650" y="180" width="200" height="56" rx="12" fill="url(#dp)" /><text x="750" y="204" textAnchor="middle">Generate + cite</text><text x="750" y="222" textAnchor="middle" className="sub">Azure or extractive</text></g>

      <path id="p1" d="M200 108 L230 108" className="edge" markerEnd="url(#arrow)" />
      <path id="p2" d="M400 108 L500 108" className="edge cross" markerEnd="url(#arrow)" />
      <path id="p3" d="M630 108 L650 108" className="edge" markerEnd="url(#arrow)" />
      <path id="p4" d="M750 136 L750 180" className="edge" markerEnd="url(#arrow)" />
      <path id="p5" d="M650 208 L630 208" className="edge" markerEnd="url(#arrow)" />
      <path id="p6" d="M500 208 L400 208" className="edge cross" markerEnd="url(#arrow)" />
      <path id="p7" d="M315 136 L315 180" className="edge" markerEnd="url(#arrow)" />

      <circle r="5" className="packet"><animateMotion dur="3.2s" repeatCount="indefinite"><mpath href="#p2" /></animateMotion></circle>
      <circle r="5" className="packet alt"><animateMotion dur="3.2s" begin="1.6s" repeatCount="indefinite"><mpath href="#p6" /></animateMotion></circle>
      <circle r="5" className="packet"><animateMotion dur="4s" repeatCount="indefinite"><mpath href="#p1" /></animateMotion></circle>

      <text x="450" y="330" textAnchor="middle" className="caption">Dashed arrows cross the zones: the decision request goes up and the signed envelope comes back. Retrieval never calls the control plane.</text>
    </svg>
  );
}

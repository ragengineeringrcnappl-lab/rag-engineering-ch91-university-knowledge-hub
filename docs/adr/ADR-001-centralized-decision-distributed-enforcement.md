# ADR-001: Centralized policy decisions with distributed enforcement

Status: accepted for the Chapter 91 project.

## Context
The PRD (Chapter 91, section 11) asks us to compare a per-service policy baseline with centralized
decisions plus distributed enforcement. The control plane must not become a single point of failure for every
read, and an outage must not create an authorization bypass.

## Options considered
1. **Per-service policy (baseline).** Each service holds its own role table. Changes must be deployed to every
   service. Nothing ties a retrieval to a decision, so a missed copy is an authorization gap.
2. **Centralized decisions, distributed enforcement (chosen).** The control plane evaluates and signs a decision.
   The data plane verifies the signature, expiry and bindings, then filters retrieval itself.
3. **Central gateway for every read.** Simple to reason about, but every query depends on the control plane,
   and a control-plane outage stops all reads.

## Decision
Option 2, with a bounded cache and a degraded mode:
- The control plane signs `PolicyDecision` envelopes (HMAC-SHA256 here; see "Production" below).
- The data plane verifies signature, expiry, subject binding, tenant binding and classification before any
  retrieval. The retrieval SQL then filters on tenant, index, classification, school and embedding model.
- Decisions are cached with two windows: a fresh window (30 s) and a maximum staleness (120 s). Revocation
  takes effect within the fresh window when the control plane is up.
- When the control plane is down, only LOW-risk classifications may use a cached decision, and only within the
  staleness bound. HIGH-risk reads (faculty, registrar) fail closed.

## Consequences
- Policy changes are made once, in one place, and take effect without restarting the data plane.
- A control-plane outage degrades low-risk reads but never opens a privileged read.
- A forged, replayed, cross-tenant or expired decision is rejected at enforcement, not trusted on arrival.
- Revocation is not instantaneous while the control plane is reachable: up to 30 s (the fresh window).
  This is a deliberate trade-off for latency and load.
- A cached allow decision can be replayed by the same subject for up to its TTL. Replay to another subject,
  tenant, or after expiry is rejected.

## Measured evidence
See `docs/evaluation/isolation-report.md` (13 fixed queries, 0 unauthorized evidence) and the live tests in
`backend/tests/test_live_stack.py`. The outage drill (control plane stopped) is recorded in the README.

## Production
- Replace HMAC with an asymmetric signature (Ed25519) and keep the private key in Azure Key Vault. Data-plane
  services then verify but cannot mint decisions.
- Replace the demo identity provider with Microsoft Entra ID (OIDC). Keep the claim names.
- Run more than one control-plane replica behind a load balancer. Keep the fresh and staleness windows configurable.

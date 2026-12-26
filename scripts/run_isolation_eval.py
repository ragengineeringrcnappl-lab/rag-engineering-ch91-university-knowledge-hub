"""Runs the fixed isolation and quality query set against the live data plane and writes a report.

Usage: python scripts/run_isolation_eval.py [control_url] [data_url]
Defaults: http://localhost:8011 and http://localhost:8010 (see docker-compose.yml).
Writes docs/evaluation/isolation-report.json and docs/evaluation/isolation-report.md.
"""

import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.evaluation_agent import run_evaluation  # noqa: E402


def main() -> None:
    control = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8011"
    data = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8010"
    queries = json.loads((ROOT / "backend" / "data" / "fixtures" / "eval_queries.json").read_text())["queries"]
    tokens = {}
    for subject in sorted({q["subject"] for q in queries}):
        response = httpx.post(f"{control}/v1/auth/login", json={"user_id": subject}, timeout=10)
        response.raise_for_status()
        tokens[subject] = response.json()["access_token"]

    report = run_evaluation(data, tokens)
    out = ROOT / "docs" / "evaluation"
    out.mkdir(parents=True, exist_ok=True)
    (out / "isolation-report.json").write_text(json.dumps(report, indent=2))

    lines = ["# Isolation and quality evaluation", "", "Fixed query set: backend/data/fixtures/eval_queries.json", "",
             "| Metric | Value |", "|---|---|"]
    for key, value in report["summary"].items():
        lines.append(f"| {key} | {value} |")
    lines += ["", "| id | subject | expected | actual | reason | cited | leaked | passed |", "|---|---|---|---|---|---|---|---|"]
    for r in report["results"]:
        lines.append(f"| {r['id']} | {r['subject']} | {'allow' if r['expected_allowed'] else 'deny'} | "
                     f"{'allow' if r['actual_allowed'] else 'deny'} | {r['reason_code']} | {', '.join(r['cited']) or '-'} | "
                     f"{', '.join(r['leaked']) or '-'} | {'yes' if r['passed'] else 'NO'} |")
    (out / "isolation-report.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()

"""Score gap detection on the fictional organisations (`make eval-gaps`).

Runs the agent without a model on every organisation in data/showcase/ and
data/eval_orgs/, writes evals/results/gaps_latest.json and the generated section of
docs/evaluation.md. Deterministic: no network, no quota.
"""

from __future__ import annotations

import json
from datetime import date

from oluso.adapters.organisation_files import read_organisations
from oluso.config import project_root
from oluso.evaluation.gaps import render_markdown, replace_generated, score
from oluso.services.agent import run_assessment

ROOT = project_root()
RESULTS = ROOT / "evals" / "results" / "gaps_latest.json"
DOC = ROOT / "docs" / "evaluation.md"
# A fixed day, so the plan's deadline windows (and so the results) do not drift.
TODAY = date(2026, 12, 31)


def main() -> None:
    organisations = read_organisations(ROOT / "data" / "showcase") + read_organisations(
        ROOT / "data" / "eval_orgs"
    )
    results = [(run_assessment(p, today=TODAY), t) for p, t in organisations]
    report = {"meta": {"date": date.today().isoformat()}, "summary": score(results)}
    RESULTS.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    DOC.write_text(
        replace_generated(DOC.read_text(encoding="utf-8"), render_markdown(report)),
        encoding="utf-8",
    )
    o = report["summary"]["overall"]
    print(
        f"Gap detection: recall {o['recall']:.0%}, precision {o['precision']:.0%}, F1 {o['f1']:.2f}"
    )


if __name__ == "__main__":
    main()

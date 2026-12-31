"""Pre-compute the showcase readiness reports (`make showcase-reports`).

Writes data/showcase_reports/<id>.json for the four showcase organisations, so the
public demo opens them with no API call (brief Section 3.2). By default the agent runs
without a model and Explain uses the register's wording; `--use-model` lets Explain
write each gap's explanation with the configured providers (run on the owner's Mac).
"""

from __future__ import annotations

import argparse
from datetime import date

from oluso.adapters.organisation_files import read_organisations
from oluso.config import project_root
from oluso.services.agent import run_assessment
from oluso.services.llm import build_router

ROOT = project_root()
SHOWCASE = ROOT / "data" / "showcase"
REPORTS = ROOT / "data" / "showcase_reports"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--use-model", action="store_true", help="let Explain use a model")
    args = parser.parse_args()
    router = build_router() if args.use_model else None
    REPORTS.mkdir(exist_ok=True)
    for profile, _ in read_organisations(SHOWCASE):
        report = run_assessment(profile, router=router, today=date.today())
        path = REPORTS / f"{profile.id}.json"
        path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
        written = sum(1 for e in report.explanations if e.source == "model")
        print(
            f"{profile.name}: score {report.score.value}, {len(report.gaps)} gaps, "
            f"{written} explained by a model -> {path.relative_to(ROOT)}"
        )


if __name__ == "__main__":
    main()

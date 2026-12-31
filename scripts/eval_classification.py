"""Score the registration rules on the fictional organisations (`make eval-classification`).

Reads the committed organisations in ``data/showcase/`` and ``data/eval_orgs/``,
writes ``evals/results/classification_latest.json`` and the generated section of
``docs/evaluation.md``. Rules only: no model, no network, no quota.
"""

from __future__ import annotations

import json
from datetime import date

from oluso.adapters.organisation_files import read_organisations
from oluso.config import project_root
from oluso.core.classification.rules import load_registration_rules
from oluso.evaluation.classification import render_markdown, replace_generated, score

ROOT = project_root()
SHOWCASE = ROOT / "data" / "showcase"
EVAL = ROOT / "data" / "eval_orgs"
RESULTS = ROOT / "evals" / "results" / "classification_latest.json"
DOC = ROOT / "docs" / "evaluation.md"


def main() -> None:
    showcase, evaluation = read_organisations(SHOWCASE), read_organisations(EVAL)
    report = {
        "meta": {
            "date": date.today().isoformat(),
            "corpus_version": load_registration_rules().corpus_version,
            "showcase": len(showcase),
            "eval": len(evaluation),
        },
        "summary": score(showcase + evaluation),
    }
    RESULTS.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    DOC.write_text(
        replace_generated(DOC.read_text(encoding="utf-8"), render_markdown(report)),
        encoding="utf-8",
    )
    s = report["summary"]
    print(
        f"{s['organisations']} organisations: all decisions right for {s['all_correct']:.0%}; "
        f"class {s['accuracy']['tier']:.0%}; must register {s['accuracy']['registration']:.0%}. "
        f"Wrote {RESULTS.relative_to(ROOT)} and {DOC.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()

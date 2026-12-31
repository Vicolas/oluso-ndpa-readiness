"""Gap detection runs in CI on the committed fictional organisations."""

from __future__ import annotations

import json

from oluso.config import project_root
from oluso.evaluation.gaps import BEGIN, END, render_markdown

ROOT = project_root()
RESULTS = ROOT / "evals" / "results" / "gaps_latest.json"


def test_every_planted_gap_is_found_and_nothing_else() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("eval_gaps", ROOT / "scripts" / "eval_gaps.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from oluso.adapters.organisation_files import read_organisations
    from oluso.evaluation.gaps import score
    from oluso.services.agent import run_assessment

    orgs = read_organisations(ROOT / "data" / "showcase") + read_organisations(
        ROOT / "data" / "eval_orgs"
    )
    summary = score([(run_assessment(p, today=module.TODAY), t) for p, t in orgs])
    assert summary["overall"]["recall"] == 1.0 and summary["overall"]["precision"] == 1.0
    committed = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert committed["summary"] == json.loads(json.dumps(summary)), "re-run make eval-gaps"
    doc = (ROOT / "docs" / "evaluation.md").read_text(encoding="utf-8")
    assert doc[doc.index(BEGIN) : doc.index(END) + len(END)] == render_markdown(committed)


def test_readme_row_matches_the_results() -> None:
    o = json.loads(RESULTS.read_text(encoding="utf-8"))["summary"]["overall"]
    row = (
        f"| Gap detection (agent without a model) | recall {o['recall']:.0%}, "
        f"precision {o['precision']:.0%} |"
    )
    assert row in (ROOT / "README.md").read_text(encoding="utf-8")

"""The classification evaluation runs in CI on the committed fictional organisations."""

from __future__ import annotations

import json

from oluso.adapters.organisation_files import read_organisations
from oluso.config import project_root
from oluso.core.classification.models import Tier
from oluso.evaluation.classification import BEGIN, END, render_markdown, score

ROOT = project_root()
ORGS = read_organisations(ROOT / "data" / "showcase") + read_organisations(
    ROOT / "data" / "eval_orgs"
)
RESULTS = ROOT / "evals" / "results" / "classification_latest.json"


def test_every_organisation_gets_the_result_the_law_gives() -> None:
    summary = score(ORGS)
    wrong = [r for r in summary["results"] if not r["all_correct"]]
    assert not wrong, wrong


def test_committed_results_are_current() -> None:
    report = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert report["summary"] == json.loads(json.dumps(score(ORGS))), (
        "re-run make eval-classification"
    )
    doc = (ROOT / "docs" / "evaluation.md").read_text(encoding="utf-8")
    block = doc[doc.index(BEGIN) : doc.index(END) + len(END)]
    assert block == render_markdown(report)


def test_readme_row_matches_the_results() -> None:
    report = json.loads(RESULTS.read_text(encoding="utf-8"))
    s = report["summary"]
    row = (
        f"| Registration and tier rules ({s['organisations']} fictional organisations) | "
        f"all decisions right for {s['all_correct'] * 100:.0f}%"
    )
    assert row in (ROOT / "README.md").read_text(encoding="utf-8")


def test_a_wrong_expectation_is_caught() -> None:
    # The evaluation must be able to fail: change one expected class and it must notice.
    profile, truth = ORGS[0]
    wrong = truth.model_copy(
        update={"expected": truth.expected.model_copy(update={"tier": Tier.OHL})}
    )
    summary = score([(profile, wrong)])
    assert summary["all_correct"] == 0 and summary["accuracy"]["tier"] == 0

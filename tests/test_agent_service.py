"""The agent end to end (services/agent.py), without a model."""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache

from oluso.adapters.organisation_files import read_organisations
from oluso.config import project_root
from oluso.core.agent.models import DISCLAIMER, LIMITS, ReadinessReport
from oluso.services.agent import NODES, mermaid, run_assessment

ROOT = project_root()
TODAY = date(2026, 12, 31)


@lru_cache
def showcase():
    return read_organisations(ROOT / "data" / "showcase")


def test_agent_runs_end_to_end_on_every_showcase_organisation() -> None:
    for profile, truth in showcase():
        report = run_assessment(profile, today=TODAY)
        assert {a.obligation_id for a in report.gaps} == set(truth.gaps), profile.id
        assert report.classification.tier == truth.expected.tier
        assert report.limits == LIMITS and report.disclaimer == DISCLAIMER
        assert [s.node for s in report.trace] == list(NODES)
        assert len(report.explanations) == len(report.gaps)
        assert report.score.value is not None and report.providers == ()
        assert {p.obligation_id for p in report.plan if p.obligation_id} == set(truth.gaps)


def test_the_trace_holds_no_organisation_content() -> None:
    profile, _ = showcase()[0]
    report = run_assessment(profile, description="Our secret is 08031234567.", today=TODAY)
    dumped = json.dumps([s.model_dump() for s in report.trace])
    assert profile.name not in dumped and "08031234567" not in dumped and "secret" not in dumped


def test_the_graph_has_the_seven_steps_in_order_and_the_doc_is_current() -> None:
    diagram = mermaid()
    for a, b in zip(NODES, NODES[1:], strict=False):
        assert f"{a} --> {b};" in diagram
    assert diagram.strip() in (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")


def test_precomputed_showcase_reports_match_the_agent() -> None:
    for profile, _ in showcase():
        path = ROOT / "data" / "showcase_reports" / f"{profile.id}.json"
        saved = ReadinessReport.model_validate_json(path.read_text(encoding="utf-8"))
        fresh = run_assessment(profile, today=saved.generated_at.date())
        assert [(a.obligation_id, a.status) for a in saved.assessments] == [
            (a.obligation_id, a.status) for a in fresh.assessments
        ], "re-run make showcase-reports"
        assert saved.score == fresh.score and saved.plan == fresh.plan


def test_outside_tracing_stays_off_even_when_the_environment_asks_for_it(monkeypatch) -> None:
    # Found on the Mac: with LANGSMITH_TRACING=true, LangGraph would send each step's
    # state, the profile included, to an outside service.
    import langchain_core.tracers.langchain as tracers

    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "ls-not-a-real-key")
    created: list[int] = []

    def refuse(self, *args, **kwargs):
        created.append(1)
        raise AssertionError("an outside tracer was created")

    monkeypatch.setattr(tracers.LangChainTracer, "__init__", refuse)
    profile, _ = showcase()[0]
    run_assessment(profile, today=TODAY)
    assert created == []


def test_household_use_is_outside_the_act_so_nothing_applies() -> None:
    profile, _ = next(
        (p, t)
        for p, t in read_organisations(ROOT / "data" / "eval_orgs")
        if p.id.startswith("eval-household")
    )
    report = run_assessment(profile, today=TODAY)
    assert report.assessments == () and report.plan == ()
    assert report.score.value is None and report.score.withheld == "No obligation applies."

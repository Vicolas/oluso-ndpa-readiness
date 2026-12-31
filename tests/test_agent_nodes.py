"""The agent's steps one by one (core/agent/nodes.py), with FakeProvider where a model is used."""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache

from oluso.adapters.corpus_files import load_chunks, load_units
from oluso.adapters.llm.fake import FakeProvider
from oluso.adapters.organisation_files import read_organisations
from oluso.config import load_sources, project_root
from oluso.core.agent.models import ObligationAssessment, Status
from oluso.core.agent.nodes import (
    applicability_step,
    assess,
    classify_step,
    explain,
    intake,
    prioritise,
    score,
)
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.classification.applicability import Severity
from oluso.core.knowledge.references import load_reference_register
from oluso.core.llm.errors import RateLimitedError
from oluso.core.llm.router import ProviderRouter
from oluso.core.organisation import EvidenceAnswer
from oluso.core.prompts import load_prompt
from oluso.core.retrieval.models import unit_label

REGISTER = load_reference_register()


@lru_cache
def corpus() -> CorpusIndex:
    return CorpusIndex(load_units(load_sources().processed_path()))


@lru_cache
def chunks_by_unit() -> dict:
    grouped: dict = {}
    for chunk in load_chunks(load_sources().processed_path()):
        grouped.setdefault(unit_label(chunk), []).append(chunk)
    return grouped


@lru_cache
def hospital():
    return next(
        (p, t)
        for p, t in read_organisations(project_root() / "data" / "showcase")
        if p.id == "secondary-hospital"
    )


def router(*replies) -> ProviderRouter:
    return ProviderRouter([FakeProvider(list(replies))], sleep=lambda _: None)


def gap(
    oid="OBL-SECURITY-001", severity=Severity.HIGH, status=Status.NOT_MET, cites=("NDPA s.39",)
):
    return ObligationAssessment(
        obligation_id=oid,
        title="Keep personal data secure",
        severity=severity,
        applicability="applies",
        status=status,
        reasoning="r",
        refs=("REF-X",),
        citations=cites,
    )


# --- Assess ---------------------------------------------------------------------------


def test_assess_reads_yes_and_no_answers() -> None:
    profile, truth = hospital()
    classification = classify_step(profile, REGISTER)
    found = assess(
        applicability_step(classification, profile, REGISTER), profile.evidence, REGISTER
    )
    by_id = {a.obligation_id: a for a in found}
    assert {a.obligation_id for a in found if a.is_gap} == set(truth.gaps)
    assert all(by_id[o].status is Status.MET for o in truth.met)
    # Obligations with no evidence answers (here those that depend on registration) are unknown.
    assert by_id["OBL-REGISTER-001"].status is Status.UNKNOWN


def test_mixed_answers_are_partially_met() -> None:
    profile, _ = hospital()
    applicability = applicability_step(classify_step(profile, REGISTER), profile, REGISTER)
    evidence = {
        "OBL-SECURITY-001": (
            EvidenceAnswer(question="a", answer="yes"),
            EvidenceAnswer(question="b", answer="no"),
        )
    }
    found = {a.obligation_id: a for a in assess(applicability, evidence, REGISTER)}
    assert found["OBL-SECURITY-001"].status is Status.PARTIALLY_MET
    assert found["OBL-SECURITY-001"].citations  # canonical references from the register


# --- Score ----------------------------------------------------------------------------


def test_score_weights_by_severity_and_leaves_unknown_out() -> None:
    items = [
        gap("A", Severity.HIGH, Status.MET),
        gap("B", Severity.LOW, Status.NOT_MET),
        gap("C", Severity.MEDIUM, Status.PARTIALLY_MET),
        gap("D", Severity.LOW, Status.UNKNOWN),
    ]
    result = score(items)
    # (3*1 + 1*0 + 2*0.5) / (3 + 1 + 2) = 4/6; 6 of 7 weight assessed
    assert (result.value, result.assessed, result.unknown, result.coverage) == (67, 3, 1, 86)
    assert score([gap("D", status=Status.UNKNOWN)]).value is None


def test_blank_answers_never_earn_a_high_score() -> None:
    # Found on the Mac: one "yes" and everything else blank scored 100.
    items = [gap("A", Severity.HIGH, Status.MET)] + [
        gap(f"U{i}", Severity.HIGH, Status.UNKNOWN) for i in range(5)
    ]
    result = score(items)
    assert result.value is None and result.coverage == 17
    assert "Answer more of the evidence questions" in result.withheld


# --- Prioritise -----------------------------------------------------------------------


def test_plan_puts_high_severity_gaps_first_and_adds_a_near_car_deadline() -> None:
    items = [
        gap("OBL-LOW", Severity.LOW, Status.NOT_MET),
        gap("OBL-HIGH-PART", Severity.HIGH, Status.PARTIALLY_MET),
        gap("OBL-HIGH", Severity.HIGH, Status.NOT_MET),
        gap("OBL-MET", Severity.HIGH, Status.MET),
    ]
    plan = prioritise(items, {}, car_due=date(2027, 3, 31), today=date(2026, 12, 31))
    assert [(p.window, p.obligation_id) for p in plan] == [
        ("30 days", "OBL-HIGH"),
        ("60 days", "OBL-HIGH-PART"),
        ("90 days", "OBL-LOW"),
        ("90 days", None),  # the CAR, 90 days away
    ]
    assert plan[-1].due == date(2027, 3, 31)
    far = prioritise(items, {}, car_due=date(2027, 3, 31), today=date(2026, 6, 1))
    assert all(p.obligation_id for p in far)  # not within 90 days: not in the plan


# --- Explain --------------------------------------------------------------------------


def test_explain_without_a_model_uses_the_register_wording() -> None:
    found, used = explain(
        [gap()], {"OBL-SECURITY-001": "Do X."}, chunks_by_unit(), corpus(), None, "p"
    )
    assert used == [] and found[0].source == "rules"
    assert found[0].text == "Keep personal data secure [NDPA s.39]. Do X."


def test_model_explanation_is_checked_and_kept() -> None:
    draft = json.dumps(
        {"explanation": "Organisations must protect personal data against misuse [NDPA s.39(1)]."}
    )
    found, used = explain(
        [gap()], {}, chunks_by_unit(), corpus(), router(draft), load_prompt("explain_gap")
    )
    assert found[0].source == "model" and found[0].citations == ("NDPA s.39(1)",)
    assert used == [("fake", "fake-model", False)]


def test_model_explanation_with_no_surviving_citation_falls_back() -> None:
    draft = json.dumps({"explanation": "Breaches go to the NDPC within 72 hours [NDPA s.40(2)]."})
    found, _ = explain([gap()], {}, chunks_by_unit(), corpus(), router(draft), "p")
    assert found[0].source == "rules"  # s.40 was not among the excerpts it was given


def test_model_failure_falls_back_to_the_register_wording() -> None:
    found, used = explain(
        [gap()], {}, chunks_by_unit(), corpus(), router(RateLimitedError("x")), "p"
    )
    assert found[0].source == "rules" and used == []


def test_explain_removes_a_figure_the_provision_does_not_state() -> None:
    draft = json.dumps(
        {
            "explanation": "Organisations must protect personal data [NDPA s.39(1)]. "
            "They must test their systems every 30 days [NDPA s.39(1)]."
        }
    )
    found, _ = explain([gap()], {}, chunks_by_unit(), corpus(), router(draft), "p")
    assert found[0].source == "model"
    assert "30 days" not in found[0].text and len(found[0].removed_statements) == 1


# --- Intake ---------------------------------------------------------------------------


def test_intake_without_a_description_changes_nothing() -> None:
    profile, _ = hospital()
    assert intake(profile, None, router("{}"), "p").profile == profile


def test_intake_fills_only_unknown_facts_from_a_redacted_description() -> None:
    profile, _ = hospital()
    blank = profile.model_copy(
        update={"practices": profile.practices.model_copy(update={"has_website": None})}
    )
    provider = FakeProvider([json.dumps({"has_website": True, "staff_count": 999})])
    result = intake(
        blank,
        "We have a website. Call me on 08031234567 or write to ada@example.com.",
        ProviderRouter([provider], sleep=lambda _: None),
        load_prompt("intake"),
    )
    assert result.profile.practices.has_website is True
    assert result.profile.registration.staff_count == 140  # the structured answer wins
    assert result.filled == ("has_website",)
    sent = provider.calls[0][-1].content
    assert "08031234567" not in sent and "ada@example.com" not in sent

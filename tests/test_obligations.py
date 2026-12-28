"""The obligations register and which obligations apply (brief Sections 5.4 and 6.5)."""

from __future__ import annotations

from oluso.core.classification.applicability import (
    CONDITIONS,
    ProfileFacts,
    applicable_obligations,
    load_obligations,
)
from oluso.core.classification.models import RegistrationFacts
from oluso.core.classification.rules import classify
from oluso.core.knowledge.references import load_reference_register
from test_registration_rules import all_reviewed

BANNED = ("audit", "compliant", "certify", "certificate")


def test_every_obligation_cites_existing_entries_and_known_conditions() -> None:
    ids = {e.id for e in load_reference_register().references}
    seen: set[str] = set()
    for o in load_obligations().obligations:
        assert o.id not in seen
        seen.add(o.id)
        assert o.refs and set(o.refs) <= ids, o.id
        assert set(o.applies_when) <= set(CONDITIONS), o.id
        assert o.evidence_questions and o.remediation_hint


def test_brief_coverage() -> None:
    # Brief Section 5.4 lists the areas the register must cover.
    ids = " ".join(o.id for o in load_obligations().obligations)
    for area in (
        "LAWFUL",
        "CONSENT",
        "NOTICE",
        "RIGHTS",
        "DPO",
        "REGISTER",
        "CAR",
        "DPIA",
        "SOFTWARE",
        "SECURITY",
        "BREACH",
        "PROCESSORS",
        "TRANSFER",
        "RETENTION",
        "ROPA",
        "TRAINING",
        "CHILDREN",
        "SENSITIVE",
        "COOKIES",
        "DPO-REPORT",
    ):
        assert f"OBL-{area}-" in ids, area


def test_wording_avoids_audit_language() -> None:
    for o in load_obligations().obligations:
        text = " ".join([o.title, o.remediation_hint, *o.evidence_questions]).lower()
        for word in BANNED:
            # "Compliance Audit Returns" and "compliance audit" are the law's own names.
            text = text.replace("compliance audit returns", "").replace("compliance audit", "")
            assert word not in text, (o.id, word)


def classification(**values):
    base = {
        "keeps_filing_system": True,
        "commercial_ict_services": False,
        "is_trader": False,
        "is_artisan": False,
    }
    return classify(RegistrationFacts(**{**base, **values}), register=all_reviewed())


def test_ehl_organisation_gets_tier_duties() -> None:
    result = applicable_obligations(
        classification(data_subjects_6_months=2000), ProfileFacts(), register=all_reviewed()
    )
    ids = {a.obligation.id: a.status for a in result.applicable}
    assert ids["OBL-CAR-001"] == "applies" and ids["OBL-DPO-001"] == "applies"
    assert "OBL-RENEW-001" in {o.id for o, _ in result.not_applicable}


def test_unknown_profile_answers_make_obligations_may_apply() -> None:
    result = applicable_obligations(
        classification(data_subjects_6_months=2000), ProfileFacts(), register=all_reviewed()
    )
    status = {a.obligation.id: a for a in result.applicable}
    assert status["OBL-PROCESSORS-001"].status == "may apply"
    assert status["OBL-PROCESSORS-001"].unknown == ("uses_processors",)


def test_a_no_answer_removes_the_obligation() -> None:
    result = applicable_obligations(
        classification(data_subjects_6_months=2000),
        ProfileFacts(transfers_abroad=False),
        register=all_reviewed(),
    )
    assert ("OBL-TRANSFER-001", "transfers_abroad") in {(o.id, c) for o, c in result.not_applicable}


def test_not_designated_organisation_has_no_tier_duties() -> None:
    result = applicable_obligations(
        classification(data_subjects_6_months=50), ProfileFacts(), register=all_reviewed()
    )
    gone = {o.id for o, _ in result.not_applicable}
    assert {"OBL-DPO-001", "OBL-REGISTER-001", "OBL-CAR-001"} <= gone
    assert "OBL-SECURITY-001" in {a.obligation.id for a in result.applicable}


def test_obligations_with_unreviewed_sources_are_not_assessed() -> None:
    # An obligation whose source is not human-reviewed waits for review and is left out.
    real = load_reference_register()
    entries = [
        e.model_copy(update={"human_reviewed": e.id != "REF-OBL-BREACH-NOTICE"})
        for e in real.references
    ]
    register = real.model_copy(update={"references": entries})
    result = applicable_obligations(
        classification(data_subjects_6_months=2000), ProfileFacts(), register=register
    )
    waiting = {o.id for o in result.awaiting_review}
    assert waiting == {"OBL-BREACH-001"}


def test_every_obligation_is_assessable_with_the_real_register() -> None:
    # All 30 sources added in M4 were reviewed by the owner on 2026-12-28.
    result = applicable_obligations(classification(data_subjects_6_months=2000), ProfileFacts())
    assert result.awaiting_review == ()


def test_ropa_applies_to_every_organisation() -> None:
    result = applicable_obligations(
        classification(data_subjects_6_months=50), ProfileFacts(), register=all_reviewed()
    )
    assert "OBL-ROPA-001" in {a.obligation.id for a in result.applicable}

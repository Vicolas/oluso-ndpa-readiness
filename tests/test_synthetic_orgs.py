"""The fictional organisations: deterministic, fictional, and with consistent ground truth."""

from __future__ import annotations

import filecmp
import re
from functools import lru_cache

import pytest

from oluso.adapters.organisation_files import read_organisations, write_organisation
from oluso.config import project_root
from oluso.core.classification.models import Decision, Tier
from oluso.core.knowledge.references import load_reference_register
from oluso.core.organisation import DISCLAIMER
from oluso.synthetic.generator import (
    EVAL_SEED,
    eval_count,
    evaluation_set,
    load_archetypes,
    showcase,
)

ROOT = project_root()
SHOWCASE, EVAL = ROOT / "data" / "showcase", ROOT / "data" / "eval_orgs"


@lru_cache
def committed():
    return read_organisations(SHOWCASE) + read_organisations(EVAL)


def test_committed_files_match_a_fresh_generation(tmp_path) -> None:
    # Same seeds, same bytes: the committed set is exactly what the generator makes.
    for root, orgs in ((SHOWCASE, showcase()), (EVAL, evaluation_set(eval_count(), EVAL_SEED))):
        fresh = tmp_path / root.name
        for profile, truth in orgs:
            write_organisation(fresh / profile.id, profile, truth)
        comparison = filecmp.dircmp(root, fresh)
        assert not comparison.left_only and not comparison.right_only, root
        for name in comparison.common_dirs:
            sub = filecmp.dircmp(root / name, fresh / name)
            assert not sub.diff_files and not sub.left_only and not sub.right_only, name


def test_four_showcase_organisations_as_the_brief_names_them() -> None:
    expected = {
        "microfinance-bank": Tier.EHL,
        "fintech-payments": Tier.UHL,
        "secondary-school": Tier.OHL,
        "secondary-hospital": Tier.EHL,
    }
    found = {p.id: t.expected.tier for p, t in read_organisations(SHOWCASE)}
    assert found == expected
    hospital = next(p for p, _ in read_organisations(SHOWCASE) if p.id == "secondary-hospital")
    assert hospital.practices.processes_sensitive_data


def test_evaluation_set_size_and_the_brief_edge_cases() -> None:
    orgs = read_organisations(EVAL)
    assert 20 <= len(orgs) <= 30
    kinds = {p.id.rsplit("-", 1)[0] for p, _ in orgs}
    assert {
        "eval-ecommerce-small-trader",  # e-commerce SME, about 150 data subjects
        "eval-ecommerce-platform",  # registration by sector, not volume
        "eval-training-provider",
        "eval-small-hotel",
        "eval-school-over-5000",  # conflicting list and numbers
        "eval-household",
        "eval-exactly-1000",
        "eval-exactly-5000",
        "eval-microfinance-number-unknown",
        "eval-device-repair",  # para. 1(1)(b)
        "eval-health-software",  # para. 1(1)(c), four factors
    } <= kinds
    ecommerce = next(p for p, _ in orgs if p.id.startswith("eval-ecommerce-platform"))
    assert ecommerce.registration.data_subjects_6_months <= 200


def test_every_organisation_is_marked_fictional_and_named_once() -> None:
    names = [p.name for p, _ in committed()]
    assert len(names) == len(set(names))
    for profile, truth in committed():
        assert profile.disclaimer == truth.disclaimer == DISCLAIMER


def test_ground_truth_matches_the_evidence_answers() -> None:
    for profile, truth in committed():
        assert set(truth.gaps) | set(truth.met) == set(profile.evidence), profile.id
        for oid in truth.gaps:
            assert any(a.answer == "no" for a in profile.evidence[oid]), (profile.id, oid)
        for oid in truth.met:
            assert all(a.answer == "yes" for a in profile.evidence[oid]), (profile.id, oid)
        # A processor gap shows in the vendor list, a retention gap in the inventory.
        if "OBL-PROCESSORS-001" in truth.gaps:
            assert not all(v.has_agreement for v in profile.vendors)
        if "OBL-RETENTION-001" in truth.gaps:
            assert all(r.retention == "Not defined" for r in profile.inventory)


def test_answers_never_say_yes_after_a_no() -> None:
    # Later evidence questions build on earlier ones ("reviewed it" after "has a policy").
    for profile, _ in committed():
        for oid, answers in profile.evidence.items():
            seen_no = False
            for answer in answers:
                assert not (seen_no and answer.answer == "yes"), (profile.id, oid)
                seen_no = seen_no or answer.answer == "no"


def test_systems_vendors_and_sharing_line_up_with_the_inventory() -> None:
    for profile, _ in committed():
        rows = {r.system: r for r in profile.inventory}
        assert set(rows) == {s.name for s in profile.systems}, profile.id
        for vendor in profile.vendors:
            assert vendor.service in rows[vendor.system].shared_with, (profile.id, vendor)
            if vendor.country != "Nigeria":
                assert rows[vendor.system].stored_in == vendor.country, (profile.id, vendor)
        for system in profile.systems:
            for recipient in system.shared_with:
                assert recipient in rows[system.name].shared_with, (profile.id, recipient)
        if profile.staff_count:
            assert any(r.people == "staff" for r in profile.inventory), profile.id


def test_descriptions_are_written_not_templated() -> None:
    for profile, _ in committed():
        assert not profile.description.endswith(" business.") or "business in" not in (
            profile.description
        ), profile.id
        assert profile.description[0].isupper() and profile.description.endswith("."), profile.id


def test_planted_gaps_certainly_apply() -> None:
    plantable = set(load_archetypes().plantable_when_applicable)
    for profile, truth in committed():
        assert set(truth.gaps) <= plantable, profile.id
        if profile.registration.household_only:
            assert not truth.gaps and not truth.met  # outside the Act: nothing to assess


def test_inventory_describes_data_and_never_holds_it() -> None:
    # No e-mail addresses, phone numbers or ID-like digit runs anywhere in the inventories.
    for profile, _ in committed():
        for row in profile.inventory:
            text = " ".join(str(v) for k, v in row.model_dump().items() if k != "approx_people")
            assert "@" not in text and not re.search(r"\d{7,}", text), profile.id


def test_expected_results_cite_real_register_entries_and_the_law() -> None:
    register = load_reference_register()
    for profile, truth in committed():
        for ref in truth.expected.deciding_refs:
            register.get(ref)  # raises if the id is unknown
        assert re.search(r"GAID|NDPA|s\.\d", truth.expected.why), profile.id
        if truth.expected.registration is not Decision.YES:
            assert truth.expected.registration_fee_naira is None, profile.id


@pytest.mark.parametrize("archetype", [a for a in load_archetypes().archetypes])
def test_volume_ranges_stay_inside_one_band(archetype) -> None:
    low, high = archetype.data_subjects or (0, 0)
    edges = (200, 1000, 5000)
    if archetype.data_subjects is None or low == high:
        return  # not counted, or an exact number: an edge case on purpose or a showcase figure
    assert not any(low <= e <= high for e in edges), archetype.id

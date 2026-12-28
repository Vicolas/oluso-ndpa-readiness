"""Generated documents stay in step with the reference register."""

from __future__ import annotations

import re

import pytest

from oluso.config import project_root
from oluso.core.knowledge.references import load_reference_register
from oluso.corpus.reports import (
    checklist_answers,
    checklist_claims,
    quote_for_review,
    reference_table,
    refresh_test_passed,
    replace_generated,
)

CHECKLIST = project_root() / "docs" / "review" / "M01-human-review-checklist.md"


def test_regulatory_notes_table_is_current() -> None:
    notes = (project_root() / "docs" / "regulatory-notes.md").read_text("utf-8")
    assert replace_generated(notes, reference_table()) == notes, (
        "docs/regulatory-notes.md is out of date: run `make inspect-corpus`"
    )


def test_review_checklist_has_one_row_per_register_entry() -> None:
    # The checklist is filled in by hand, so it is not regenerated; this test
    # catches entries added to or removed from the register since it was written.
    rows = re.findall(r"^\| \d+ \| `(REF-[A-Z0-9-]+)` \|", CHECKLIST.read_text("utf-8"), re.M)
    assert rows == [e.id for e in load_reference_register().references]


def test_human_reviewed_matches_the_owners_checklist_answers() -> None:
    # human_reviewed may be true only where the owner wrote Y, and must be true there.
    answers = checklist_answers(CHECKLIST.read_text("utf-8"))
    for entry in load_reference_register().references:
        confirmed = answers.get(entry.id, "").startswith("Y")
        assert entry.human_reviewed == confirmed, entry.id


def test_every_answer_was_given_to_the_current_claim() -> None:
    # An approval belongs to the claim the owner read. If a claim is reworded after
    # review, this fails until the row is re-asked (make inspect-corpus --checklist).
    text = CHECKLIST.read_text("utf-8")
    claims, answers = checklist_claims(text), checklist_answers(text)
    for entry in load_reference_register().references:
        if entry.id in answers:
            assert claims[entry.id] == entry.claim.replace("|", "\\|"), entry.id


def test_a_reworded_claim_loses_its_answer_on_rewrite() -> None:
    from oluso.corpus.reports import review_checklist

    text = CHECKLIST.read_text("utf-8")
    claims = checklist_claims(text)
    first = load_reference_register().references[0]
    claims[first.id] = "a claim the owner never saw"
    rewritten = review_checklist(checklist_answers(text), claims)
    assert first.id not in checklist_answers(rewritten)


def test_checklist_answers_survive_a_rewrite() -> None:
    from oluso.corpus.reports import review_checklist

    text = CHECKLIST.read_text("utf-8")
    assert review_checklist(checklist_answers(text)) == text


def test_refresh_test_passed_rewrites_only_that_field() -> None:
    before = (
        "# comment\n"
        "  - id: REF-A\n    test_passed: true\n    human_reviewed: false\n"
        "  - id: REF-B\n    test_passed: false\n    human_reviewed: true\n"
    )
    after = refresh_test_passed(before, {"REF-A": False, "REF-B": True})
    assert after == before.replace("test_passed: true", "X").replace(
        "test_passed: false", "test_passed: true"
    ).replace("X", "test_passed: false")


def test_refresh_test_passed_rejects_entry_without_field() -> None:
    with pytest.raises(ValueError, match="REF-A"):
        refresh_test_passed("  - id: REF-A\n    human_reviewed: false\n", {"REF-A": True})


def test_long_provisions_are_quoted_as_clauses_around_terms() -> None:
    text = " ".join(["filler;"] * 300) + " the key rule applies here; " + "more; " * 10
    assert quote_for_review(text, ["key rule"]) == "the key rule applies here;"
    assert quote_for_review("short text", ["short"]) == "short text"

"""The retrieval answer key: frozen, valid, resolvable, and honest about its review status."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest
import yaml

from oluso.adapters.corpus_files import load_units
from oluso.config import load_sources
from oluso.core.citations.refs import parse_ref
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.retrieval.golden import PROVISIONAL, REVIEWED, GoldenSet
from oluso.core.retrieval.query_refs import refs_in_query

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "retrieval" / "golden.yaml"
HASH_FILE = ROOT / "evals" / "retrieval" / "golden.sha256"
CHECKLIST = ROOT / "docs" / "review" / "M02-golden-set-checklist.md"

SET = GoldenSet.model_validate(yaml.safe_load(GOLDEN.read_text(encoding="utf-8")))
INDEX = CorpusIndex(load_units(load_sources().processed_path()))
ALL_QUESTIONS = [*SET.questions, *SET.user_written]


def test_golden_set_is_frozen() -> None:
    # A changed label must come with a new version and a new hash, never silently.
    recorded, name = HASH_FILE.read_text(encoding="utf-8").split()
    assert name == "golden.yaml"
    assert hashlib.sha256(GOLDEN.read_bytes()).hexdigest() == recorded, (
        "golden.yaml changed: bump its version and record the new SHA-256 in golden.sha256"
    )


def test_shape_of_draft_5() -> None:
    # draft-2 (2026-12-28) added the owner's U11-U19 and X11 (her U20); draft-3 recorded her
    # review of those ten; draft-4 (2026-12-31) added her U21-U30; draft-5 records her
    # review of those ten. Nothing else changed.
    assert SET.version == "draft-5"
    assert len(SET.questions) == 57
    assert len(SET.user_written) == 29
    assert len(SET.out_of_scope) == 11
    groups = SET.groups()
    assert (len(groups["dev"]), len(groups["test"]), len(groups["user_written"])) == (29, 28, 29)
    assert [q.id for q in groups["user_written_after_live_run"]] == [f"U{n}" for n in range(21, 31)]


def test_every_label_resolves_in_the_corpus() -> None:
    for q in ALL_QUESTIONS:
        for label in q.relevant:
            assert INDEX.unit(parse_ref(label)) is not None, (q.id, label)
        for label in q.pinpoints:
            assert INDEX.resolve(parse_ref(label)) is not None, (q.id, label)


def test_results_are_provisional_until_every_entry_is_reviewed() -> None:
    assert not SET.fully_reviewed
    assert SET.answer_key_status == PROVISIONAL
    reviewed = SET.model_copy(
        update={
            "questions": tuple(q.model_copy(update={"human_reviewed": True}) for q in SET.questions)
        }
    )
    assert reviewed.answer_key_status == PROVISIONAL  # user-written and probes still unreviewed
    everything = reviewed.model_copy(
        update={
            "user_written": tuple(
                q.model_copy(update={"human_reviewed": True}) for q in SET.user_written
            ),
            "out_of_scope": tuple(
                p.model_copy(update={"human_reviewed": True}) for p in SET.out_of_scope
            ),
        }
    )
    assert everything.answer_key_status == REVIEWED


def _checklist_answers() -> dict[str, str]:
    answers = {}
    for line in CHECKLIST.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\| \d+ \| `([GUX]\d+)` \|.*\|([^|]*)\|$", line)
        if match:
            answers[match.group(1)] = match.group(2).strip()
    return answers


def test_human_reviewed_only_where_the_owner_answered_y() -> None:
    answers = _checklist_answers()
    entries = [*ALL_QUESTIONS, *SET.out_of_scope]
    assert set(answers) == {e.id for e in entries}
    for entry in entries:
        said_yes = answers[entry.id].upper().startswith("Y")
        assert entry.human_reviewed == said_yes, entry.id


@pytest.mark.parametrize("question", [q for q in SET.questions if q.style == "named-ref"])
def test_named_ref_questions_are_detected_by_the_boost(question) -> None:
    named = [str(r) for r in refs_in_query(question.question)]
    assert named == list(question.relevant)


def test_no_false_reference_in_plain_questions() -> None:
    # The boost must not fire on questions that name no provision.
    fired = {q.id: refs_in_query(q.question) for q in ALL_QUESTIONS if q.style != "named-ref"}
    assert {qid: refs for qid, refs in fired.items() if refs} == {}

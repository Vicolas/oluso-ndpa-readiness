"""The retrieval answer key (evals/retrieval/golden.yaml) as validated models.

The labels are legal judgements, so they carry their review status: ``ai_proposed``
(a draft taken from the corpus) and ``human_reviewed`` (the project owner
confirmed them in docs/review/M02-golden-set-checklist.md). Until every entry
is human-reviewed, results scored against the set must say so:
``answer_key_status`` returns the label that reports and docs must show.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from oluso.core.citations.refs import parse_ref

PROVISIONAL = "provisional: answer key not yet human-reviewed"
REVIEWED = "answer key human-reviewed"


# The owner's questions from U21 on were written after the first full live run.
FIRST_AFTER_LIVE_RUN = 21


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class GoldenQuestion(_Strict):
    id: str
    question: str
    relevant: tuple[str, ...]
    pinpoints: tuple[str, ...] = ()
    split: Literal["dev", "test"]
    style: Literal["plain", "paraphrase", "keyword", "named-ref"]
    ai_proposed: bool
    human_reviewed: bool

    @field_validator("relevant")
    @classmethod
    def _whole_units(cls, labels: tuple[str, ...]) -> tuple[str, ...]:
        if not labels:
            raise ValueError("a question needs at least one relevant provision")
        for label in labels:
            ref = parse_ref(label)
            if ref.path or str(ref) != label:
                raise ValueError(f"relevant labels are whole units in canonical form: {label!r}")
        return labels

    @field_validator("pinpoints")
    @classmethod
    def _valid_refs(cls, labels: tuple[str, ...]) -> tuple[str, ...]:
        for label in labels:
            parse_ref(label)
        return labels


class OutOfScopeProbe(_Strict):
    id: str
    question: str
    why: str
    ai_proposed: bool
    human_reviewed: bool


class GoldenSet(_Strict):
    version: str
    corpus_version: str
    questions: tuple[GoldenQuestion, ...]
    user_written: tuple[GoldenQuestion, ...] = ()
    out_of_scope: tuple[OutOfScopeProbe, ...] = ()

    @model_validator(mode="after")
    def _check_ids(self) -> GoldenSet:
        ids = [q.id for q in self.questions + self.user_written] + [p.id for p in self.out_of_scope]
        if len(ids) != len(set(ids)):
            raise ValueError("golden-set ids must be unique")
        for prefix, group in (("G", self.questions), ("U", self.user_written)):
            for q in group:
                if not q.id.startswith(prefix):
                    raise ValueError(f"{q.id} should start with {prefix!r}")
        if any(not p.id.startswith("X") for p in self.out_of_scope):
            raise ValueError("out-of-scope ids start with 'X'")
        if any(q.split != "test" for q in self.user_written):
            raise ValueError("user-written questions are held out (split: test)")
        return self

    @property
    def fully_reviewed(self) -> bool:
        entries = [*self.questions, *self.user_written, *self.out_of_scope]
        return all(e.human_reviewed for e in entries)

    @property
    def answer_key_status(self) -> str:
        return REVIEWED if self.fully_reviewed else PROVISIONAL

    def groups(self) -> dict[str, tuple[GoldenQuestion, ...]]:
        """Scoring groups: tuning (dev), headline (test) and the owner's own questions."""
        return {
            "dev": tuple(q for q in self.questions if q.split == "dev"),
            "test": tuple(q for q in self.questions if q.split == "test"),
            "user_written": self.user_written,
            # Written after the first full live run, to test the topic map and prompt v3.
            "user_written_after_live_run": tuple(
                q for q in self.user_written if int(q.id[1:]) >= FIRST_AFTER_LIVE_RUN
            ),
        }

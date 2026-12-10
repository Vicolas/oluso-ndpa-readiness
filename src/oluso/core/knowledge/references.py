"""The regulatory reference register and the check that proves each entry.

``regulatory_references.yaml`` ships inside the package (like source code), so
loading it with ``importlib.resources`` is reading package data, not storage:
core stays free of file-system and storage concerns.

``check_reference`` is deliberately strict and simple: the reference must
resolve to text in the corpus, every key term must appear in that text, and
any declared list must have exactly the declared number of items.
"""

from __future__ import annotations

import re
from datetime import date
from functools import lru_cache
from importlib import resources
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from oluso.core.citations.refs import LegalRef, parse_ref
from oluso.core.citations.resolve import CorpusIndex, child_markers

REGISTER_FILE = "regulatory_references.yaml"


class UnconfirmedReferenceError(LookupError):
    """Raised when code asks to rely on a reference that is not yet confirmed."""


class ItemCount(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["letter", "roman", "number"]
    count: int = Field(gt=0)


class ReferenceEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^REF-[A-Z0-9-]+$")
    ref: str
    claim: str
    terms: list[str] = Field(min_length=1)
    items: ItemCount | None = None
    # Machine check: written by `make inspect-corpus`, kept honest by a test.
    test_passed: bool
    # Person check: only the project owner sets this, after reading the printed PDF.
    human_reviewed: bool = False
    note: str | None = None

    @property
    def legal_ref(self) -> LegalRef:
        return parse_ref(self.ref)

    @property
    def usable(self) -> bool:
        """May the rules engine rely on this entry? Only when both checks are done."""
        return self.test_passed and self.human_reviewed


class ReferenceRegister(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    corpus_version: str
    effective_from: date
    references: list[ReferenceEntry]

    @model_validator(mode="after")
    def _unique_ids(self) -> ReferenceRegister:
        ids = [r.id for r in self.references]
        duplicates = {i for i in ids if ids.count(i) > 1}
        if duplicates:
            raise ValueError(f"duplicate reference ids: {sorted(duplicates)}")
        return self

    def get(self, ref_id: str) -> ReferenceEntry:
        for entry in self.references:
            if entry.id == ref_id:
                return entry
        raise KeyError(ref_id)

    def usable(self, ref_id: str) -> ReferenceEntry:
        """Return the entry if the rules engine may rely on it, else raise.

        M4 must fetch every rule's source through this method, so a rule cannot run
        on a reference that has not passed both the test and the human review.
        """
        entry = self.get(ref_id)
        if not entry.usable:
            raise UnconfirmedReferenceError(
                f"{ref_id} is not confirmed (test_passed={entry.test_passed}, "
                f"human_reviewed={entry.human_reviewed})"
            )
        return entry


@lru_cache
def load_reference_register() -> ReferenceRegister:
    text = resources.files("oluso.core.knowledge").joinpath(REGISTER_FILE).read_text("utf-8")
    return ReferenceRegister.model_validate(yaml.safe_load(text))


# --------------------------------------------------------------------------- #
# Checking an entry against the corpus
# --------------------------------------------------------------------------- #

_EQUIVALENTS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def normalise_for_match(text: str) -> str:
    """Lower-case, straighten quotes and dashes, collapse whitespace.

    Only presentation differences are removed. Words and numbers must match exactly.
    """
    return re.sub(r"\s+", " ", text.translate(_EQUIVALENTS)).strip().lower()


class CheckResult(BaseModel):
    entry_id: str
    ref: str
    found: bool
    page: int | None = None
    missing_terms: list[str] = []
    items_found: int | None = None
    items_expected: int | None = None

    @property
    def passed(self) -> bool:
        return (
            self.found
            and not self.missing_terms
            and (self.items_expected is None or self.items_found == self.items_expected)
        )


def check_reference(entry: ReferenceEntry, index: CorpusIndex) -> CheckResult:
    ref = entry.legal_ref
    resolved = index.resolve(ref)
    if resolved is None:
        return CheckResult(entry_id=entry.id, ref=str(ref), found=False)

    haystack = normalise_for_match(resolved.text)
    missing = [t for t in entry.terms if normalise_for_match(t) not in haystack]

    items_found = None
    if entry.items is not None:
        unit = index.unit(ref)
        if unit is not None:  # always true here: the reference resolved above
            items_found = len(child_markers(unit, ref.path, entry.items.kind))

    return CheckResult(
        entry_id=entry.id,
        ref=str(ref),
        found=True,
        page=resolved.page,
        missing_terms=missing,
        items_found=items_found,
        items_expected=entry.items.count if entry.items else None,
    )

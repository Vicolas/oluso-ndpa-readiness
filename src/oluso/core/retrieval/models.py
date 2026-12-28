"""What a search takes (filters) and what it gives back (scored chunks)."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, model_validator

from oluso.core.models import Chunk, Instrument

_NUMBERED_UNIT = re.compile(r"^(?:s\.|Art\. )(\d{1,2})$")


def unit_label(chunk: Chunk) -> str:
    """The canonical whole-provision reference of a chunk, e.g. "GAID Sch. 7 para. 3".

    Equal to ``str(parse_ref(label))`` for a unit-level golden-set label, so
    retrieved chunks and answer-key labels compare as plain strings.
    """
    return f"{chunk.instrument} {chunk.section_or_article}"


class RetrievalFilters(BaseModel):
    """Restrict a search. Every field that is set must match (logical AND).

    Typed rather than a free-form dict so that a misspelt key is an error,
    not a filter that silently matches everything.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument: Instrument | None = None
    # Inclusive range of section (NDPA) or article (GAID) numbers, e.g. (8, 10) with
    # instrument="GAID" for Art. 8-10. Schedules and other units never match a range.
    numbers: tuple[int, int] | None = None
    unit_ids: frozenset[str] | None = None

    @model_validator(mode="after")
    def _check_range(self) -> RetrievalFilters:
        if self.numbers is not None:
            if self.instrument is None:
                raise ValueError("a number range needs an instrument (sections or articles?)")
            low, high = self.numbers
            if not 1 <= low <= high:
                raise ValueError(f"invalid number range: {self.numbers}")
        return self

    def matches(self, chunk: Chunk) -> bool:
        if self.instrument is not None and chunk.instrument != self.instrument:
            return False
        if self.unit_ids is not None and chunk.unit_id not in self.unit_ids:
            return False
        if self.numbers is not None:
            match = _NUMBERED_UNIT.match(chunk.section_or_article)
            if match is None:
                return False
            low, high = self.numbers
            return low <= int(match.group(1)) <= high
        return True


class RetrievedChunk(BaseModel):
    """A search result with the evidence for its rank, for evaluation and display."""

    model_config = ConfigDict(frozen=True)

    chunk: Chunk
    score: float  # fused score; higher is better
    bm25_rank: int | None = None  # 1-based rank in the keyword list, if it appeared
    dense_rank: int | None = None  # 1-based rank in the embedding list, if it appeared
    boosted: bool = False  # moved up because the question named its provision
    # Raw scores, kept for the "not found in the corpus" threshold (M3): the
    # evaluation compares them between in-scope and out-of-scope questions.
    bm25_score: float | None = None
    dense_similarity: float | None = None  # cosine similarity, -1 to 1

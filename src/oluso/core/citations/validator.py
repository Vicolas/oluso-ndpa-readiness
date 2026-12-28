"""Check the citations in a model's answer against the corpus and what was retrieved.

Brief Section 4.3: a deterministic check confirms that every cited section or
article exists in the corpus *and* that it was actually retrieved for this
question. Unverifiable citations are removed and flagged, never shown as fact.

Citations are written inline in square brackets in the canonical form, e.g.
``[GAID Art. 10(14)]`` or ``[NDPA s.24; NDPA s.25]``. Each one ends up as:

- **verified**: the provision exists, was retrieved, and any sub-provision it
  names is in a retrieved passage;
- **narrowed**: the provision was retrieved but the sub-provision could not be
  confirmed in what the model was shown, so the citation is cut back to the
  whole provision (still true, and still checkable by the reader);
- **removed**: not a reference, not in the corpus, or not retrieved.

Retrieval keeps one chunk per provision, so a long provision's model-visible
text is only its best passage. "Was the sub-provision in a retrieved passage"
is therefore checked against the chunk text, not the whole unit.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from oluso.core.citations.refs import InvalidReferenceError, LegalRef, parse_ref
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.models import Chunk

_BRACKET = re.compile(r"\s?\[((?:NDPA|GAID)\b[^\[\]]{0,80})\]", re.IGNORECASE)


class CitationCheck(BaseModel):
    model_config = ConfigDict(frozen=True)

    written: str  # as the model wrote it
    status: Literal["verified", "narrowed", "removed"]
    ref: LegalRef | None = None  # what is shown after the check; None when removed
    reason: str | None = None  # why it was narrowed or removed, in plain words


class ValidatedAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    checks: tuple[CitationCheck, ...]

    @property
    def cited(self) -> list[LegalRef]:
        """The citations left in the text, each once, in order of first use."""
        seen: dict[str, LegalRef] = {}
        for check in self.checks:
            if check.ref is not None:
                seen.setdefault(str(check.ref), check.ref)
        return list(seen.values())

    @property
    def flagged(self) -> list[CitationCheck]:
        return [c for c in self.checks if c.status != "verified"]


def _squash(text: str) -> str:
    return " ".join(text.split())


def _check(ref: LegalRef, retrieved: Sequence[Chunk], corpus: CorpusIndex, written: str):
    if corpus.unit(ref) is None:
        return CitationCheck(written=written, status="removed", reason="not in the corpus")
    passages = [
        c.text
        for c in retrieved
        if c.instrument == ref.instrument and c.section_or_article == ref.unit
    ]
    if not passages:
        return CitationCheck(
            written=written,
            status="removed",
            reason="not among the passages retrieved for this question",
        )
    whole = LegalRef(instrument=ref.instrument, unit=ref.unit)
    if not ref.path:
        return CitationCheck(written=written, status="verified", ref=ref)
    found = corpus.resolve(ref)
    if found is None:
        return CitationCheck(
            written=written,
            status="narrowed",
            ref=whole,
            reason="that sub-provision does not exist; cited the whole provision",
        )
    # The first line of the sub-provision ("(14) Data controllers ...") identifies it.
    first_line = _squash(found.text.split("\n", 1)[0])[:80]
    if not any(first_line in _squash(p) for p in passages):
        return CitationCheck(
            written=written,
            status="narrowed",
            ref=whole,
            reason="that sub-provision was not in the passage retrieved; cited the whole provision",
        )
    return CitationCheck(written=written, status="verified", ref=ref)


def validate_citations(
    text: str, retrieved: Sequence[Chunk], corpus: CorpusIndex
) -> ValidatedAnswer:
    checks: list[CitationCheck] = []

    def rewrite(match: re.Match[str]) -> str:
        kept: list[str] = []
        instrument = ""
        for part in match.group(1).split(";"):
            written = part.strip()
            if not written:
                continue
            # "[NDPA s.24; s.25]": a part without an instrument inherits the previous one.
            candidate = (
                written if re.match(r"(?i)(NDPA|GAID)\b", written) else f"{instrument} {written}"
            )
            try:
                ref = parse_ref(candidate)
            except InvalidReferenceError:
                checks.append(
                    CitationCheck(
                        written=written,
                        status="removed",
                        reason="not a valid NDPA or GAID reference",
                    )
                )
                continue
            instrument = ref.instrument
            check = _check(ref, retrieved, corpus, written)
            checks.append(check)
            if check.ref is not None and str(check.ref) not in kept:
                kept.append(str(check.ref))
        return f" [{'; '.join(kept)}]" if kept else ""

    cleaned = _BRACKET.sub(rewrite, text)
    # Tidy the gap a removed citation leaves before punctuation: "data , and" -> "data, and".
    cleaned = re.sub(r"[ \t]+([.,;:)])", r"\1", cleaned)
    return ValidatedAnswer(text=cleaned.strip(), checks=tuple(checks))

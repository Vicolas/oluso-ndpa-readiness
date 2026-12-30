"""Check the citations in a model's answer against the corpus and what was retrieved.

Brief Section 4.3: a deterministic check confirms that every cited section or
article exists in the corpus *and* that it was actually retrieved for this
question. Unverifiable citations are removed and flagged, never shown as fact.

Citations are written inline in square brackets in the canonical form, e.g.
``[GAID Art. 10(14)]`` or ``[NDPA s.24; NDPA s.25]``. Grouped forms that models
also write (``[NDPA s.31(2)-(3)]``, ``[NDPA s.40(2), (5)]``) are expanded into
single references first. Each one ends up as:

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

from oluso.core.citations.forms import INLINE_MARK, UNCHECKED
from oluso.core.citations.refs import InvalidReferenceError, LegalRef, parse_ref
from oluso.core.citations.resolve import CorpusIndex, full_paths
from oluso.core.models import Chunk

_BRACKET = re.compile(r"\s?\[(\u2063?(?:NDPA|GAID)\b[^\[\]]{0,80})\]", re.IGNORECASE)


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
    # Level by level: "s.34(b)" must not pass as whichever "(b)" comes first in s.34.
    paths = full_paths(corpus.unit(ref), ref.path)
    completed = None
    if len(paths) == 1 and paths[0] != ref.path:
        completed = ref.model_copy(update={"path": paths[0]})
        ref = completed
    elif len(paths) > 1:
        return CitationCheck(
            written=written,
            status="narrowed",
            ref=whole,
            reason="a level is missing and more than one sub-provision fits; cited the whole "
            "provision",
        )
    found = corpus.resolve(ref) if paths else None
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
    if completed is not None:
        return CitationCheck(
            written=written,
            status="narrowed",
            ref=completed,
            reason=f"a level was missing from the reference; cited in full as {completed}",
        )
    return CitationCheck(written=written, status="verified", ref=ref)


_RANGE = re.compile(r"^(?P<head>.*?)\((?P<a>\w{1,4})\)?\s*[-–]\s*\(?(?P<b>\w{1,4})\)$")
_MAX_RANGE = 12


def _expand_range(piece: str) -> list[str]:
    """``s.31(2)-(3)`` -> ``s.31(2)``, ``s.31(3)``; ``s.39(2)(a-d)`` -> ``(a)`` ... ``(d)``.

    Only plain number or single-letter ranges are expanded, up to 12 items. Anything else
    is returned unchanged and left for the parser to accept or reject.
    """
    found = _RANGE.match(piece)
    if found is None:
        return [piece]
    head, a, b = found["head"], found["a"], found["b"]
    if a.isdigit() and b.isdigit() and 0 < int(b) - int(a) < _MAX_RANGE:
        values = [str(n) for n in range(int(a), int(b) + 1)]
    elif len(a) == len(b) == 1 and a.isalpha() and b.isalpha() and 0 < ord(b) - ord(a) < _MAX_RANGE:
        values = [chr(c) for c in range(ord(a), ord(b) + 1)]
    else:
        return [piece]
    return [f"{head}({v})" for v in values]


def _pieces(group: str) -> list[str]:
    """Split one bracket into single references, filling in what grouped forms leave out.

    ``NDPA s.24; s.25`` -> both NDPA. ``NDPA s.40(2), (5)`` -> ``NDPA s.40(5)`` for the second.
    ``NDPA s.31(2)-(3)`` -> two references.
    """
    out: list[str] = []
    instrument, previous = "", ""
    for raw in re.split(r"[;,]", group):
        piece = raw.strip()
        if not piece:
            continue
        if piece.startswith("(") and previous:
            # A sibling of the previous reference's last sub-provision.
            base = re.sub(r"\(\w{1,5}\)$", "", previous)
            piece = f"{base}{piece}"
        elif not re.match(r"(?i)(NDPA|GAID)\b", piece) and instrument:
            piece = f"{instrument} {piece}"
        if found := re.match(r"(?i)(NDPA|GAID)\b", piece):
            instrument = found.group(1).upper()
        for single in _expand_range(piece):
            out.append(single)
            previous = single
    return out


def refs_in_brackets(text: str) -> list[str]:
    """The canonical references written in a text's brackets, e.g. after validation."""
    found: list[str] = []
    for match in _BRACKET.finditer(text):
        found.extend(p.strip() for p in match.group(1).split(";") if p.strip())
    return found


def validate_citations(
    text: str, retrieved: Sequence[Chunk], corpus: CorpusIndex
) -> ValidatedAnswer:
    checks: list[CitationCheck] = []

    def rewrite(match: re.Match[str]) -> str:
        kept: list[str] = []
        group = match.group(1)
        inline = group.startswith(INLINE_MARK)  # named in the sentence, not cited
        for written in _pieces(group.lstrip(INLINE_MARK)):
            try:
                ref = parse_ref(written)
            except InvalidReferenceError:
                checks.append(
                    CitationCheck(
                        written=written,
                        status="removed",
                        reason="not a valid NDPA or GAID reference",
                    )
                )
                continue
            check = _check(ref, retrieved, corpus, written)
            checks.append(check)
            if check.ref is not None and str(check.ref) not in kept:
                kept.append(str(check.ref))
        if kept:
            return f" [{'; '.join(kept)}]"
        # A provision named in the sentence leaves words behind, so the sentence reads.
        return f" {UNCHECKED}" if inline else ""

    cleaned = _BRACKET.sub(rewrite, text)
    # Tidy the gap a removed citation leaves before punctuation: "data , and" -> "data, and".
    cleaned = re.sub(r"[ \t]+([.,;:)])", r"\1", cleaned)
    return ValidatedAnswer(text=cleaned.strip(), checks=tuple(checks))

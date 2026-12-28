"""The reference boost: notice when a question names a provision.

"What does section 40 of the NDPA require?" names its answer. Embeddings and
BM25 treat "40" as a weak signal, so the named provision can rank below a
chunk that merely mentions section 40. The boost moves the best chunk of each
named provision to the top. Whether it is kept is decided by the retrieval
evaluation, which scores the retriever with and without it.

Which instrument a reference belongs to follows from its wording: only the
NDPA has sections and only the GAID has articles and numbered schedules.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from oluso.core.citations.refs import LegalRef

_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(r"\bsch(?:edule|\.)?\s*(\d{1,2})\s*,?\s*para(?:graph|\.)?\s*(\d{1,2})\b", re.I),
        "GAID",
        "Sch. {0} para. {1}",
    ),
    (re.compile(r"\bsch(?:edule|\.)?\s*(\d{1,2})\b(?!\s*,?\s*para)", re.I), "GAID", "Sch. {0}"),
    (re.compile(r"\bart(?:icle|\.)?\s*(\d{1,2})\b", re.I), "GAID", "Art. {0}"),
    (re.compile(r"(?:\bsection\s*|\bs\.\s*)(\d{1,2})\b", re.I), "NDPA", "s.{0}"),
]


def refs_in_query(query: str) -> list[LegalRef]:
    """Whole provisions named in ``query``, in order of appearance, without repeats."""
    found: list[tuple[int, LegalRef]] = []
    for pattern, instrument, template in _PATTERNS:
        for match in pattern.finditer(query):
            unit = template.format(*(str(int(n)) for n in match.groups()))
            found.append((match.start(), LegalRef(instrument=instrument, unit=unit)))  # type: ignore[arg-type]
    refs: list[LegalRef] = []
    for _, ref in sorted(found, key=lambda pair: pair[0]):
        if ref not in refs:
            refs.append(ref)
    return refs


def named_front(
    ranking: Sequence[str], named_units: Sequence[str], unit_of: dict[str, str]
) -> list[str]:
    """The chunks the boost moves to the front: the best-ranked chunk of each named unit.

    ``ranking`` is chunk ids, best first. ``named_units`` are unit labels such as
    "NDPA s.40"; ``unit_of`` maps every searchable chunk id, in corpus order, to
    its unit label. A named unit missing from ``ranking`` contributes its first
    chunk in corpus order, so the boost works even when neither search found it.
    Only one chunk per unit moves, so a long schedule cannot fill the top five.
    """
    front: list[str] = []
    for unit in named_units:
        candidates = [c for c in ranking if unit_of.get(c) == unit]
        if not candidates:
            candidates = [c for c, u in unit_of.items() if u == unit]
        if candidates and candidates[0] not in front:
            front.append(candidates[0])
    return front


def boost_named(
    ranking: Sequence[str], named_units: Sequence[str], unit_of: dict[str, str]
) -> list[str]:
    """``ranking`` with the named units' best chunks moved to the front, in the order named."""
    front = named_front(ranking, named_units, unit_of)
    return front + [c for c in ranking if c not in front]

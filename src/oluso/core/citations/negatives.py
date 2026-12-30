"""Remove claims that the law does not require something, unless the law says so.

"The provisions do not require a licensed third party" (live run, U06) was wrong:
GAID Art. 10(14) requires one, but the model saw only part of Art. 10. A passage can
show what the law requires; it cannot show that nothing else does. So a sentence
saying the law does not require, oblige or need something, that something "can be
ignored", or that someone is "not subject to" a duty, is kept only if a passage it
cites itself says so in words such as "need not", "not required", "exempt" or "does
not apply". An uncited sentence of this kind is never kept: nothing grounds it.
Otherwise it is removed and listed under the answer, like a sentence that fails the
figures check.

This is deliberately strict: a correct sentence can be removed ("no fixed number of
days is set" for access requests). Removing a true sentence costs the reader a
detail; showing a false "you don't need to" can cost them a fine.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from oluso.core.citations.validator import refs_in_brackets
from oluso.core.models import Chunk
from oluso.core.retrieval.models import unit_label

_CLAIM = re.compile(
    r"(?i)\b(?:"
    r"(?:do|does|did) not (?:require|oblige|mandate|compel)"
    r"|(?:do|does|did) not (?:need|have) to"
    r"|(?:is|are|was|were) not (?:required|obliged|obligated|mandatory|compulsory|necessary)"
    r"|no (?:requirement|obligation|duty|need) (?:to|for)"
    r"|need not|needn't|can be (?:ignored|skipped|disregarded)"
    r"|not subject to"
    r")\b"
)
_SUPPORT = re.compile(
    r"(?i)\b(?:need not|not (?:be )?required|not obliged|no obligation|exempt(?:ed|ion)?"
    r"|(?:does|shall) not apply|not apply to|not of major importance)\b"
)
# The same sentence split as the figures check.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(])")


class NegativeClaimCheck(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    removed: tuple[str, ...]


def check_negative_claims(text: str, retrieved: Sequence[Chunk]) -> NegativeClaimCheck:
    by_unit: dict[str, list[str]] = {}
    for chunk in retrieved:
        by_unit.setdefault(unit_label(chunk), []).append(chunk.text)

    removed: list[str] = []
    kept_lines: list[str] = []
    for line in text.split("\n"):
        kept: list[str] = []
        for sentence in _SENTENCE_END.split(line):
            if _CLAIM.search(sentence):
                cited = {ref.split("(", 1)[0] for ref in refs_in_brackets(sentence)}
                passages = [t for unit in cited for t in by_unit.get(unit, [])]
                if not any(_SUPPORT.search(p) for p in passages):
                    removed.append(sentence.strip())
                    continue
            kept.append(sentence)
        kept_lines.append(" ".join(s.strip() for s in kept if s.strip()))
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(kept_lines)).strip()
    return NegativeClaimCheck(text=cleaned, removed=tuple(removed))

"""Check that the figures in an answer appear in the law it cites.

The citation validator proves that a cited provision exists and was retrieved.
It cannot prove that the provision supports the sentence. The live check of
Milestone 3 found exactly that failure: "notify within 72 hours" cited to a
schedule that never mentions 72 hours.

Figures are where a wrong answer does the most harm (deadlines, fines,
thresholds, fees), and they can be checked exactly. So every number in a
sentence must appear in a retrieved passage of a provision the sentence cites.
A sentence that fails is removed, and the answer says so. A sentence with a
figure and no citation must find that figure in some retrieved passage.

Numbers that only name provisions ("section 40", "Article 10", "(2)") and the
instruments' years are not figures and are ignored.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from oluso.core.citations.validator import refs_in_brackets
from oluso.core.models import Chunk
from oluso.core.retrieval.models import unit_label

_BRACKETS = re.compile(r"\[[^\[\]]*\]")
_PROVISION_NUMBER = re.compile(
    r"(?i)\b(?:sections?|ss?\.|articles?|arts?\.|schedules?|sch\.|paragraphs?|paras?\.|"
    r"parts?|subsections?|regulations?)\s*\d+[a-z]?(?:\s*\(\w{1,5}\))*"
)
_MARKER = re.compile(r"\(\w{1,5}\)")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_INSTRUMENT_YEARS = {"2023", "2025"}
# A sentence ends at . ! or ? followed by a space and a capital letter or an opening quote.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(])")


class FigureCheck(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    removed: tuple[str, ...]  # the sentences taken out, as written


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(text)}


def figures(sentence: str) -> set[str]:
    """The figures a sentence states, ignoring citations, provision numbers and years."""
    text = _BRACKETS.sub(" ", sentence)
    text = _PROVISION_NUMBER.sub(" ", text)
    text = _MARKER.sub(" ", text)
    return _numbers(text) - _INSTRUMENT_YEARS


def check_figures(text: str, retrieved: Sequence[Chunk]) -> FigureCheck:
    by_unit: dict[str, set[str]] = {}
    for chunk in retrieved:
        by_unit.setdefault(unit_label(chunk), set()).update(_numbers(chunk.text))
    everywhere = set().union(*by_unit.values()) if by_unit else set()

    removed: list[str] = []
    kept_lines: list[str] = []
    for line in text.split("\n"):
        kept: list[str] = []
        for sentence in _SENTENCE_END.split(line):
            stated = figures(sentence)
            if stated:
                cited_units = {ref.split("(", 1)[0] for ref in refs_in_brackets(sentence)}
                if cited_units:
                    available = set().union(*(by_unit.get(u, set()) for u in cited_units))
                else:
                    available = everywhere
                if not stated <= available:
                    removed.append(sentence.strip())
                    continue
            kept.append(sentence)
        kept_lines.append(" ".join(s.strip() for s in kept if s.strip()))
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(kept_lines)).strip()
    return FigureCheck(text=cleaned, removed=tuple(removed))

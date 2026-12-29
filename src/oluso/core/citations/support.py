"""Check that the figures in an answer appear in the law it cites.

The citation validator proves that a cited provision exists and was retrieved.
It cannot prove that the provision supports the sentence. The live check of
Milestone 3 found exactly that failure: "notify within 72 hours" cited to a
schedule that never mentions 72 hours.

Figures are where a wrong answer does the most harm (deadlines, fines,
thresholds, fees), and they can be checked exactly. So every number in a
sentence must appear in a retrieved passage of a provision the sentence cites, and
where a sub-provision is cited, in that sub-provision (or the opening line of a
level above it).
A sentence that fails is removed, and the answer says so. A sentence with a
figure and no citation must find that figure in some retrieved passage.

Numbers that only name provisions ("section 40", "Article 10", "(2)") and the
instruments' years are not figures and are ignored, in the answer *and* in the
passages, so a stated "6 months" cannot pass just because a passage has a "(6)".
Both sides are normalised the same way first: number words become digits
("seventy-two" -> 72, but a lone "one" is left alone because it is so often not a
figure), and scale words are applied ("N10 million" -> 10000000, matching the law's
"N10,000,000").
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from oluso.core.citations.refs import InvalidReferenceError, parse_ref
from oluso.core.citations.resolve import CorpusIndex, resolve_lines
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

_UNITS = {
    w: n
    for n, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ]
    )
}
_TENS = {
    w: 10 * n
    for n, w in enumerate(
        ["_", "_", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    )
    if w != "_"
}
_SCALES = {"hundred": 100, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
_WORD = "|".join([*_UNITS, *_TENS, *_SCALES])
_JOIN = r"(?:[\s-]+(?:and[\s-]+)?)"
_NUMBER_WORDS = re.compile(rf"(?i)\b(?:{_WORD})(?:{_JOIN}(?:{_WORD}))*\b")
_SCALED = re.compile(r"(?i)(\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|bn|m)\b")
_SCALE_OF = {"thousand": 1_000, "million": 1_000_000, "m": 1_000_000, "billion": 1_000_000_000}
_SCALE_OF["bn"] = 1_000_000_000


def _words_to_number(words: str) -> int:
    total = current = 0
    for word in re.split(r"[\s-]+", words.lower()):
        if word == "and":
            continue
        if word in _UNITS:
            current += _UNITS[word]
        elif word in _TENS:
            current += _TENS[word]
        elif word == "hundred":
            current = max(current, 1) * 100
        elif word in _SCALES:
            total += max(current, 1) * _SCALES[word]
            current = 0
    return total + current


def _normalise(text: str) -> str:
    """Number words to digits, then "10 million" to "10000000"."""

    def words(match: re.Match[str]) -> str:
        phrase = match.group(0)
        if phrase.lower() in {"one", "zero"} or phrase.lower() in _SCALES:
            return phrase  # "no one", "one of"; a bare "million" is handled below
        return str(_words_to_number(phrase))

    def scaled(match: re.Match[str]) -> str:
        value = float(match.group(1).replace(",", "")) * _SCALE_OF[match.group(2).lower()]
        return str(int(value)) if value.is_integer() else str(value)

    return _SCALED.sub(scaled, _NUMBER_WORDS.sub(words, text))


# A sentence ends at . ! or ? followed by a space and a capital letter or an opening quote.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(])")


class FigureCheck(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    removed: tuple[str, ...]  # the sentences taken out, as written


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(text)}


def figures(text: str) -> set[str]:
    """The figures a text states, ignoring citations, provision numbers, markers and years."""
    text = _BRACKETS.sub(" ", text)
    text = _PROVISION_NUMBER.sub(" ", text)
    text = _MARKER.sub(" ", text)
    return _numbers(_normalise(text)) - _INSTRUMENT_YEARS


def _figures_of_sub_provision(label: str, corpus: CorpusIndex) -> set[str] | None:
    """Figures in a cited sub-provision and in the opening line of each level above it.

    "72 hours [NDPA s.40(1)]" must fail even though s.40(2) says 72 hours. The opening
    lines of the levels above are included because a list item often relies on them
    ("(1) ... within six months: (a) ...").
    """
    try:
        ref = parse_ref(label)
    except InvalidReferenceError:
        return None
    unit = corpus.unit(ref)
    if unit is None or not ref.path:
        return None
    lines = resolve_lines(unit, ref.path)
    if lines is None:
        return None
    text = "\n".join(lines)
    for depth in range(1, len(ref.path)):
        above = resolve_lines(unit, ref.path[:depth])
        if above:
            text += "\n" + above[0]
    return figures(text)


def check_figures(
    text: str, retrieved: Sequence[Chunk], corpus: CorpusIndex | None = None
) -> FigureCheck:
    by_unit: dict[str, set[str]] = {}
    for chunk in retrieved:
        by_unit.setdefault(unit_label(chunk), set()).update(figures(chunk.text))
    everywhere = set().union(*by_unit.values()) if by_unit else set()

    removed: list[str] = []
    kept_lines: list[str] = []
    for line in text.split("\n"):
        kept: list[str] = []
        for sentence in _SENTENCE_END.split(line):
            stated = figures(sentence)
            if stated:
                cited = refs_in_brackets(sentence)
                if cited:
                    available: set[str] = set()
                    for label in cited:
                        narrow = _figures_of_sub_provision(label, corpus) if corpus else None
                        whole = by_unit.get(label.split("(", 1)[0], set())
                        # A sub-provision is checked against its own words (the validator
                        # has already confirmed it was in a retrieved passage).
                        available |= (narrow & whole) if narrow is not None else whole
                else:
                    available = everywhere
                if not stated <= available:
                    removed.append(sentence.strip())
                    continue
            kept.append(sentence)
        kept_lines.append(" ".join(s.strip() for s in kept if s.strip()))
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(kept_lines)).strip()
    return FigureCheck(text=cleaned, removed=tuple(removed))

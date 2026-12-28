"""Tokenising for keyword (BM25) search.

Kept deliberately simple, and measured in the retrieval evaluation before
anything cleverer (such as stemming) is added:

* lower-case; curly quotes and dashes count as separators;
* runs of letters and runs of digits are separate tokens, so the gazette's
  printed "section ż42" (NDPA s.43) still yields "42";
* thousands separators are dropped: "10,000,000" -> "10000000";
* a number with sub-provision markers is also kept whole, "10(14)", so a
  question about GAID Art. 10(14) can match those exact words;
* a short list of very common English words is removed. BM25 already gives
  them little weight, but plain-language questions are full of them.
"""

from __future__ import annotations

import re

# One readable block instead of 60 one-word lines (hence the noqa for SIM905).
STOPWORDS = frozenset(
    """a an and are as at be been but by can could do does for from had has have how i if in
    into is it its me my of on or our so than that the their them then there these they this
    to us was we were what when where which who will with would you your""".split()  # noqa: SIM905
)

_GROUPED_NUMBER = re.compile(r"(?<=\d),(?=\d{3}\b)")
_SUBPROVISION_NUMBER = re.compile(r"\b\d{1,3}(?:\([0-9a-z]{1,5}\))+")
_TOKEN = re.compile(r"[^\W\d_]+|\d+")


def tokenize(text: str) -> list[str]:
    """Split text into BM25 tokens (see the module docstring for the rules)."""
    text = _GROUPED_NUMBER.sub("", text.lower())
    tokens = [t for t in _TOKEN.findall(text) if t not in STOPWORDS]
    tokens.extend(_SUBPROVISION_NUMBER.findall(text))
    return tokens

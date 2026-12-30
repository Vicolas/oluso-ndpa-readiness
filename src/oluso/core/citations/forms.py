"""Bring citations written in other forms into square brackets, so they are checked.

Models are asked to cite as ``[NDPA s.34(1)]``, but they also write ``(NDPA s.34)``
or name a provision in the sentence itself ("GAID Art.27 lists ..."). The citation
check reads only square brackets, so such answers were withheld even when right,
and a provision named in plain text was shown without being checked at all.

``bracket_citations`` rewrites both forms into square brackets before the check:

- a round bracket holding only references becomes a square one:
  ``(NDPA s.34; GAID Art. 27)`` -> ``[NDPA s.34; GAID Art. 27]``;
- a reference in the sentence is bracketed where it stands:
  ``GAID Art.27 lists`` -> ``[GAID Art. 27] lists``. Bracketed in place, it is
  checked like any other; if the check removes it, the words
  ``a provision Olùṣọ́ could not check`` take its place, so the sentence still reads
  and says plainly that the reference was not confirmed.

Only the canonical instrument names are read (NDPA, GAID). "Section 34 of the Act"
is left alone: it names no instrument the check can confirm.
"""

from __future__ import annotations

import re

from oluso.core.citations.refs import InvalidReferenceError, parse_ref

# A reference in canonical or near-canonical spelling: "NDPA s.34(1)(b)", "GAID Art.27",
# "GAID Sch. 7 para. 4(b)". Sub-provisions are at most five letters or digits each.
_REF = (
    r"(?:NDPA|GAID)\s+"
    r"(?:s\.\s?\d+|Art\.\s?\d+|Sch\.\s?\d+(?:\s+para\.\s?\d+)?)"
    r"(?:\([0-9a-z]{1,5}\))*"
)
_REF_RE = re.compile(_REF)
_ROUND = re.compile(rf"\(\s*({_REF}(?:\s*[;,]\s*(?:{_REF}|\([0-9a-z]{{1,5}}\)))*)\s*\)")
_SQUARE = re.compile(r"\[[^\[\]]*\]")
UNCHECKED = "a provision Olùṣọ́ could not check"
# Marks a reference bracketed from plain text, so a removal can leave words behind.
INLINE_MARK = "\u2063"  # invisible separator; removed before anything is shown


def _canonical(written: str) -> str | None:
    try:
        spaced = re.sub(r"(Art|Sch|para)\.(\d)", r"\1. \2", written)
        return str(parse_ref(re.sub(r"\s+", " ", spaced).replace("s. ", "s.")))
    except InvalidReferenceError:
        return None


def _outside_square(text: str, pattern: re.Pattern[str], replace) -> str:
    """Apply ``replace`` to matches of ``pattern`` that are not inside square brackets."""
    out, last = [], 0
    for square in _SQUARE.finditer(text):
        out.append(pattern.sub(replace, text[last : square.start()]))
        out.append(square.group(0))
        last = square.end()
    out.append(pattern.sub(replace, text[last:]))
    return "".join(out)


def bracket_citations(text: str) -> str:
    def round_to_square(match: re.Match[str]) -> str:
        return f"[{match.group(1)}]"

    def inline(match: re.Match[str]) -> str:
        canonical = _canonical(match.group(0))
        return f"[{INLINE_MARK}{canonical}]" if canonical else match.group(0)

    text = _outside_square(text, _ROUND, round_to_square)
    return _outside_square(text, _REF_RE, inline)

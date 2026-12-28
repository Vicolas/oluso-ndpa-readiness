"""Plain characters for model output before it is checked.

Hosted models often write typographic characters that look ordinary but are not:
non-breaking hyphens ("seventy‑two"), en dashes in ranges ("(2)–(3)") and
narrow or non-breaking spaces as thousands separators ("N100 000"). The checks
match plain characters, so a correct, correctly cited sentence was being removed
(found in the second live run). Normalising first keeps the checks simple.
"""

from __future__ import annotations

import re

# U+2010 hyphen, U+2011 non-breaking hyphen, U+2012 figure dash, U+2013 en dash,
# U+2014 em dash, U+2015 horizontal bar, U+2212 minus sign.
_DASHES = re.compile("[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")
# Non-breaking, figure, thin and narrow no-break spaces.
_SPACES = "\u00a0\u2007\u2009\u202f"
_DIGIT_GROUP = re.compile(rf"(?<=\d)[{_SPACES}](?=\d{{3}}(?!\d))")
_OTHER_SPACE = re.compile(rf"[{_SPACES}]")


def plain(text: str) -> str:
    """Typographic dashes, hyphens and spaces replaced by their plain forms."""
    text = _DIGIT_GROUP.sub("", text)  # "100 000" (narrow space) -> "100000"
    text = _OTHER_SPACE.sub(" ", text)
    # A dash joining two words or numbers becomes a hyphen; a spaced dash stays a pause.
    text = re.sub(rf"(?<=\w){_DASHES.pattern}(?=\w)", "-", text)
    text = re.sub(rf"(?<=\)){_DASHES.pattern}(?=\()", "-", text)  # "(2)–(3)"
    return text

"""Legal references: parse "GAID Art. 10(14)" into structure, and format it back.

One canonical written form is used everywhere: in the reference register, in
prompts, in LLM answers (M3) and in generated documents (M7).

=====================  =======================  ==========================
Written form           unit (whole provision)   path (sub-provisions)
=====================  =======================  ==========================
``NDPA s.32``          ``s.32``                 ``()``
``NDPA s.3(1)``        ``s.3``                  ``("1",)``
``NDPA Sch.``          ``Sch.``                 ``()``
``GAID Art. 7(c)``     ``Art. 7``               ``("c",)``
``GAID Art. 10(14)``   ``Art. 10``              ``("14",)``
``GAID Sch. 10``       ``Sch. 10``              ``()``
``GAID Sch. 7 para.    ``Sch. 7 para. 1``       ``("1", "c")``
1(1)(c)``
``GAID Title``         ``Title``                ``()``
``GAID Preamble``      ``Preamble``             ``()``
``GAID Closing``       ``Closing``              ``()``
=====================  =======================  ==========================

The parser is lenient about spacing and the dot ("s 32", "Art.10 (14)") so it
can read references written by people and models, and always formats them
back in the canonical form.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

from oluso.core.models import Instrument


class InvalidReferenceError(ValueError):
    """Raised when a string is not a recognisable NDPA or GAID reference."""


class LegalRef(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: Instrument
    unit: str  # canonical unit reference, matching CorpusUnit.section_or_article
    path: tuple[str, ...] = ()  # sub-provision markers, outermost first

    def __str__(self) -> str:
        return f"{self.instrument} {self.unit}{''.join(f'({p})' for p in self.path)}"


_PATH = r"((?:\s?\([0-9a-z]{1,5}\))*)"
_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(rf"^s\.?\s?(\d{{1,2}}){_PATH}$", re.I), "s.{0}"),
    (re.compile(rf"^art(?:icle)?\.?\s?(\d{{1,2}}){_PATH}$", re.I), "Art. {0}"),
    (
        re.compile(
            rf"^sch(?:edule)?\.?\s?(\d{{1,2}})\s?para(?:graph)?\.?\s?(\d{{1,2}}){_PATH}$", re.I
        ),
        "Sch. {0} para. {1}",
    ),
    (re.compile(rf"^sch(?:edule)?\.?\s?(\d{{1,2}}){_PATH}$", re.I), "Sch. {0}"),
    (re.compile(rf"^sch(?:edule)?\.?{_PATH}$", re.I), "Sch."),
    (re.compile(r"^title()$", re.I), "Title"),
    (re.compile(r"^preamble()$", re.I), "Preamble"),
    (re.compile(r"^closing()$", re.I), "Closing"),
]
_PATH_ITEM = re.compile(r"\(([0-9a-z]{1,5})\)")


def parse_ref(text: str) -> LegalRef:
    """Parse a written reference such as ``"GAID Art. 10(14)"``.

    Raises ``InvalidReferenceError`` if the text is not a valid reference.
    """
    cleaned = " ".join(text.strip().split())
    instrument, _, rest = cleaned.partition(" ")
    instrument = instrument.upper()
    if instrument not in ("NDPA", "GAID"):
        raise InvalidReferenceError(f"unknown instrument in reference: {text!r}")
    for pattern, template in _PATTERNS:
        match = pattern.match(rest)
        if not match:
            continue
        *numbers, path_text = match.groups()
        unit = template.format(*(str(int(n)) for n in numbers))
        if instrument == "NDPA" and unit.startswith(("Art.", "Title", "Preamble", "Closing")):
            raise InvalidReferenceError(f"the NDPA has sections, not {unit!r}: {text!r}")
        if instrument == "GAID" and (unit.startswith("s.") or unit == "Sch."):
            raise InvalidReferenceError(f"the GAID has articles and numbered schedules: {text!r}")
        path = tuple(_PATH_ITEM.findall(path_text or ""))
        return LegalRef(instrument=instrument, unit=unit, path=path)  # type: ignore[arg-type]
    raise InvalidReferenceError(f"not a recognised reference: {text!r}")

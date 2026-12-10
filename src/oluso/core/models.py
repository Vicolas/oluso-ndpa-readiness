"""Core domain models (Pydantic v2).

M0 defines only the models that the interfaces in ``core/interfaces.py`` need.
Later milestones add OrgProfile, ReadinessReport and so on.

Tenant readiness (brief Section 3.4): domain objects that a future white-label
version would scope per DPCO carry an optional ``tenant_id``. It is ``None`` in
this single-tenant build. Adding the field now means multi-tenancy later is a
data change, not a refactor of every signature.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Default brand colour. Chosen for readable contrast with white text (WCAG AA).
DEFAULT_PRIMARY_COLOUR = "#1F4E5F"


class Branding(BaseModel):
    """Presentation settings applied to the UI and to every generated document.

    The branding switcher (M8) and the white-label product both work by swapping
    this object; nothing else in the code should hard-code a firm name or colour.
    """

    model_config = ConfigDict(frozen=True)

    firm_name: str = "Olùṣọ́"
    tagline: str = "Know where you stand before the audit."
    primary_colour: str = Field(default=DEFAULT_PRIMARY_COLOUR, pattern=r"^#[0-9A-Fa-f]{6}$")
    # Logos uploaded through the switcher live in session memory only, so the
    # model stores bytes rather than a path on disk.
    logo_bytes: bytes | None = None
    # An *additional* line a DPCO may add. It never replaces the standard
    # disclaimer in core/disclaimer.py, which always appears.
    custom_disclaimer: str | None = None
    tenant_id: str | None = None


class Message(BaseModel):
    """One turn in an LLM conversation."""

    role: Literal["system", "user", "assistant"]
    content: str


class LLMResult(BaseModel):
    """What every LLMProvider returns, whichever vendor produced it.

    The metadata feeds the UI's "How this was produced" panel (brief Section 4.3).
    ``data_leaves_machine`` lets Pilot Mode prove that nothing went to a hosted
    provider.
    """

    text: str
    provider: str
    model: str
    latency_ms: float
    data_leaves_machine: bool
    input_tokens: int | None = None
    output_tokens: int | None = None


Instrument = Literal["NDPA", "GAID"]


class CorpusUnit(BaseModel):
    """One citable provision, whole and unsplit: an NDPA section, a GAID article,
    a GAID schedule (or one numbered paragraph of Schedule 7), or a preamble.

    ``section_or_article`` is the canonical unit reference used in citations,
    e.g. ``"s.32"``, ``"Art. 10"``, ``"Sch. 7 para. 2"``, ``"Preamble"``.
    In ``text``, every numbered or lettered sub-provision such as ``(14)``,
    ``(c)``, ``c)`` or ``iv.`` starts on a new line, so a citation like
    ``Art. 10(14)`` can be resolved to the exact words it points at.
    """

    model_config = ConfigDict(frozen=True)

    unit_id: str
    instrument: Instrument
    part: str | None = None
    section_or_article: str
    title: str | None = None
    page: int
    page_end: int
    text: str
    # The PDF page on which each line of ``text`` (split on "\n") starts. The
    # chunker uses it to give each chunk accurate page numbers.
    line_pages: tuple[int, ...]
    corpus_version: str


class Chunk(BaseModel):
    """A retrievable piece of the NDPA or GAID, with the metadata needed to cite it.

    Long units are split into several chunks; ``unit_id`` points back to the
    whole provision.
    """

    model_config = ConfigDict(frozen=True)

    chunk_id: str
    unit_id: str
    instrument: Instrument
    part: str | None = None
    section_or_article: str
    title: str | None = None
    page: int
    page_end: int
    text: str
    corpus_version: str

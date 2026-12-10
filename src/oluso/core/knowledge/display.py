"""Display corrections: fix extraction artefacts for readers, never the law itself.

The corpus text stays exactly as extracted (it is what citations, retrieval and
the reference tests rely on). The Library reader (M8) passes a unit's text
through ``display_text`` so that artefacts such as the GAID's signature date read
naturally. Corrections are data in ``display_corrections.yaml``.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

import yaml
from pydantic import BaseModel, ConfigDict, Field

CORRECTIONS_FILE = "display_corrections.yaml"


class DisplayCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    unit_id: str
    find: str = Field(min_length=1)
    replace: str
    reason: str
    reference: str = Field(pattern=r"^REF-[A-Z0-9-]+$")


class DisplayCorrections(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    corrections: list[DisplayCorrection]


@lru_cache
def load_display_corrections() -> DisplayCorrections:
    text = resources.files("oluso.core.knowledge").joinpath(CORRECTIONS_FILE).read_text("utf-8")
    return DisplayCorrections.model_validate(yaml.safe_load(text))


def display_text(unit_id: str, text: str, corrections: DisplayCorrections | None = None) -> str:
    """The text a reader should see for ``unit_id``.

    Raises ``ValueError`` if a correction's ``find`` text is not present exactly
    once: better to fail loudly than to show an uncorrected or mangled provision.
    """
    for c in (corrections or load_display_corrections()).corrections:
        if c.unit_id != unit_id:
            continue
        if text.count(c.find) != 1:
            raise ValueError(f"display correction for {unit_id} does not match the text once")
        text = text.replace(c.find, c.replace)
    return text

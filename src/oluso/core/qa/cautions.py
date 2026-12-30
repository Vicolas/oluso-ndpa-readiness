"""Cautions for answers that cite provisions the law leaves unclear (``ask_cautions.yaml``)."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

import yaml
from pydantic import BaseModel, ConfigDict

from oluso.core.citations.refs import parse_ref

CAUTIONS_FILE = "ask_cautions.yaml"


class ProvisionCaution(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    provision: str
    why: str
    text: str


class CautionFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    cautions: tuple[ProvisionCaution, ...]


@lru_cache
def load_cautions() -> CautionFile:
    raw = resources.files("oluso.core.knowledge").joinpath(CAUTIONS_FILE).read_text("utf-8")
    return CautionFile.model_validate(yaml.safe_load(raw))


def cautions_for(citations: list[str]) -> list[str]:
    """The cautions for the provisions an answer cites, each once, in file order."""
    units = {str(parse_ref(c).model_copy(update={"path": ()})) for c in citations}
    return [c.text for c in load_cautions().cautions if c.provision in units]

"""Provisions that belong together, so one found brings the others (ADR 0015).

The first live runs showed answers missing a provision that the provision they did find
depends on: a DPO question found NDPA s.32 ("a data controller of major importance shall
designate...") but not GAID Sch. 7, which says who is of major importance (U02, U03).

Links come from two places:

- **The law's own cross-references.** A provision that names another ("Section 32 of the
  NDP Act", "Schedule 7", "Article 10") links to it. An NDPA section also links to the
  GAID articles that name it, because those articles say how the section is applied
  (GAID Art. 11 applies NDPA s.32). Found from the text, so they need no review.
- **Defined terms** (``provision_links.yaml``): a provision using a term such as
  "major importance" links to the provisions that settle who it covers.

``linked`` returns them in a fixed order: defined terms first, then references the
provision itself makes, then GAID articles applying it.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from functools import lru_cache
from importlib import resources

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

from oluso.core.citations.refs import parse_ref
from oluso.core.models import Chunk
from oluso.core.retrieval.models import unit_label

LINKS_FILE = "provision_links.yaml"

# Not the Constitution's: "Section 37 of the 1999 Constitution" (GAID Art. 28) is no NDPA link.
_NOT_CONSTITUTION = r"(?![^.;]{0,20}\bConstitution)"
_SECTION = re.compile(rf"\b[Ss]ections? (\d+)\b{_NOT_CONSTITUTION}")
_ARTICLE = re.compile(rf"\bArticles? (\d+)\b{_NOT_CONSTITUTION}")
_SCHEDULE = re.compile(r"\bSchedule (\d+)\b")


class TermLink(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    term: str
    provisions: tuple[str, ...]

    @field_validator("provisions")
    @classmethod
    def _whole(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(str(parse_ref(v)) for v in values)


class LinkFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    terms: tuple[TermLink, ...]


@lru_cache
def load_term_links() -> LinkFile:
    text = resources.files("oluso.core.knowledge").joinpath(LINKS_FILE).read_text("utf-8")
    return LinkFile.model_validate(yaml.safe_load(text))


def _references(label: str, text: str) -> list[str]:
    """Provisions named in ``text``, in the order they appear, as canonical labels."""
    found: list[tuple[int, str]] = []
    # In both instruments a bare "section N" means the NDPA (the GAID calls it the NDP Act).
    found += [(m.start(), f"NDPA s.{m.group(1)}") for m in _SECTION.finditer(text)]
    if label.startswith("GAID"):
        found += [(m.start(), f"GAID Art. {m.group(1)}") for m in _ARTICLE.finditer(text)]
        found += [(m.start(), f"GAID Sch. {m.group(1)}") for m in _SCHEDULE.finditer(text)]
    return [ref for _, ref in sorted(found)]


class ProvisionLinks:
    """Links between whole provisions, and a passage to show for each provision."""

    def __init__(self, chunks: Sequence[Chunk], terms: LinkFile | None = None) -> None:
        text: dict[str, str] = defaultdict(str)
        self.first: dict[str, Chunk] = {}
        for chunk in chunks:
            label = unit_label(chunk)
            text[label] += " " + chunk.text
            self.first.setdefault(label, chunk)
        known = set(text)
        self._cites: dict[str, list[str]] = {}
        applied_by: dict[str, list[str]] = defaultdict(list)
        for label, body in text.items():
            refs = [r for r in dict.fromkeys(_references(label, body)) if r in known and r != label]
            self._cites[label] = refs
            if label.startswith("GAID"):
                for ref in refs:
                    if ref.startswith("NDPA"):
                        applied_by[ref].append(label)
        self._applied_by = dict(applied_by)
        terms = terms or load_term_links()
        self._terms: dict[str, list[str]] = {}
        for label, body in text.items():
            lowered = body.lower()
            self._terms[label] = [
                p
                for t in terms.terms
                if t.term in lowered
                for p in t.provisions
                if p in known and p != label
            ]

    def linked(self, label: str) -> list[str]:
        out = [*self._terms.get(label, []), *self._cites.get(label, [])]
        out += self._applied_by.get(label, [])
        return list(dict.fromkeys(out))

    def passage(self, label: str) -> Chunk | None:
        return self.first.get(label)

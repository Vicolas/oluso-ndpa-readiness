"""Signposts for search: everyday words that point to a provision (``topic_map.yaml``).

``topic_ranking`` turns a question into a ranking of provisions by how many of their
phrases it contains. The retriever fuses that ranking with BM25 and embeddings, so a
question about "our payroll company" reaches NDPA s.29 even when neither the question
nor its rewording uses the law's word "processor".
"""

from __future__ import annotations

import re
from functools import lru_cache
from importlib import resources

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

from oluso.core.citations.refs import parse_ref

TOPIC_MAP_FILE = "topic_map.yaml"


class Topic(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    provision: str
    phrases: tuple[str, ...]

    @field_validator("provision")
    @classmethod
    def _whole_provision(cls, value: str) -> str:
        ref = parse_ref(value)
        if ref.path:
            raise ValueError(f"topics name whole provisions, not {value!r}")
        return str(ref)


class TopicMap(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    topics: tuple[Topic, ...]


@lru_cache
def load_topic_map() -> TopicMap:
    text = resources.files("oluso.core.knowledge").joinpath(TOPIC_MAP_FILE).read_text("utf-8")
    return TopicMap.model_validate(yaml.safe_load(text))


@lru_cache
def _patterns() -> tuple[tuple[str, tuple[re.Pattern[str], ...]], ...]:
    out = []
    for topic in load_topic_map().topics:
        patterns = tuple(
            re.compile(rf"(?<![\w-]){re.escape(p.lower())}(?:s|es)?(?![\w-])")
            for p in topic.phrases
        )
        out.append((topic.provision, patterns))
    return tuple(out)


def topic_ranking(query: str) -> list[str]:
    """Provisions whose phrases appear in ``query``, most phrases first; ties keep file order."""
    text = " ".join(query.lower().replace("’", "'").split())
    hits: dict[str, int] = {}
    for provision, patterns in _patterns():
        found = sum(1 for p in patterns if p.search(text))
        if found:
            hits[provision] = hits.get(provision, 0) + found
    return sorted(hits, key=lambda unit: -hits[unit])

"""Provisions that belong together (core/retrieval/links.py, ADR 0015)."""

from __future__ import annotations

from functools import lru_cache

from oluso.adapters.corpus_files import load_chunks
from oluso.config import load_sources
from oluso.core.retrieval.links import ProvisionLinks, load_term_links
from oluso.core.retrieval.models import unit_label
from oluso.core.retrieval.selection import select_passages


@lru_cache
def chunks() -> tuple:
    return tuple(load_chunks(load_sources().processed_path()))


@lru_cache
def links() -> ProvisionLinks:
    return ProvisionLinks(chunks())


def by_id(*ids: str) -> list:
    table = {c.chunk_id: c for c in chunks()}
    return [table[i] for i in ids]


def test_a_dpo_question_brings_the_provisions_on_major_importance() -> None:
    # U02/U03: NDPA s.32 uses "major importance"; GAID Art. 11 applies s.32.
    linked = links().linked("NDPA s.32")
    for label in ("GAID Art. 8", "GAID Sch. 7 para. 1", "GAID Sch. 7 para. 3", "GAID Art. 11"):
        assert label in linked


def test_links_follow_the_laws_own_references_both_ways() -> None:
    assert "NDPA s.40" in links().linked("GAID Art. 33")  # Art. 33 names s.40
    assert "GAID Art. 33" in links().linked("NDPA s.40")  # and applies it
    assert "NDPA s.29" in links().linked("GAID Art. 34")


def test_the_constitutions_sections_are_not_ndpa_links() -> None:
    # GAID Art. 28 cites "Section 37 of the 1999 Constitution", not NDPA s.37.
    assert "NDPA s.37" not in links().linked("GAID Art. 28")


def test_every_term_link_names_a_provision_in_the_corpus() -> None:
    known = {unit_label(c) for c in chunks()}
    for term in load_term_links().terms:
        assert set(term.provisions) <= known, term.term


def test_linked_provisions_take_only_the_places_kept_for_them() -> None:
    found = by_id("ndpa-s-32-01", "ndpa-s-24-01", "ndpa-s-25-01", "ndpa-s-30-01")
    chosen = select_passages([found], budget=6, links=links(), link_places=2)
    labels = [unit_label(c) for c in chosen]
    assert len(labels) == 6 and len(set(labels)) == 6
    assert labels[:4] == ["NDPA s.32", "NDPA s.24", "NDPA s.25", "NDPA s.30"]
    assert "GAID Art. 8" in labels[4:]  # s.32's first link


def test_no_links_means_the_same_choice_as_before() -> None:
    found = by_id("ndpa-s-32-01", "ndpa-s-24-01", "ndpa-s-25-01")
    assert select_passages([found], budget=2) == select_passages(
        [found], budget=2, links=None, link_places=3
    )

"""The committed processed corpus is complete, clean and well-formed.

These tests read corpus/processed/ only, so they run in CI without the PDFs.
"""

from __future__ import annotations

import re

import pytest

from oluso.adapters.corpus_files import load_chunks, load_manifest, load_units
from oluso.config import load_sources
from oluso.corpus.chunking import MAX_WORDS, body_word_count

SOURCES = load_sources()
PROCESSED = SOURCES.processed_path()
UNITS = load_units(PROCESSED)
CHUNKS = load_chunks(PROCESSED)
MANIFEST = load_manifest(PROCESSED)


def refs(instrument: str) -> list[str]:
    return [u.section_or_article for u in UNITS if u.instrument == instrument]


def test_every_ndpa_section_and_the_schedule_present_in_order() -> None:
    assert refs("NDPA") == [f"s.{n}" for n in range(1, 67)] + ["Sch."]


def test_every_gaid_article_and_schedule_present_in_order() -> None:
    expected = ["Title", "Preamble"] + [f"Art. {n}" for n in range(1, 53)]
    for n in range(1, 11):
        expected.append(f"Sch. {n}")
        if n == 7:
            expected += [f"Sch. 7 para. {p}" for p in range(1, 8)]
    expected.append("Closing")
    assert refs("GAID") == expected


def test_units_have_complete_metadata() -> None:
    ids = [u.unit_id for u in UNITS]
    assert len(ids) == len(set(ids))
    for unit in UNITS:
        assert unit.text.strip(), unit.unit_id
        assert unit.title, unit.unit_id
        assert unit.corpus_version == SOURCES.corpus_version
        assert 1 <= unit.page <= unit.page_end
        assert len(unit.line_pages) == len(unit.text.split("\n"))
        if unit.instrument == "NDPA" and unit.section_or_article.startswith("s."):
            assert unit.part and unit.part.startswith("Part "), unit.unit_id


@pytest.mark.parametrize(
    "leak",
    [
        r"2023 No\. 37",  # NDPA gazette running header
        r"\bA 7[0-9]{2}\b",  # NDPA gazette page numbers such as "A 724"
        r"ARRANGEMENT OF (SECTIONS|ARTICLES)",  # contents pages
        r"EXPLANATORY MEMORANDUM",  # not enacted text
        r"\bCommence- ment\b",  # an NDPA margin note
    ],
)
def test_no_page_furniture_leaks_into_text(leak: str) -> None:
    pattern = re.compile(leak)
    offenders = [u.unit_id for u in UNITS if pattern.search(u.text)]
    assert not offenders, f"{leak!r} found in {offenders}"


def test_ndpa_titles_come_from_arrangement_of_sections() -> None:
    by_ref = {u.section_or_article: u for u in UNITS if u.instrument == "NDPA"}
    assert by_ref["s.32"].title == "Data Protection Officers"
    assert by_ref["s.33"].title == "Data protection compliance services"
    assert by_ref["s.65"].title == "Interpretation"


def test_chunks_are_bounded_and_point_to_units() -> None:
    unit_ids = {u.unit_id for u in UNITS}
    chunk_ids = [c.chunk_id for c in CHUNKS]
    assert len(chunk_ids) == len(set(chunk_ids))
    for chunk in CHUNKS:
        assert chunk.unit_id in unit_ids
        assert 0 < body_word_count(chunk) <= MAX_WORDS, chunk.chunk_id
        assert chunk.text.startswith(f"{chunk.instrument} {chunk.section_or_article}")
        assert chunk.corpus_version == SOURCES.corpus_version


def test_every_unit_is_covered_by_chunks() -> None:
    assert {c.unit_id for c in CHUNKS} == {u.unit_id for u in UNITS}


def test_manifest_matches_outputs_and_sources() -> None:
    assert MANIFEST["corpus_version"] == SOURCES.corpus_version
    assert MANIFEST["corpus_as_at"] == SOURCES.corpus_as_at.isoformat()
    for doc in MANIFEST["documents"]:
        assert re.fullmatch(r"[0-9a-f]{64}", doc["sha256"])
        assert doc["units"] == sum(1 for u in UNITS if u.instrument == doc["short_name"])
        assert doc["chunks"] == sum(1 for c in CHUNKS if c.instrument == doc["short_name"])
    assert "not redistributed" in MANIFEST["attribution"]

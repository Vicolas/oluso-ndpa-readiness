"""The committed processed corpus is complete, clean and well-formed.

These tests read corpus/processed/ only, so they run in CI without the PDFs.
"""

from __future__ import annotations

import re

import pytest

from oluso.adapters.corpus_files import load_chunks, load_manifest, load_units
from oluso.config import load_sources
from oluso.core.citations.refs import parse_ref
from oluso.core.citations.resolve import CorpusIndex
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


def test_numbered_subprovisions_run_in_order_in_every_unit() -> None:
    # A wrapped "(1)" taken as a new subsection would break the run (NDPA s.48 once did).
    for unit in UNITS:
        lines = unit.text.split("\n")
        numbers = [int(m.group(1)) for line in lines if (m := re.match(r"^\((\d+)\)\s", line))]
        assert numbers == list(range(1, len(numbers) + 1)), unit.unit_id
        merged = re.search(r"[.;:] \(\d+\) [A-Z]", unit.text)
        assert merged is None, f"{unit.unit_id}: {merged.group(0) if merged else ''}"


@pytest.mark.parametrize(
    ("ref", "opening"),
    [
        ("NDPA s.48(3)", "(3) A penalty or remedial fee under subsection (2)(d)"),
        ("NDPA s.48(4)", "(4) The “higher maximum amount” shall be the greater of"),
        ("NDPA s.48(5)", "(5) The “standard maximum amount” shall be the greater of"),
        ("NDPA s.48(6)", "(6) The Commission shall, in determining the sanctions"),
    ],
)
def test_ndpa_s48_subsections_resolve(ref: str, opening: str) -> None:
    resolved = CorpusIndex(UNITS).resolve(parse_ref(ref))
    assert resolved is not None
    assert resolved.text.startswith(opening)
    assert resolved.page == 32


def test_wrapped_schedule_7_paragraph_title_is_joined() -> None:
    para6 = next(u for u in UNITS if u.unit_id == "gaid-sch-7-para-6")
    assert para6.title is not None
    assert para6.title.endswith("Data Processors of Major Importance")
    assert para6.text.startswith("In line with section 44(6) of the NDP Act")


def test_no_private_use_characters() -> None:
    # Word's Symbol-font bullet (U+F0B7) is stored as "•", as printed.
    def private_use(text: str) -> bool:
        return any(0xE000 <= ord(c) <= 0xF8FF for c in text)

    offenders = [u.unit_id for u in UNITS if private_use(u.text + (u.title or ""))]
    assert not offenders


def test_ndpa_s43_keeps_the_printed_stray_character() -> None:
    # The gazette itself prints "section ż42" (checked against the PDF), so the corpus
    # keeps it, as it keeps "Apa rt" in GAID Sch. 7 para. 4. See docs/regulatory-notes.md.
    s43 = next(u for u in UNITS if u.unit_id == "ndpa-s-43")
    assert "under section ż42 of this Act" in s43.text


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

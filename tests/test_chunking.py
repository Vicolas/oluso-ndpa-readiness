"""Chunking rules, on small made-up units (no PDFs, no corpus)."""

from __future__ import annotations

from oluso.core.models import CorpusUnit
from oluso.corpus.chunking import MAX_WORDS, OVERLAP_MAX_WORDS, body_word_count, chunk_unit
from oluso.corpus.structure import join_lines


def make_unit(lines: list[str], pages: list[int] | None = None) -> CorpusUnit:
    return CorpusUnit(
        unit_id="gaid-art-99",
        instrument="GAID",
        section_or_article="Art. 99",
        title="Test Article",
        page=1,
        page_end=max(pages or [1]),
        text="\n".join(lines),
        line_pages=tuple(pages or [1] * len(lines)),
        corpus_version="test",
    )


def words(n: int, word: str = "word") -> str:
    return " ".join([word] * n)


def test_short_unit_is_one_chunk_with_heading() -> None:
    chunks = chunk_unit(make_unit(["(1) A short provision.", "(2) Another one."]))
    assert len(chunks) == 1
    assert chunks[0].text.startswith("GAID Art. 99 — Test Article\n(1) A short provision.")
    assert chunks[0].chunk_id == "gaid-art-99-01"
    assert chunks[0].unit_id == "gaid-art-99"


def test_long_unit_splits_at_subprovisions_with_overlap() -> None:
    lines = [f"({i}) {words(60, f'w{i}')}" for i in range(1, 11)]  # 10 x 61 words
    chunks = chunk_unit(make_unit(lines, pages=[1, 1, 1, 2, 2, 2, 3, 3, 3, 3]))
    assert len(chunks) > 1
    for chunk in chunks:
        assert body_word_count(chunk) <= MAX_WORDS
        # Every chunk body starts at a sub-provision boundary.
        assert chunk.text.split("\n")[1].startswith("(")
    # Overlap: each follow-on chunk repeats the last block of the one before.
    for before, after in zip(chunks, chunks[1:], strict=False):
        assert before.text.split("\n")[-1] == after.text.split("\n")[1]
    # Page numbers follow the blocks.
    assert chunks[0].page == 1
    assert chunks[-1].page_end == 3


def test_long_last_block_is_not_repeated_as_overlap() -> None:
    lines = [f"(1) {words(300)}", f"(2) {words(OVERLAP_MAX_WORDS + 10)}", f"(3) {words(300)}"]
    chunks = chunk_unit(make_unit(lines))
    assert [c.text.split("\n")[1][:3] for c in chunks] == ["(1)", "(2)", "(3)"]


def test_wall_of_text_is_split_by_sentences_then_words() -> None:
    sentence = f"{words(40)}."
    long_line = " ".join([sentence] * 30) + " " + words(900)  # ~2,100 words, one block
    chunks = chunk_unit(make_unit([long_line]))
    assert len(chunks) >= 6
    assert all(body_word_count(c) <= MAX_WORDS for c in chunks)
    total = sum(body_word_count(c) for c in chunks)
    assert total >= len(long_line.split())  # nothing lost (overlap may add)


def test_join_lines_keeps_breaks_only_before_subprovisions() -> None:
    text, pages = join_lines(
        [
            ("(1) A data controller shall carry out periodic", 1),
            ("compliance audit of its activities.", 1),
            ("(2) In order to carry out a risk-", 2),
            ("based approach;", 3),  # hyphenated word across a page break stays whole
            ("a) first item", 3),
            ("iv. Electric Power; and", 3),
            ("continued on the next page", 4),  # page break: new line, new page
        ]
    )
    assert text.split("\n") == [
        "(1) A data controller shall carry out periodic compliance audit of its activities.",
        "(2) In order to carry out a risk-based approach;",
        "a) first item",
        "iv. Electric Power; and",
        "continued on the next page",
    ]
    assert pages == [1, 2, 3, 3, 4]


def test_join_lines_ignores_out_of_sequence_numbers() -> None:
    # GAID Sch. 7 para. 7(2): "... within twelve" / "(12) calendar months."
    text, _ = join_lines(
        [("(2) no fee for the new processor within twelve", 1), ("(12) calendar months.", 1)]
    )
    assert text == "(2) no fee for the new processor within twelve (12) calendar months."


def test_join_lines_does_not_restart_numbering_at_one() -> None:
    # NDPA s.48(2): "... under subsection" / "(1) shall include —" is a cross-reference
    # that wrapped, not a new subsection; the real (3) must still start a line.
    text, _ = join_lines(
        [
            ("(1) The Commission may act.", 1),
            ("(2) An order made under subsection", 1),
            ("(1) shall include —", 1),
            ("(a) a remedy.", 1),
            ("(3) A penalty may be imposed.", 1),
        ]
    )
    assert text.split("\n") == [
        "(1) The Commission may act.",
        "(2) An order made under subsection (1) shall include —",
        "(a) a remedy.",
        "(3) A penalty may be imposed.",
    ]

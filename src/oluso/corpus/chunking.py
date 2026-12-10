"""Step 3 of the corpus pipeline: split units into retrieval-sized chunks.

Rules (see docs/adr/0004-structure-aware-chunking.md):

1. **Never cross a unit boundary.** A chunk belongs to exactly one section,
   article or schedule paragraph, so every chunk has one unambiguous citation.
2. **Short units stay whole** (up to ``MAX_WORDS``). Most NDPA sections and
   GAID articles are short enough.
3. **Long units split at sub-provision boundaries**: the lines that start with
   ``(7)``, ``(c)``, ``iv.`` and so on. Blocks are packed greedily up to
   ``MAX_WORDS``.
4. **Overlap**: each follow-on chunk repeats the previous chunk's last block,
   if that block is short (up to ``OVERLAP_MAX_WORDS``). A question about the
   boundary between two sub-provisions can then still match one chunk.
5. **Fallback for walls of text**: a single block over ``MAX_WORDS`` (common
   in the GAID's form-like schedules) is split into sentence groups, and a
   sentence that is itself too long is split by word count.
6. **Every chunk starts with a heading line** such as
   ``GAID Art. 10 — Filing of NDP Act Compliance Audit Returns with the Commission``,
   so it makes sense on its own to a reader, BM25 and an embedding model.
   The heading is not counted towards ``MAX_WORDS``.

Word counts stand in for tokens: they are deterministic and need no tokenizer.
350 words is roughly 450-500 tokens, which suits small BGE-class embedding
models (512-token limit) once the heading is added.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from oluso.core.models import Chunk, CorpusUnit

MAX_WORDS = 350
OVERLAP_MAX_WORDS = 80

_SENTENCE_END = re.compile(r"(?<=[.;:])\s+(?=[A-Z(])")


@dataclass(frozen=True)
class _Block:
    text: str
    page: int

    @property
    def words(self) -> int:
        return len(self.text.split())


def heading_for(unit: CorpusUnit) -> str:
    ref = f"{unit.instrument} {unit.section_or_article}"
    return f"{ref} — {unit.title}" if unit.title else ref


def chunk_unit(unit: CorpusUnit) -> list[Chunk]:
    """Split one unit into one or more chunks."""
    blocks = _blocks(unit)
    groups = _pack(blocks)
    heading = heading_for(unit)
    chunks = []
    for index, group in enumerate(groups, start=1):
        body = "\n".join(b.text for b in group)
        chunks.append(
            Chunk(
                chunk_id=f"{unit.unit_id}-{index:02d}",
                unit_id=unit.unit_id,
                instrument=unit.instrument,
                part=unit.part,
                section_or_article=unit.section_or_article,
                title=unit.title,
                page=group[0].page,
                page_end=max(b.page for b in group),
                text=f"{heading}\n{body}",
                corpus_version=unit.corpus_version,
            )
        )
    return chunks


def chunk_units(units: list[CorpusUnit]) -> list[Chunk]:
    return [chunk for unit in units for chunk in chunk_unit(unit)]


def body_word_count(chunk: Chunk) -> int:
    """Words in a chunk excluding its heading line (what MAX_WORDS limits)."""
    return len(chunk.text.split("\n", 1)[1].split()) if "\n" in chunk.text else 0


# --------------------------------------------------------------------------- #
# Internals
# --------------------------------------------------------------------------- #


def _blocks(unit: CorpusUnit) -> list[_Block]:
    """Sub-provision blocks, with any block over MAX_WORDS broken down further."""
    blocks: list[_Block] = []
    for text, page in zip(unit.text.split("\n"), unit.line_pages, strict=True):
        block = _Block(text, page)
        if block.words <= MAX_WORDS:
            blocks.append(block)
        else:
            blocks.extend(_split_long_block(block))
    return blocks


def _split_long_block(block: _Block) -> list[_Block]:
    """Group sentences up to MAX_WORDS; hard-split any sentence that is still too long."""
    pieces: list[str] = []
    for sentence in _SENTENCE_END.split(block.text):
        words = sentence.split()
        for start in range(0, len(words), MAX_WORDS):
            pieces.append(" ".join(words[start : start + MAX_WORDS]))

    out: list[_Block] = []
    current: list[str] = []
    for piece in pieces:
        if current and len(" ".join([*current, piece]).split()) > MAX_WORDS:
            out.append(_Block(" ".join(current), block.page))
            current = []
        current.append(piece)
    if current:
        out.append(_Block(" ".join(current), block.page))
    return out


def _pack(blocks: list[_Block]) -> list[list[_Block]]:
    """Greedily pack blocks into groups of at most MAX_WORDS, with one-block overlap."""
    groups: list[list[_Block]] = []
    current: list[_Block] = []
    current_words = 0
    for block in blocks:
        if current and current_words + block.words > MAX_WORDS:
            groups.append(current)
            last = current[-1]
            # Carry the last block over as overlap, unless that would overflow.
            if last.words <= OVERLAP_MAX_WORDS and last.words + block.words <= MAX_WORDS:
                current, current_words = [last], last.words
            else:
                current, current_words = [], 0
        current.append(block)
        current_words += block.words
    if current:
        groups.append(current)
    return groups

"""Split a chunk that is too long for the embedding model, for embedding only.

The model reads at most 512 tokens and silently ignores the rest, so a long
chunk's later paragraphs could never be found by meaning. The parts made here
exist only as extra rows in the embedding index: search results, citations and
``chunks.jsonl`` still use the whole chunk.
"""

from __future__ import annotations

import re
from collections.abc import Callable


def split_for_embedding(text: str, fits: Callable[[str], bool]) -> list[str]:
    """``text`` as parts that each satisfy ``fits``, in order; ``[text]`` if it already does.

    Breaks at line ends (paragraphs of the law) where possible, then at sentence
    ends, then between words. The chunk's first line, its heading, is repeated on
    every part so that each one still says which provision it comes from.
    """
    if fits(text):
        return [text]
    heading, _, body = text.partition("\n")

    def fitting(piece: str) -> bool:
        return fits(f"{heading}\n{piece}")

    parts: list[str] = []
    current = ""
    for separator, piece in _pieces(body, fitting):
        joined = f"{current}{separator}{piece}" if current else piece
        if current and not fitting(joined):
            parts.append(current)
            current = piece
        else:
            current = joined
    if current:
        parts.append(current)
    return [f"{heading}\n{part}" for part in parts]


def _pieces(body: str, fitting: Callable[[str], bool]) -> list[tuple[str, str]]:
    """(separator before the piece, piece): lines, or smaller pieces of lines that do not fit."""
    pieces: list[tuple[str, str]] = []
    for line in body.split("\n"):
        if fitting(line):
            pieces.append(("\n", line))
            continue
        before = "\n"
        for sentence in re.split(r"(?<=[.?!:]) ", line):
            for piece in [sentence] if fitting(sentence) else sentence.split(" "):
                if not fitting(piece):
                    raise ValueError(f"a single word is too long to embed: {piece[:40]!r}…")
                pieces.append((before, piece))
                before = " "
    return pieces

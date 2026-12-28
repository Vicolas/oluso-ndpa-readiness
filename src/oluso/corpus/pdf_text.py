"""Step 1 of the corpus pipeline: turn a PDF into clean, page-tagged lines of body text.

Why word positions matter (see docs/adr/0003-pdf-parser.md):

* The NDPA is a gazette print with **margin notes** (the section titles) beside
  the body text: on the right of odd pages and on the left of even pages. Plain
  text extraction interleaves them with the body ("... whether Application").
  We crop each page into a body column and drop the margin column. Section
  titles come from the Act's own "Arrangement of Sections" instead.
* Both documents carry running headers or page numbers that must not leak into
  the law text.

The thresholds below were measured on the official PDFs (corpus as at
2026-12-08). On NDPA odd pages no body word starts right of x=431 and margin
notes start at x>=440; on even pages margin notes end before x=155 and the body
starts at x=163. ``tests/test_corpus_rebuild.py`` re-runs the pipeline against
the PDFs, so a new PDF with a different layout fails loudly instead of quietly
producing bad text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber


@dataclass(frozen=True)
class Line:
    """One line of body text and where it was found."""

    page: int  # 1-based PDF page number
    text: str
    x0: float  # left edge, used to tell headings from wrapped text
    top: float


# --------------------------------------------------------------------------- #
# NDPA (gazette layout)
# --------------------------------------------------------------------------- #

NDPA_HEADER_BOTTOM = 140.0  # the running header "A 724 2023 No. 37 ..." sits at top=132
NDPA_ODD_MARGIN_X = 436.0  # odd pages: margin notes are right of this
NDPA_EVEN_MARGIN_X = 157.0  # even pages: margin notes are left of this
NDPA_LAST_PAGE = 42  # page 43 is a rotated bill certification page, not part of the Act


def _ndpa_body_box(page_number: int, width: float, height: float) -> tuple[float, ...]:
    """Return the (x0, top, x1, bottom) box holding the body text of an NDPA page."""
    if page_number % 2 == 1:
        return (0, NDPA_HEADER_BOTTOM, NDPA_ODD_MARGIN_X, height)
    return (NDPA_EVEN_MARGIN_X, NDPA_HEADER_BOTTOM, width, height)


def extract_ndpa_lines(pdf_path: Path) -> list[Line]:
    """Body lines of the NDPA, without margin notes, running headers or page 43."""
    lines: list[Line] = []
    with pdfplumber.open(pdf_path) as pdf:
        for number, page in enumerate(pdf.pages[:NDPA_LAST_PAGE], start=1):
            # within_bbox keeps only characters wholly inside the box; crop() would also
            # keep the running header, whose glyphs straddle the top edge.
            body = page.within_bbox(_ndpa_body_box(number, page.width, page.height))
            lines.extend(_lines_from(body, number))
    return lines


# --------------------------------------------------------------------------- #
# GAID (single-column Word export)
# --------------------------------------------------------------------------- #

GAID_FOOTER_TOP = 720.0  # page numbers sit at top=731
_PAGE_NUMBER = re.compile(r"^\d{1,3}$")


def extract_gaid_lines(pdf_path: Path) -> list[Line]:
    """Body lines of the GAID, without page-number footers."""
    lines: list[Line] = []
    with pdfplumber.open(pdf_path) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            for line in _lines_from(page, number):
                if line.top > GAID_FOOTER_TOP and _PAGE_NUMBER.match(line.text):
                    continue
                lines.append(line)
    return lines


# --------------------------------------------------------------------------- #
# Shared helpers
# --------------------------------------------------------------------------- #


def _lines_from(page: pdfplumber.page.Page, page_number: int) -> list[Line]:
    out = []
    for raw in page.extract_text_lines(layout=False, strip=True):
        text = normalise_whitespace(raw["text"])
        if text:
            out.append(Line(page=page_number, text=text, x0=raw["x0"], top=raw["top"]))
    return out


_SPACED_MARKER = re.compile(r"\(([a-z]) \)")  # gazette typesetting prints "(f )" for "(f)"

# Word's bullet lists use the Symbol font, whose bullet glyph is stored as the
# private-use code point U+F0B7. It prints as "•" (GAID Sch. 8), so store that.
_PRIVATE_USE = str.maketrans({"\uf0b7": "\u2022"})


def normalise_whitespace(text: str) -> str:
    """Collapse whitespace, repair the gazette's "(f )" spacing and map Symbol bullets."""
    text = re.sub(r"\s+", " ", text.translate(_PRIVATE_USE)).strip()
    return _SPACED_MARKER.sub(r"(\1)", text)

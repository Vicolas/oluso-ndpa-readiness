# ADR 0003 — PDF parser: pdfplumber

- **Status:** Accepted (M1)
- **Date:** 2026-12-09

## Context
The corpus is two official PDFs: the NDPA 2023 (a 43-page gazette print) and the GAID 2025
(117 pages exported from Word). Both have a real text layer, so no OCR is needed. The difficulty
is layout:

- The NDPA prints each section's title as a **margin note**, on the right of odd pages and the
  left of even pages. Plain text extraction mixes these notes into the body ("…whether
  Application"), and every page carries a gazette running header ("A 724 2023 No. 37 …").
- The GAID has page-number footers and some form-like schedules.

Separating margin notes from body text needs **word positions** (x-coordinates). Measured on the
official PDFs: on odd NDPA pages no body word starts right of x=431 while margin notes start at
x≥440; on even pages margin notes end before x=155 and the body starts at x=163. Cropping each
page at those gaps removes the notes cleanly.

The brief offered `pymupdf` or `pypdf` and asked for a justified choice.

## Decision
Use **pdfplumber** (MIT licence, built on pdfminer.six, also MIT). It gives per-character and
per-line positions, and `within_bbox()` keeps only characters wholly inside a region. It is
used only by the **offline** build (`make build-corpus`); the deployed app reads the committed
`corpus/processed/` files and does not install it (it is in `requirements-dev.txt` only).

## Alternatives considered
- **PyMuPDF (`pymupdf`).** Fast and excellent at layout. **Rejected on licence grounds.** It is
  licensed under the **GNU AGPL-3.0** (or a paid commercial licence from Artifex). This project
  is MIT-licensed, and the roadmap is a **commercial white-label product sold to DPCOs**
  (brief Sections 1.2 and 3.4). The AGPL's network clause (section 13) means that if a future
  hosted version ever parsed documents server-side (for example, client uploads) with a
  modified or linked PyMuPDF, the source code of the combined service would have to be offered
  to its users, or a commercial licence bought. Keeping the dependency tree permissive now
  avoids a licence review, or a rewrite, at the moment the product becomes commercial.
- **pypdf.** BSD licence, pure Python. Its text extraction does not reliably expose word
  positions, which the margin-note separation depends on. Rejected.
- **poppler `pdftotext`.** Used once during exploration because it was installed locally. It is a
  system binary (GPL), not a Python dependency, and is unavailable in CI. Rejected.

## Consequences
- Margin notes and running headers are removed by geometry, not by guessing at text patterns.
- pdfplumber is slower than PyMuPDF; it does not matter for about 160 pages built offline once.
- The x/y thresholds are specific to these PDFs. `tests/test_corpus_rebuild.py` rebuilds from
  the PDFs and requires byte-identical output, so a re-issued PDF with a different layout
  fails loudly rather than silently degrading the text.
- pdfplumber pulls in `pypdfium2` (Apache-2.0/BSD-3) and Pillow (HPND); both are permissive.

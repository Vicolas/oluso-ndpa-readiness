"""Rebuilding from the official PDFs reproduces the committed corpus byte for byte.

Needs the PDFs in corpus/raw/ (git-ignored), so it is skipped in CI and runs on
the developer's machine. It catches two things: an accidental parser change, and
a different PDF (for example a re-issued GAID) that silently changes the text.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from oluso.adapters.corpus_files import CHUNKS_FILE, MANIFEST_FILE, UNITS_FILE
from oluso.config import load_sources

SOURCES = load_sources()
PDFS_PRESENT = all(doc.local_path().exists() for doc in SOURCES.documents.values())


@pytest.mark.skipif(not PDFS_PRESENT, reason="official PDFs not in corpus/raw/ (git-ignored)")
def test_rebuild_matches_committed_output(tmp_path: Path) -> None:
    from oluso.corpus.build import build_corpus  # imports pdfplumber; only needed here

    build_corpus(SOURCES, tmp_path)
    committed = SOURCES.processed_path()
    for name in (UNITS_FILE, CHUNKS_FILE, MANIFEST_FILE):
        assert (tmp_path / name).read_bytes() == (committed / name).read_bytes(), (
            f"{name} differs: run `make build-corpus` and review the diff"
        )

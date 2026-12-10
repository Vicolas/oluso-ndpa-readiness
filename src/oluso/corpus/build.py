"""The corpus pipeline end to end: official PDFs -> units, chunks and a manifest.

Run with ``make build-corpus``. The outputs in ``corpus/processed/`` are
committed, so the app, the tests and CI never need the PDFs.

**Determinism.** The same PDFs must always produce byte-identical files: no
timestamps, sorted JSON keys, a fixed order of records. This turns "did my
parser change break anything?" into a plain ``git diff``, and lets
``tests/test_corpus_rebuild.py`` compare a fresh build with the committed one.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from oluso.adapters.corpus_files import CHUNKS_FILE, MANIFEST_FILE, UNITS_FILE
from oluso.config import SourcesConfig
from oluso.core.models import Chunk, CorpusUnit
from oluso.corpus.chunking import MAX_WORDS, OVERLAP_MAX_WORDS, chunk_units
from oluso.corpus.pdf_text import Line, extract_gaid_lines, extract_ndpa_lines
from oluso.corpus.structure import parse_gaid, parse_ndpa

# Bump when a parser or chunker change alters the output, so the manifest
# records which code produced the committed files.
PARSER_VERSION = "1.1.0"


ATTRIBUTION = (
    "Text extracted from official publications of the Federal Republic of Nigeria and the "
    "Nigeria Data Protection Commission (NDPC). The original PDFs are not redistributed; "
    "download them from the NDPC links in this manifest. Processed text may contain "
    "extraction errors: verify against the official documents on the NDPC website."
)

# Each instrument's extractor and parser, keyed by its id in config/sources.yaml.
_PIPELINES: dict[str, tuple[Callable[[Path], list[Line]], Callable[..., list[CorpusUnit]]]] = {
    "ndpa": (extract_ndpa_lines, parse_ndpa),
    "gaid": (extract_gaid_lines, parse_gaid),
}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def build_units(sources: SourcesConfig) -> list[CorpusUnit]:
    units: list[CorpusUnit] = []
    for key, (extract, parse) in _PIPELINES.items():
        document = sources.documents[key]
        pdf = document.local_path()
        if not pdf.exists():
            raise FileNotFoundError(
                f"{pdf} not found. Download it from {document.download_url} "
                "(see config/sources.yaml)."
            )
        units.extend(parse(extract(pdf), sources.corpus_version))
    return units


def build_manifest(sources: SourcesConfig, units: list[CorpusUnit], chunks: list[Chunk]) -> dict:
    documents = []
    for key in _PIPELINES:
        doc = sources.documents[key]
        documents.append(
            {
                "short_name": doc.short_name,
                "title": doc.title,
                "local_file": doc.local_file,
                "official_page_url": str(doc.official_page_url),
                "download_url": str(doc.download_url),
                "sha256": sha256_of(doc.local_path()),
                "units": sum(1 for u in units if u.instrument == doc.short_name),
                "chunks": sum(1 for c in chunks if c.instrument == doc.short_name),
            }
        )
    return {
        "corpus_version": sources.corpus_version,
        "corpus_as_at": sources.corpus_as_at.isoformat(),
        "parser_version": PARSER_VERSION,
        "chunking": {"max_words": MAX_WORDS, "overlap_max_words": OVERLAP_MAX_WORDS},
        "documents": documents,
        "attribution": ATTRIBUTION,
    }


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def write_outputs(
    out_dir: Path, units: list[CorpusUnit], chunks: list[Chunk], manifest: dict
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_jsonl(out_dir / UNITS_FILE, [u.model_dump(mode="json") for u in units])
    _write_jsonl(out_dir / CHUNKS_FILE, [c.model_dump(mode="json") for c in chunks])
    (out_dir / MANIFEST_FILE).write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def build_corpus(sources: SourcesConfig, out_dir: Path) -> dict:
    """Run the whole pipeline and write the outputs. Returns the manifest."""
    units = build_units(sources)
    chunks = chunk_units(units)
    manifest = build_manifest(sources, units, chunks)
    write_outputs(out_dir, units, chunks, manifest)
    return manifest

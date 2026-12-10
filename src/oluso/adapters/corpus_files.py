"""Load the processed corpus (``corpus/processed/*.jsonl``) into domain models.

This is an adapter because it reads files; core code receives the loaded
units and chunks and never touches the file system.
"""

from __future__ import annotations

import json
from pathlib import Path

from oluso.core.models import Chunk, CorpusUnit

UNITS_FILE = "units.jsonl"
CHUNKS_FILE = "chunks.jsonl"
MANIFEST_FILE = "manifest.json"


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_units(processed_dir: Path) -> list[CorpusUnit]:
    return [CorpusUnit.model_validate(r) for r in _read_jsonl(processed_dir / UNITS_FILE)]


def load_chunks(processed_dir: Path) -> list[Chunk]:
    return [Chunk.model_validate(r) for r in _read_jsonl(processed_dir / CHUNKS_FILE)]


def load_manifest(processed_dir: Path) -> dict:
    return json.loads((processed_dir / MANIFEST_FILE).read_text(encoding="utf-8"))

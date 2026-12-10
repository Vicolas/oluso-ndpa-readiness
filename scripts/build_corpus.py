"""Build corpus/processed/ from the official PDFs in corpus/raw/.

Usage: make build-corpus   (or: .venv/bin/python scripts/build_corpus.py)
"""

from __future__ import annotations

from oluso.config import load_sources
from oluso.corpus.build import build_corpus


def main() -> None:
    sources = load_sources()
    out_dir = sources.processed_path()
    manifest = build_corpus(sources, out_dir)
    for doc in manifest["documents"]:
        print(f"{doc['short_name']}: {doc['units']} units, {doc['chunks']} chunks")
    print(f"Wrote {out_dir}")


if __name__ == "__main__":
    main()

"""Retrieval domain logic: filters, rank fusion, tokenising, metrics, the golden set.

Pure Python. The search itself (BM25 and embeddings) lives in adapters, so this
package must not import numpy, fastembed or rank_bm25 (tests/test_import_boundaries.py).
"""

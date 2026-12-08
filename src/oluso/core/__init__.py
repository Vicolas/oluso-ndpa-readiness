"""The domain layer.

Everything here must be testable without a network, a UI or an API key.
tests/test_import_boundaries.py enforces that core/ never imports Streamlit,
an LLM SDK, a storage library, or the outer layers (adapters, services).
"""

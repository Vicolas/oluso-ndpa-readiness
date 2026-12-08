"""Olùṣọ́ (oluso): NDPA/GAID readiness agent.

Layout follows ports and adapters (see docs/adr/0001-ports-and-adapters.md):
- core/      the domain. Pure Python; never imports UI, LLM SDK or storage libraries.
- adapters/  concrete implementations of the interfaces declared in core/interfaces.py.
- services/  use cases. The only layer the UI (app/) and the API (api/) may call.
"""

__version__ = "0.0.1"

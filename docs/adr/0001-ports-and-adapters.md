# ADR 0001 — Ports and adapters (hexagonal) structure

- **Status:** Accepted (M0)
- **Date:** 2026-12-08

## Context
Olùṣọ́ starts as a portfolio app on free tiers (Streamlit, Gemini, Groq, files on disk). The
intended commercial version is a multi-tenant, white-label product for DPCOs with a different
front end, enterprise LLMs and a real database (brief Section 3.4). If the regulatory logic is
tangled with Streamlit calls and SDK clients, moving to production means a rewrite. Tests would
also need network access and API keys.

## Decision
Split the code into three layers inside `src/oluso/`:

| Layer | Holds | May import |
|---|---|---|
| `core/` | models, knowledge, rule engines, agent graph, documents, citations, privacy, prompts | stdlib, Pydantic, YAML, Jinja2, LangGraph, other `core` modules |
| `adapters/` | Gemini/Groq/Ollama/Fake providers, retriever, in-memory stores, clocks | `core`, vendor SDKs |
| `services/` | use cases (`run_assessment`, `ask_the_law`, …) | `core`, `adapters`, `config` |

Core declares the ports it needs as `typing.Protocol` classes in `core/interfaces.py`:
`LLMProvider`, `Retriever`, `DocumentStore`, `SessionStore`, `Clock`. The UI (`app/`) and the
local FastAPI proof (`api/`, M10) call services only.

The rule is enforced by `tests/test_import_boundaries.py`, which parses every file in `core/`
with `ast` and fails on a forbidden import, including ones inside functions.

`Protocol` (structural typing) was chosen over abstract base classes so adapters and test fakes
satisfy a port just by having the right methods, without inheriting from core.

## Alternatives considered
- **Single flat package.** Fastest to start; makes the white-label move a rewrite. Rejected.
- **`import-linter` contracts** instead of a custom test. Declarative and powerful, but adds a
  tool and config syntax to learn; the custom test is ~40 readable lines. Could be adopted later.
- **Abstract base classes** for ports. Explicit, but couples adapters to core by inheritance.

## Consequences
- Core logic is testable offline with fakes (e.g. `FixedClock`, `FakeProvider` in M3).
- Swapping Streamlit, an LLM vendor or a store is an adapter change plus wiring in services.
- Slightly more files and indirection than a script-style app; services must stay thin.
- `oluso.config` reads files and environment, so core does not import it; services pass
  loaded values into core.

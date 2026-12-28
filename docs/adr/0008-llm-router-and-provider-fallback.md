# ADR 0008 — LLM router with mode-aware provider fallback

- **Status:** Accepted (M3)
- **Date:** 2026-12-28

## Context
The public demo runs on free tiers whose rate limits change without notice, so any single
provider will sometimes refuse. The app must never crash on that (brief Section 3.2). Private
Pilot Mode has the opposite constraint: a real organisation's answers must stay on its own
machine unless the operator deliberately allows otherwise (Section 4.5). Tests and CI need no
keys and no network.

## Decision
- **One port, four adapters.** Core code sees only `LLMProvider` (`core/interfaces.py`).
  Adapters: `GeminiProvider` (`google-genai` 3.12.0), `GroqProvider` (`groq` 1.7.0, its own
  retries switched off), `OllamaProvider` (Ollama's HTTP API through `httpx`, so no third SDK)
  and `FakeProvider` (scripted replies, for tests). Each adapter translates its vendor's
  exceptions into three core errors: *rate limited* (wait and retry), *unavailable* (move on)
  and, from the router, *all providers failed*. Error messages never contain prompts or keys.
- **The router lives in the core** (`core/llm/router.py`) and knows nothing about vendors or
  modes. For each provider in order: use a cached reply if a cache is configured; otherwise
  call it, retrying a rate-limited call up to twice with waits of 2 s then 4 s (capped at
  10 s, and honouring a provider's own retry-after); on any other failure, including an
  adapter bug, move to the next. If all fail, raise `AllProvidersFailedError`, which the page
  shows as a friendly message.
- **The service layer chooses the chain** (`services/llm.py`): demo = Gemini, then Groq; a
  visitor's own key replaces that chain with the one provider it belongs to; Pilot Mode =
  local Ollama, plus at most one hosted provider named in `OLUSO_PILOT_HOSTED_PROVIDER`.
  Visitors' own keys are not offered in Pilot Mode.
- **Structured outputs.** `generate_structured` adds the JSON Schema to the system message,
  parses the reply (tolerating code fences), and on failure makes one repair call that shows
  the model its reply and the reason. A second failure raises `InvalidStructuredOutputError`.
- **Cache for development only.** A disk cache keyed by a SHA-256 of provider, model, messages
  and schema spares quota during evaluation runs. It is on only when `OLUSO_LLM_CACHE=true`
  and never in Pilot Mode, because a cached prompt can hold what a visitor typed. Only replies
  that parse are cached.
- **Budgets in the service, not the router.** The demo's 15 questions per session are counted
  in session memory by `services/ask.py`, only when a model was actually called. Failed calls,
  a visitor's own key and Pilot Mode cost nothing.
- **Model IDs come from environment variables** (`GEMINI_MODEL`, `GROQ_MODEL`,
  `OLLAMA_MODEL`). A provider whose key or model is missing is simply left out of the chain.

## Consequences
- Adding a provider is one adapter and one line in the chain builder; the fallback logic and
  its tests do not change.
- `OllamaProvider` reports `data_leaves_machine = true` if `OLLAMA_HOST` points at another
  computer, so the UI never calls a remote model local.
- The router is synchronous. Streaming answers token by token would need an async variant;
  the demo's answers are short enough that this is not worth it yet.
- In production (see `docs/scaling-and-white-label.md`, M10), the free-tier adapters would be
  replaced by an enterprise provider with no-training terms behind the same port.

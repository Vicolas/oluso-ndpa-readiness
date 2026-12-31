"""The provider router: one call, a chain of providers, never a crash.

The chain is chosen by the service layer from the mode (brief Section 6.2):
the public demo tries Gemini, then Groq; Pilot Mode tries the local Ollama
model and a hosted provider only if the operator has enabled one. The router
itself knows nothing about modes or vendors. For each provider in order it:

1. returns a cached reply if a cache is configured and holds one;
2. calls the provider, retrying a rate-limited call with growing waits;
3. moves to the next provider on any other failure.

If every provider fails it raises ``AllProvidersFailedError``, which the UI turns
into a friendly "demo limit reached" message. ``generate_structured`` adds
JSON parsing with one repair attempt (brief Section 6.2).
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable, Sequence

from pydantic import BaseModel

from oluso.core.interfaces import LLMProvider, ResponseCache
from oluso.core.llm.errors import (
    AllProvidersFailedError,
    InvalidStructuredOutputError,
    ProviderError,
    RateLimitedError,
)
from oluso.core.llm.structured import ParseFailureError, parse_json, schema_instruction
from oluso.core.models import LLMResult, Message


def cache_key(
    provider: LLMProvider, messages: Sequence[Message], schema: type[BaseModel] | None
) -> str:
    payload = {
        "provider": provider.name,
        "model": provider.model,
        "messages": [m.model_dump() for m in messages],
        "schema": schema.model_json_schema() if schema else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class ProviderRouter:
    def __init__(
        self,
        providers: Sequence[LLMProvider],
        *,
        cache: ResponseCache | None = None,
        max_retries: int = 2,
        backoff_seconds: float = 2.0,
        max_wait_seconds: float = 10.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.providers = list(providers)
        self.cache = cache
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.max_wait_seconds = max_wait_seconds
        self._sleep = sleep

    @property
    def data_may_leave_machine(self) -> bool:
        """True if any provider in the chain is hosted. Pilot Mode shows this on every screen."""
        return any(p.data_leaves_machine for p in self.providers)

    def generate(
        self, messages: Sequence[Message], schema: type[BaseModel] | None = None
    ) -> LLMResult:
        result, key = self._first_answer(messages, schema)
        if key is not None and self.cache is not None:
            self.cache.put(key, result)
        return result

    def generate_structured[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> tuple[T, LLMResult]:
        """Return the parsed reply and the result it came from.

        A reply that does not parse gets one repair attempt, which shows the model
        its own reply and the reason it failed. Only replies that parse are cached.
        """
        asking = _with_instruction(messages, schema_instruction(schema))
        result, key = self._first_answer(asking, schema)
        try:
            parsed = parse_json(result.text, schema)
        except ParseFailureError as failure:
            repair = [
                *asking,
                Message(role="assistant", content=result.text),
                Message(
                    role="user",
                    content=f"That reply could not be used ({failure.reason}). "
                    "Reply again with the JSON object only.",
                ),
            ]
            result, key = self._first_answer(repair, schema)
            try:
                parsed = parse_json(result.text, schema)
            except ParseFailureError as again:
                raise InvalidStructuredOutputError(again.reason) from None
        if key is not None and self.cache is not None:
            self.cache.put(key, result)
        return parsed, result

    def _first_answer(
        self, messages: Sequence[Message], schema: type[BaseModel] | None
    ) -> tuple[LLMResult, str | None]:
        """The first provider's reply, and its cache key if it was not already cached."""
        failures: list[tuple[str, str]] = []
        for provider in self.providers:
            key = cache_key(provider, messages, schema) if self.cache is not None else None
            if key is not None and (cached := self.cache.get(key)) is not None:
                return cached, None
            for attempt in range(self.max_retries + 1):
                try:
                    return provider.generate(list(messages), schema), key
                except RateLimitedError as exc:
                    if attempt == self.max_retries:
                        failures.append((provider.name, type(exc).__name__))
                        break
                    wait = exc.retry_after or self.backoff_seconds * 2**attempt
                    self._sleep(min(wait, self.max_wait_seconds))
                except ProviderError as exc:
                    failures.append((provider.name, type(exc).__name__))
                    break
                except Exception as exc:  # noqa: BLE001 - an adapter bug must not crash the page
                    failures.append((provider.name, type(exc).__name__))
                    break
        raise AllProvidersFailedError(failures)


def _with_instruction(messages: Sequence[Message], instruction: str) -> list[Message]:
    """Append ``instruction`` to the system message, adding one if there is none."""
    out = list(messages)
    for i, message in enumerate(out):
        if message.role == "system":
            out[i] = Message(role="system", content=f"{message.content}\n\n{instruction}")
            return out
    return [Message(role="system", content=instruction), *out]

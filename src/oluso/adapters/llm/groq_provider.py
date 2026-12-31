"""Groq through the ``groq`` SDK: the public demo's fallback when Gemini is unavailable.

The SDK's own retries are switched off (``max_retries=0``): the router owns
retries and fallback, so waits are counted once. The model ID comes from
``GROQ_MODEL``.
"""

from __future__ import annotations

import time

import groq
from pydantic import BaseModel

from oluso.core.llm.errors import ProviderUnavailableError, RateLimitedError
from oluso.core.models import LLMResult, Message


def _retry_after(exc: groq.RateLimitError) -> float | None:
    value = exc.response.headers.get("retry-after") if exc.response is not None else None
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


class GroqProvider:
    name = "Groq"
    data_leaves_machine = True

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        timeout_seconds: float = 30.0,
        client: object | None = None,
    ) -> None:
        self.model = model
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self._client = client or groq.Groq(api_key=api_key, timeout=timeout_seconds, max_retries=0)

    def generate(self, messages: list[Message], schema: type[BaseModel] | None = None) -> LLMResult:
        kwargs: dict = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": self.temperature,
            "max_completion_tokens": self.max_output_tokens,
        }
        if schema is not None:
            kwargs["response_format"] = {"type": "json_object"}
        started = time.perf_counter()
        try:
            response = self._client.chat.completions.create(**kwargs)
        except groq.RateLimitError as exc:
            raise RateLimitedError("Groq rate limit", _retry_after(exc)) from None
        except groq.APIStatusError as exc:
            raise ProviderUnavailableError(f"Groq error {exc.status_code}") from None
        except Exception as exc:  # noqa: BLE001 - timeouts and connection errors
            raise ProviderUnavailableError(f"Groq request failed ({type(exc).__name__})") from None
        text = response.choices[0].message.content if response.choices else None
        if not text:
            raise ProviderUnavailableError("Groq returned an empty reply")
        usage = getattr(response, "usage", None)
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=(time.perf_counter() - started) * 1000,
            data_leaves_machine=self.data_leaves_machine,
            input_tokens=getattr(usage, "prompt_tokens", None),
            output_tokens=getattr(usage, "completion_tokens", None),
        )

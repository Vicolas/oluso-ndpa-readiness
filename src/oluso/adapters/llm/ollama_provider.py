"""Ollama, a local open-weights model: Pilot Mode's default provider (brief Section 4.5).

Talks to Ollama's HTTP API with ``httpx`` instead of a further SDK. With the
default host (this machine) nothing leaves the computer, and the adapter says
so through ``data_leaves_machine``. Pointing ``OLLAMA_HOST`` at another machine
flips that flag, so the UI never claims a remote model is local.
"""

from __future__ import annotations

import time
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel

from oluso.core.llm.errors import ProviderUnavailableError
from oluso.core.models import LLMResult, Message

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class OllamaProvider:
    name = "Ollama"

    def __init__(
        self,
        host: str,
        model: str,
        *,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        timeout_seconds: float = 120.0,
        context_tokens: int = 8192,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        # Set explicitly: Ollama's default window can drop the start of a long prompt
        # without any error.
        self.context_tokens = context_tokens
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.data_leaves_machine = urlparse(host).hostname not in _LOCAL_HOSTS
        self._client = client or httpx.Client(base_url=host, timeout=timeout_seconds)

    def generate(self, messages: list[Message], schema: type[BaseModel] | None = None) -> LLMResult:
        body: dict = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_output_tokens,
                "num_ctx": self.context_tokens,
            },
        }
        if schema is not None:
            body["format"] = "json"
        started = time.perf_counter()
        try:
            response = self._client.post("/api/chat", json=body)
        except httpx.ConnectError:
            raise ProviderUnavailableError("Ollama is not running on this machine") from None
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                f"Ollama request failed ({type(exc).__name__})"
            ) from None
        if response.status_code == 404:
            raise ProviderUnavailableError("Ollama does not have this model: run `ollama pull`")
        if response.status_code != 200:
            raise ProviderUnavailableError(f"Ollama error {response.status_code}")
        data = response.json()
        text = (data.get("message") or {}).get("content")
        if not text:
            raise ProviderUnavailableError("Ollama returned an empty reply")
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=(time.perf_counter() - started) * 1000,
            data_leaves_machine=self.data_leaves_machine,
            input_tokens=data.get("prompt_eval_count"),
            output_tokens=data.get("eval_count"),
        )

"""Gemini (Google) through the ``google-genai`` SDK: the public demo's first provider.

The free tier may use submitted content to improve Google's products (brief
Section 3.2), so this adapter is never in the Pilot Mode chain unless the
operator enables it. The model ID comes from ``GEMINI_MODEL``, never from code.
"""

from __future__ import annotations

import re
import time

from google import genai
from google.genai import errors as genai_errors
from pydantic import BaseModel

from oluso.core.llm.errors import ProviderUnavailableError, RateLimitedError
from oluso.core.models import LLMResult, Message

_RETRY_DELAY = re.compile(r"retryDelay\W+(\d+(?:\.\d+)?)s")


class GeminiProvider:
    name = "Gemini"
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
        self._client = client or genai.Client(
            api_key=api_key, http_options={"timeout": int(timeout_seconds * 1000)}
        )

    def generate(self, messages: list[Message], schema: type[BaseModel] | None = None) -> LLMResult:
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        contents = [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in messages
            if m.role != "system"
        ]
        config: dict = {
            "temperature": self.temperature,
            "max_output_tokens": self.max_output_tokens,
        }
        if system:
            config["system_instruction"] = system
        if schema is not None:
            config["response_mime_type"] = "application/json"
        started = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self.model, contents=contents, config=config
            )
        except genai_errors.APIError as exc:
            if exc.code == 429:
                found = _RETRY_DELAY.search(str(exc))
                raise RateLimitedError(
                    "Gemini rate limit", float(found.group(1)) if found else None
                ) from None
            raise ProviderUnavailableError(f"Gemini error {exc.code}") from None
        except Exception as exc:  # noqa: BLE001 - timeouts and network errors from the SDK
            raise ProviderUnavailableError(
                f"Gemini request failed ({type(exc).__name__})"
            ) from None
        text = getattr(response, "text", None)
        if not text:
            raise ProviderUnavailableError("Gemini returned an empty reply")
        usage = getattr(response, "usage_metadata", None)
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=(time.perf_counter() - started) * 1000,
            data_leaves_machine=self.data_leaves_machine,
            input_tokens=getattr(usage, "prompt_token_count", None),
            output_tokens=getattr(usage, "candidates_token_count", None),
        )

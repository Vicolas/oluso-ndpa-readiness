"""Build the provider chain for the current mode (brief Sections 3.2, 4.5 and 6.2).

=========  ===================================================================
Mode       Chain
=========  ===================================================================
demo       Gemini, then Groq (each only if its key and model are set). A
           visitor's own key replaces the chain with that one provider.
pilot      Local Ollama, then at most one hosted provider the operator named in
           ``OLUSO_PILOT_HOSTED_PROVIDER``. Visitors' own keys are not offered.
=========  ===================================================================

An empty chain is allowed: the router then raises ``AllProvidersFailedError`` and the
page shows a friendly message instead of crashing.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, SecretStr

from oluso.adapters.llm.gemini_provider import GeminiProvider
from oluso.adapters.llm.groq_provider import GroqProvider
from oluso.adapters.llm.ollama_provider import OllamaProvider
from oluso.adapters.llm_cache import DiskResponseCache
from oluso.config import LLMConfig, Mode, Settings, get_settings, load_llm
from oluso.core.interfaces import LLMProvider
from oluso.core.llm.router import ProviderRouter

HostedName = Literal["gemini", "groq"]


class OwnKey(BaseModel):
    """A visitor's own API key. Held in session memory only; never logged or stored."""

    model_config = ConfigDict(frozen=True)

    provider: HostedName
    api_key: SecretStr


def _hosted(name: HostedName, key: str | None, settings: Settings, config: LLMConfig):
    gen = config.generation
    common = {
        "temperature": gen.temperature,
        "max_output_tokens": gen.max_output_tokens,
        "timeout_seconds": gen.timeout_seconds,
    }
    if name == "gemini" and key and settings.gemini_model:
        return GeminiProvider(key, settings.gemini_model, **common)
    if name == "groq" and key and settings.groq_model:
        return GroqProvider(key, settings.groq_model, **common)
    return None


def _env_key(name: HostedName, settings: Settings) -> str | None:
    secret = settings.gemini_api_key if name == "gemini" else settings.groq_api_key
    return secret.get_secret_value() if secret else None


def build_providers(
    settings: Settings, config: LLMConfig, own_key: OwnKey | None = None
) -> list[LLMProvider]:
    if settings.oluso_mode is Mode.PILOT:
        chain: list[LLMProvider] = []
        if settings.ollama_model:
            chain.append(
                OllamaProvider(
                    settings.ollama_host,
                    settings.ollama_model,
                    temperature=config.generation.temperature,
                    max_output_tokens=config.generation.max_output_tokens,
                    timeout_seconds=config.generation.ollama_timeout_seconds,
                    context_tokens=config.generation.ollama_context_tokens,
                )
            )
        name = settings.oluso_pilot_hosted_provider
        hosted = _hosted(name, _env_key(name, settings), settings, config) if name else None
        if hosted is not None:
            chain.append(hosted)
        return chain
    if own_key is not None:
        hosted = _hosted(own_key.provider, own_key.api_key.get_secret_value(), settings, config)
        return [hosted] if hosted is not None else []
    names: tuple[HostedName, ...] = ("gemini", "groq")
    return [
        p for n in names if (p := _hosted(n, _env_key(n, settings), settings, config)) is not None
    ]


def build_router(own_key: OwnKey | None = None, settings: Settings | None = None) -> ProviderRouter:
    settings = settings or get_settings()
    config = load_llm()
    # The disk cache can hold what a visitor typed, so it never runs in Pilot Mode
    # and only runs in the demo when a developer has switched it on.
    use_cache = settings.oluso_llm_cache and settings.oluso_mode is not Mode.PILOT
    return ProviderRouter(
        build_providers(settings, config, own_key),
        cache=DiskResponseCache(config.cache_path()) if use_cache else None,
        max_retries=config.retries.max_retries,
        backoff_seconds=config.retries.backoff_seconds,
        max_wait_seconds=config.retries.max_wait_seconds,
    )

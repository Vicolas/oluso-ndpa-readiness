"""Provider adapters and the mode-aware chain (brief Sections 4.5 and 6.2). No network."""

from __future__ import annotations

import groq
import httpx
import pytest
from google.genai import errors as genai_errors
from pydantic import SecretStr

from oluso.adapters.llm.gemini_provider import GeminiProvider
from oluso.adapters.llm.groq_provider import GroqProvider
from oluso.adapters.llm.ollama_provider import OllamaProvider
from oluso.config import Mode, Settings, load_llm
from oluso.core.llm.errors import ProviderUnavailableError, RateLimitedError
from oluso.core.models import Message
from oluso.services.llm import OwnKey, build_providers, build_router

ASK = [Message(role="system", content="S"), Message(role="user", content="Q")]


def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


FULL = {
    "gemini_api_key": SecretStr("g-key"),
    "gemini_model": "gemini-test",
    "groq_api_key": SecretStr("q-key"),
    "groq_model": "groq-test",
    "ollama_model": "local-test",
}


def names(chain) -> list[str]:
    return [p.name for p in chain]


# --------------------------------------------------------------------------- #
# Chains
# --------------------------------------------------------------------------- #


def test_demo_chain_is_gemini_then_groq() -> None:
    assert names(build_providers(settings(**FULL), load_llm())) == ["Gemini", "Groq"]


def test_provider_without_model_or_key_is_left_out() -> None:
    chain = build_providers(settings(groq_api_key=SecretStr("k"), groq_model="m"), load_llm())
    assert names(chain) == ["Groq"]
    assert build_providers(settings(), load_llm()) == []


def test_own_key_replaces_the_demo_chain() -> None:
    key = OwnKey(provider="groq", api_key=SecretStr("visitor-key"))
    assert names(build_providers(settings(**FULL), load_llm(), key)) == ["Groq"]


def test_pilot_uses_only_the_local_model_by_default() -> None:
    chain = build_providers(settings(**FULL, oluso_mode=Mode.PILOT), load_llm())
    assert names(chain) == ["Ollama"]
    assert not chain[0].data_leaves_machine


def test_pilot_ignores_visitor_keys_and_adds_only_the_named_hosted_provider() -> None:
    key = OwnKey(provider="gemini", api_key=SecretStr("visitor-key"))
    s = settings(**FULL, oluso_mode=Mode.PILOT, oluso_pilot_hosted_provider="groq")
    assert names(build_providers(s, load_llm(), key)) == ["Ollama", "Groq"]


def test_disk_cache_only_when_switched_on_and_never_in_pilot() -> None:
    assert build_router(settings=settings(**FULL)).cache is None
    assert build_router(settings=settings(**FULL, oluso_llm_cache=True)).cache is not None
    pilot = settings(**FULL, oluso_llm_cache=True, oluso_mode=Mode.PILOT)
    assert build_router(settings=pilot).cache is None


# --------------------------------------------------------------------------- #
# Ollama
# --------------------------------------------------------------------------- #


def ollama(handler, host="http://localhost:11434") -> OllamaProvider:
    client = httpx.Client(base_url=host, transport=httpx.MockTransport(handler))
    return OllamaProvider(host, "local-test", client=client)


def test_ollama_reply_and_metadata() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode().replace(" ", "")
        assert '"format":"json"' in body
        assert '"num_ctx":8192' in body
        return httpx.Response(
            200, json={"message": {"content": "{}"}, "prompt_eval_count": 7, "eval_count": 3}
        )

    result = ollama(handler).generate(ASK, schema=Settings)
    assert (result.text, result.input_tokens, result.output_tokens) == ("{}", 7, 3)
    assert result.data_leaves_machine is False


def test_ollama_not_running_or_model_missing() -> None:
    def refused(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(ProviderUnavailableError, match="not running"):
        ollama(refused).generate(ASK)
    with pytest.raises(ProviderUnavailableError, match="ollama pull"):
        ollama(lambda r: httpx.Response(404)).generate(ASK)


def test_remote_ollama_is_not_called_local() -> None:
    remote = ollama(lambda r: httpx.Response(200), host="http://gpu-box.example:11434")
    assert remote.data_leaves_machine is True


# --------------------------------------------------------------------------- #
# Gemini and Groq, with stand-in clients
# --------------------------------------------------------------------------- #


class Raising:
    """A stand-in SDK client whose call raises ``error``; attributes chain to itself."""

    def __init__(self, error: Exception) -> None:
        self.error = error

    def __getattr__(self, name):
        return self

    def __call__(self, **kwargs):
        raise self.error


def test_gemini_429_becomes_rate_limited_with_retry_delay() -> None:
    error = genai_errors.ClientError(
        429, {"error": {"code": 429, "message": "Quota", "details": [{"retryDelay": "17s"}]}}
    )
    provider = GeminiProvider("k", "m", client=Raising(error))
    with pytest.raises(RateLimitedError) as caught:
        provider.generate(ASK)
    assert caught.value.retry_after == 17.0


def test_gemini_other_errors_are_unavailable_and_hide_details() -> None:
    error = genai_errors.ClientError(403, {"error": {"code": 403, "message": "bad key k"}})
    with pytest.raises(ProviderUnavailableError) as caught:
        GeminiProvider("k", "m", client=Raising(error)).generate(ASK)
    assert str(caught.value) == "Gemini error 403"


def test_groq_rate_limit_reads_retry_after() -> None:
    response = httpx.Response(
        429, headers={"retry-after": "3"}, request=httpx.Request("POST", "https://x")
    )
    error = groq.RateLimitError("slow down", response=response, body=None)
    with pytest.raises(RateLimitedError) as caught:
        GroqProvider("k", "m", client=Raising(error)).generate(ASK)
    assert caught.value.retry_after == 3.0


def test_groq_timeout_is_unavailable() -> None:
    error = groq.APITimeoutError(request=httpx.Request("POST", "https://x"))
    with pytest.raises(ProviderUnavailableError, match="APITimeoutError"):
        GroqProvider("k", "m", client=Raising(error)).generate(ASK)

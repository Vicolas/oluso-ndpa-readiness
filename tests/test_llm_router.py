"""The provider router: fallback order, retries, cache and structured outputs (brief Section 6.2).

Every test uses FakeProvider, so no network and no keys are needed.
"""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from oluso.adapters.llm.fake import FakeProvider
from oluso.core.llm.errors import (
    AllProvidersFailedError,
    InvalidStructuredOutputError,
    ProviderUnavailableError,
    RateLimitedError,
)
from oluso.core.llm.router import ProviderRouter, cache_key
from oluso.core.llm.structured import ParseFailureError, parse_json
from oluso.core.models import LLMResult, Message

ASK = [Message(role="system", content="Be brief."), Message(role="user", content="Hello")]


class Answer(BaseModel):
    answerable: bool
    answer: str


class MemoryCache:
    def __init__(self) -> None:
        self.data: dict[str, LLMResult] = {}

    def get(self, key: str) -> LLMResult | None:
        return self.data.get(key)

    def put(self, key: str, result: LLMResult) -> None:
        self.data[key] = result


def router(*providers, **kwargs) -> tuple[ProviderRouter, list[float]]:
    waits: list[float] = []
    return ProviderRouter(providers, sleep=waits.append, **kwargs), waits


def test_first_provider_answers() -> None:
    first, second = FakeProvider(["one"], name="first"), FakeProvider(["two"], name="second")
    r, _ = router(first, second)
    assert r.generate(ASK).text == "one"
    assert second.calls == []


def test_unavailable_provider_falls_through_without_waiting() -> None:
    down = FakeProvider([ProviderUnavailableError("down")], name="down")
    up = FakeProvider(["ok"], name="up")
    r, waits = router(down, up)
    assert r.generate(ASK).provider == "up"
    assert len(down.calls) == 1
    assert waits == []


def test_rate_limit_is_retried_with_growing_waits_then_falls_through() -> None:
    limited = FakeProvider([RateLimitedError("busy")], name="limited")
    backup = FakeProvider(["ok"], name="backup")
    r, waits = router(limited, backup, max_retries=2, backoff_seconds=2, max_wait_seconds=10)
    assert r.generate(ASK).provider == "backup"
    assert len(limited.calls) == 3
    assert waits == [2, 4]


def test_rate_limit_recovers_on_retry_and_respects_retry_after_cap() -> None:
    flaky = FakeProvider([RateLimitedError("busy", retry_after=60), "ok"], name="flaky")
    r, waits = router(flaky, max_wait_seconds=10)
    assert r.generate(ASK).text == "ok"
    assert waits == [10]


def test_every_failure_raises_a_safe_summary() -> None:
    def broken(_messages):
        raise KeyError("adapter bug")

    r, _ = router(
        FakeProvider([ProviderUnavailableError("x")], name="a"),
        FakeProvider(broken, name="b"),
        max_retries=0,
    )
    with pytest.raises(AllProvidersFailedError) as caught:
        r.generate(ASK)
    assert caught.value.failures == [("a", "ProviderUnavailableError"), ("b", "KeyError")]


def test_empty_chain_fails_gracefully() -> None:
    with pytest.raises(AllProvidersFailedError, match="no provider configured"):
        ProviderRouter([]).generate(ASK)


def test_cache_serves_repeat_calls_and_stores_new_ones() -> None:
    cache = MemoryCache()
    fake = FakeProvider(["first", "second"])
    r, _ = router(fake, cache=cache)
    assert r.generate(ASK).text == "first"
    assert r.generate(ASK).text == "first"
    assert len(fake.calls) == 1
    assert cache_key(fake, ASK, None) in cache.data


def test_structured_output_parses_json_in_a_code_fence() -> None:
    reply = 'Sure:\n```json\n{"answerable": true, "answer": "Yes [GAID Art. 10]"}\n```'
    r, _ = router(FakeProvider([reply]))
    parsed, result = r.generate_structured(ASK, Answer)
    assert parsed == Answer(answerable=True, answer="Yes [GAID Art. 10]")
    assert result.text == reply


def test_structured_output_asks_for_the_schema_in_the_system_message() -> None:
    fake = FakeProvider(['{"answerable": false, "answer": ""}'])
    router(fake)[0].generate_structured(ASK, Answer)
    system = fake.calls[0][0]
    assert system.role == "system"
    assert system.content.startswith("Be brief.")
    assert '"answerable"' in system.content


def test_one_repair_attempt_shows_the_model_its_reply_and_the_reason() -> None:
    fake = FakeProvider(["not json", '{"answerable": true, "answer": "Fixed"}'])
    cache = MemoryCache()
    parsed, _ = router(fake, cache=cache)[0].generate_structured(ASK, Answer)
    assert parsed.answer == "Fixed"
    repair = fake.calls[1]
    assert repair[-2] == Message(role="assistant", content="not json")
    assert "no JSON object found" in repair[-1].content
    # Only the reply that parsed is cached; the bad one is not.
    assert [r.text for r in cache.data.values()] == ['{"answerable": true, "answer": "Fixed"}']


def test_unreadable_after_repair_raises() -> None:
    r, _ = router(FakeProvider(['{"answerable": "maybe"}']))
    with pytest.raises(InvalidStructuredOutputError, match="answer"):
        r.generate_structured(ASK, Answer)


def test_parse_json_reasons_are_short_and_name_fields() -> None:
    with pytest.raises(ParseFailureError, match="invalid JSON"):
        parse_json("{oops}", Answer)
    with pytest.raises(ParseFailureError, match="fields: answer"):
        parse_json('{"answerable": true}', Answer)


def test_router_reports_whether_data_may_leave_the_machine() -> None:
    local = FakeProvider(name="local")
    hosted = FakeProvider(name="hosted", data_leaves_machine=True)
    assert not ProviderRouter([local]).data_may_leave_machine
    assert ProviderRouter([local, hosted]).data_may_leave_machine

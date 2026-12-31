"""The Ask the Law service: session limits, memory and friendly failures."""

from __future__ import annotations

import json
from functools import lru_cache

from pydantic import SecretStr

from oluso.adapters.corpus_files import load_chunks
from oluso.adapters.llm.fake import FakeProvider
from oluso.adapters.session_store import InMemorySessionStore
from oluso.config import Mode, Settings, load_sources
from oluso.core.llm.errors import ProviderUnavailableError
from oluso.core.llm.router import ProviderRouter
from oluso.core.qa.ask import AskStatus
from oluso.services.ask import AskService
from oluso.services.llm import OwnKey

GOOD = json.dumps({"answerable": True, "answer": "Fair processing [NDPA s.24]."})
NO = json.dumps({"answerable": False, "answer": ""})
SID = "s1"


@lru_cache
def s24():
    return next(
        c for c in load_chunks(load_sources().processed_path()) if c.chunk_id == "ndpa-s-24-01"
    )


class OneChunk:
    def retrieve(self, query, k=5, filters=None):
        return [s24()]


def service(replies=(GOOD,), mode=Mode.DEMO, seen_keys=None) -> AskService:
    def router(own_key):
        if seen_keys is not None:
            seen_keys.append(own_key)
        return ProviderRouter([FakeProvider(list(replies))], sleep=lambda _: None)

    return AskService(
        InMemorySessionStore(),
        settings=Settings(_env_file=None, oluso_mode=mode),
        retriever=OneChunk,
        router=router,
    )


def test_answer_counts_one_question_and_is_remembered() -> None:
    svc = service()
    outcome = svc.ask(SID, "What is fair processing?")
    assert outcome.answer.status is AskStatus.ANSWERED
    assert outcome.questions_left == svc.limit - 1
    assert [t.question for t in svc.history(SID)] == ["What is fair processing?"]


def test_refusals_count_but_are_not_remembered() -> None:
    svc = service([NO])
    outcome = svc.ask(SID, "GDPR cookies?")
    assert outcome.answer.status is AskStatus.NOT_IN_CORPUS
    assert outcome.questions_left == svc.limit - 1
    assert svc.history(SID) == []


def test_limit_reached_stops_before_any_call() -> None:
    svc = service()
    svc.sessions.set(SID, "ask.questions_used", svc.limit)
    outcome = svc.ask(SID, "One more?")
    assert outcome.answer is None and outcome.questions_left == 0
    assert "used all 15 questions" in outcome.message
    assert "your own API key" in outcome.message


def test_own_key_is_not_counted_and_reaches_the_router() -> None:
    seen: list = []
    svc = service(seen_keys=seen)
    key = OwnKey(provider="groq", api_key=SecretStr("k"))
    outcome = svc.ask(SID, "Question?", key)
    assert outcome.questions_left is None
    assert seen == [key]
    assert svc.questions_left(SID) == svc.limit


def test_pilot_mode_has_no_question_limit() -> None:
    outcome = service(mode=Mode.PILOT).ask(SID, "Question?")
    assert outcome.questions_left is None


def test_provider_failure_gives_a_friendly_message_and_costs_nothing() -> None:
    svc = service([ProviderUnavailableError("down")])
    outcome = svc.ask(SID, "Question?")
    assert outcome.answer is None
    assert "Try again in a minute" in outcome.message
    assert outcome.questions_left == svc.limit


def test_pilot_failure_points_to_ollama() -> None:
    outcome = service([ProviderUnavailableError("down")], mode=Mode.PILOT).ask(SID, "Question?")
    assert "Ollama is running" in outcome.message


def test_unreadable_reply_asks_to_try_again() -> None:
    outcome = service(["not json"]).ask(SID, "Question?")
    assert outcome.message == "The AI's reply could not be read. Please ask again."


def test_empty_and_overlong_questions_are_refused_locally() -> None:
    svc = service()
    assert svc.ask(SID, "   ").message.startswith("Type a question")
    assert "under 1000 characters" in svc.ask(SID, "x" * 1001).message
    assert svc.questions_left(SID) == svc.limit


def test_clear_history() -> None:
    svc = service()
    svc.ask(SID, "What is fair processing?")
    svc.clear_history(SID)
    assert svc.history(SID) == []


def test_logs_record_events_never_the_question(caplog) -> None:
    caplog.set_level("INFO", logger="oluso.ask")
    service().ask(SID, "Does Ada Obi at ada@shop.ng need to register?")
    service([ProviderUnavailableError("down")]).ask(SID, "Does Ada Obi need to register?")
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "ask_the_law: answered" in logged and "no provider answered" in logged
    assert "Ada" not in logged and "register" not in logged


def test_pilot_mode_shows_the_local_model_fewer_passages() -> None:
    # Ten passages can fill the local model's 8,192-token window (config/llm.yaml).
    assert service(mode=Mode.PILOT)._passages() == 6
    assert service(mode=Mode.DEMO)._passages() == 10

"""The Ask the Law use case for any front end: limits, memory and friendly errors.

The core (``oluso.core.qa.ask``) answers one question. This service adds what a
page needs around it:

- the per-session question limit of the public demo (``config/limits.yaml``),
  which a visitor's own key and Pilot Mode do not use up;
- short conversation memory, held in the session store only (brief Module C);
- friendly messages instead of errors when providers are busy or unconfigured;
- event-only logging: what happened, never what was asked (brief Section 4.2).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from oluso.adapters.corpus_files import load_chunks, load_units
from oluso.config import Mode, Settings, get_settings, load_limits, load_llm, load_sources
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.interfaces import Retriever, SessionStore
from oluso.core.llm.errors import AllProvidersFailedError, InvalidStructuredOutputError
from oluso.core.llm.router import ProviderRouter
from oluso.core.prompts import load_prompt, prompt_version
from oluso.core.qa.ask import AskAnswer, AskStatus, AskTheLaw, Turn
from oluso.core.retrieval.links import ProvisionLinks
from oluso.services.llm import OwnKey, build_router

log = logging.getLogger("oluso.ask")

PROMPT = "ask_the_law"
SEARCH_PROMPT = "search_queries"
_USED = "ask.questions_used"
_HISTORY = "ask.history"


@dataclass(frozen=True)
class AskOutcome:
    """What the page shows: an answer, or a friendly message, and the questions left."""

    answer: AskAnswer | None = None
    message: str | None = None
    questions_left: int | None = None  # None when no limit applies


@lru_cache
def get_corpus_index() -> CorpusIndex:
    return CorpusIndex(load_units(load_sources().processed_path()))


@lru_cache
def get_provision_links() -> ProvisionLinks:
    return ProvisionLinks(load_chunks(load_sources().processed_path()))


def _default_retriever() -> Retriever:
    from oluso.services.retrieval import get_retriever  # loads the embedding model: on first use

    return get_retriever()


class AskService:
    def __init__(
        self,
        sessions: SessionStore,
        *,
        settings: Settings | None = None,
        retriever: Callable[[], Retriever] = _default_retriever,
        router: Callable[[OwnKey | None], ProviderRouter] = build_router,
        corpus: Callable[[], CorpusIndex] = get_corpus_index,
    ) -> None:
        self.sessions = sessions
        self.settings = settings or get_settings()
        self._retriever = retriever
        self._router = router
        self._corpus = corpus
        self.config = load_llm().ask_the_law
        self.limit = load_limits().session.chat_questions_per_session

    def questions_left(self, session_id: str, own_key: OwnKey | None = None) -> int | None:
        if self.settings.oluso_mode is Mode.PILOT or own_key is not None:
            return None
        return max(0, self.limit - (self.sessions.get(session_id, _USED) or 0))

    def history(self, session_id: str) -> list[Turn]:
        return list(self.sessions.get(session_id, _HISTORY) or [])

    def clear_history(self, session_id: str) -> None:
        self.sessions.set(session_id, _HISTORY, [])

    def ask(self, session_id: str, question: str, own_key: OwnKey | None = None) -> AskOutcome:
        left = self.questions_left(session_id, own_key)
        question = question.strip()
        if not question:
            return AskOutcome(
                message="Type a question about the NDPA or GAID.", questions_left=left
            )
        if len(question) > self.config.max_question_chars:
            return AskOutcome(
                message=f"Please keep questions under {self.config.max_question_chars} characters.",
                questions_left=left,
            )
        if left == 0:
            return AskOutcome(
                message=(
                    f"You have used all {self.limit} questions for this session. This limit "
                    "protects the demo's free AI quota. You can add your own API key to "
                    "keep going, or browse the sample assessments."
                ),
                questions_left=0,
            )

        router = self._router(own_key)
        engine = AskTheLaw(
            self._retriever(),
            router,
            self._corpus(),
            prompt=load_prompt(PROMPT),
            prompt_version=prompt_version(PROMPT),
            search_prompt=load_prompt(SEARCH_PROMPT) if self.config.rewrite_queries else None,
            k=self._passages(),
            search_depth=self.config.search_depth,
            links=get_provision_links() if self.config.link_passages else None,
            link_places=self.config.link_passages,
            history_turns=self.config.history_turns,
        )
        try:
            answer = engine.ask(question, self.history(session_id))
        except AllProvidersFailedError as exc:
            log.warning("ask_the_law: no provider answered (%s)", exc)
            return AskOutcome(message=self._unavailable_message(own_key), questions_left=left)
        except InvalidStructuredOutputError:
            log.warning("ask_the_law: unreadable model reply")
            return AskOutcome(
                message="The AI's reply could not be read. Please ask again.", questions_left=left
            )

        if answer.provider is not None and left is not None:
            used = (self.sessions.get(session_id, _USED) or 0) + 1
            self.sessions.set(session_id, _USED, used)
            left = max(0, self.limit - used)
        if answer.status is AskStatus.ANSWERED:
            turns = [
                *self.history(session_id),
                Turn(question=answer.question, answer=answer.answer),
            ]
            self.sessions.set(session_id, _HISTORY, turns[-max(self.config.history_turns, 1) :])
        log.info(
            "ask_the_law: %s (provider=%s, citations=%d, flagged=%d)",
            answer.status.value,
            answer.provider,
            len(answer.citations),
            len(answer.flagged),
        )
        return AskOutcome(answer=answer, questions_left=left)

    def _passages(self) -> int:
        """Fewer passages for the local model, whose context window is small."""
        if self.settings.oluso_mode is Mode.PILOT:
            return self.config.pilot_retrieval_k
        return self.config.retrieval_k

    def _unavailable_message(self, own_key: OwnKey | None) -> str:
        if self.settings.oluso_mode is Mode.PILOT:
            return (
                "No local model answered. Check that Ollama is running and that the model "
                "named in OLLAMA_MODEL has been pulled (see docs/pilot-mode.md)."
            )
        if own_key is not None:
            return (
                "Your API key did not work for this request. Check the key and provider, "
                "or remove it to use the demo's shared quota."
            )
        return (
            "The demo's free AI quota is used up or the providers are busy right now. "
            "Try again in a minute, browse the sample assessments, or add your own API key."
        )

"""Ask the Law: question -> redact -> retrieve -> grounded answer -> checked citations.

Brief Module C and Section 4.3. The steps, in order:

1. **Redact** the question (``core/privacy/redaction.py``), so identifiers never
   reach the provider, the retriever or the conversation memory.
2. **Retrieve** the best passages. A follow-up question is searched together
   with the previous one, so "and for processors?" still finds the right law.
3. **Ask the model** for JSON: ``answerable`` and ``answer``. The model is
   shown only the passages, and judges whether they answer the question. This
   is the out-of-scope check: retrieval scores alone cannot make it, because
   in-scope and out-of-scope questions get overlapping scores (docs/evaluation.md).
4. **Validate citations** (``core/citations/validator.py``). An answer with no
   verified citation left is withheld: Olùṣọ́ never shows an uncited answer.

Everything here is pure: the retriever and the router arrive as arguments, so
tests run with fakes and no network.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from oluso.core.citations.resolve import CorpusIndex
from oluso.core.citations.validator import CitationCheck, validate_citations
from oluso.core.interfaces import Retriever
from oluso.core.llm.router import ProviderRouter
from oluso.core.models import Chunk, Message
from oluso.core.privacy.redaction import Redaction, redact
from oluso.core.retrieval.models import unit_label

NOT_IN_CORPUS = (
    "Not found in the NDPA/GAID corpus. Olùṣọ́ answers only from the Nigeria Data "
    "Protection Act 2023 and the GAID 2025, and the passages it found do not answer this "
    "question."
)
UNVERIFIED = (
    "Olùṣọ́ drafted an answer but could not verify its citations against the passages "
    "it retrieved, so the answer is not shown. The passages it found are below."
)


class AskStatus(StrEnum):
    ANSWERED = "answered"
    NOT_IN_CORPUS = "not_in_corpus"
    UNVERIFIED = "unverified"


class DraftAnswer(BaseModel):
    """The JSON the model must return (prompt ``ask_the_law``)."""

    answerable: bool = Field(description="true only if the excerpts answer the question")
    answer: str = Field(description="the answer with inline citations; empty if not answerable")


class Source(BaseModel):
    """A retrieved passage shown under the answer, so the reader can check it."""

    model_config = ConfigDict(frozen=True)

    ref: str  # whole-provision reference, e.g. "GAID Art. 10"
    title: str | None
    page: int
    page_end: int
    text: str
    cited: bool


class Turn(BaseModel):
    """One earlier exchange kept in session memory (already redacted)."""

    model_config = ConfigDict(frozen=True)

    question: str
    answer: str


class AskAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    question: str  # as sent, after redaction
    status: AskStatus
    answer: str
    citations: list[str]
    flagged: list[CitationCheck]
    sources: list[Source]
    redaction: Redaction
    # "How this was produced" (brief Section 4.3). None when no model was called.
    provider: str | None = None
    model: str | None = None
    data_left_machine: bool = False
    prompt_version: str


class AskTheLaw:
    def __init__(
        self,
        retriever: Retriever,
        router: ProviderRouter,
        corpus: CorpusIndex,
        *,
        prompt: str,
        prompt_version: str,
        k: int = 5,
        history_turns: int = 3,
    ) -> None:
        self.retriever = retriever
        self.router = router
        self.corpus = corpus
        self.prompt = prompt
        self.prompt_version = prompt_version
        self.k = k
        self.history_turns = history_turns

    def ask(self, question: str, history: Sequence[Turn] = ()) -> AskAnswer:
        redaction = redact(question.strip())
        asked = redaction.text
        recent = list(history)[-self.history_turns :] if self.history_turns else []
        query = f"{recent[-1].question} {asked}" if recent else asked
        chunks = self.retriever.retrieve(query, k=self.k)
        if not chunks:
            return self._reply(asked, AskStatus.NOT_IN_CORPUS, NOT_IN_CORPUS, redaction, chunks)

        messages = [Message(role="system", content=self.prompt)]
        for turn in recent:
            messages.append(Message(role="user", content=f"<question>{turn.question}</question>"))
            messages.append(Message(role="assistant", content=turn.answer))
        messages.append(Message(role="user", content=_user_message(asked, chunks)))

        draft, result = self.router.generate_structured(messages, DraftAnswer)
        produced = {
            "provider": result.provider,
            "model": result.model,
            "data_left_machine": result.data_leaves_machine,
        }
        if not draft.answerable or not draft.answer.strip():
            return self._reply(
                asked, AskStatus.NOT_IN_CORPUS, NOT_IN_CORPUS, redaction, chunks, **produced
            )
        checked = validate_citations(draft.answer, chunks, self.corpus)
        if not checked.cited:
            return self._reply(
                asked,
                AskStatus.UNVERIFIED,
                UNVERIFIED,
                redaction,
                chunks,
                flagged=list(checked.flagged),
                **produced,
            )
        return self._reply(
            asked,
            AskStatus.ANSWERED,
            checked.text,
            redaction,
            chunks,
            citations=[str(r) for r in checked.cited],
            flagged=list(checked.flagged),
            **produced,
        )

    def _reply(
        self,
        asked: str,
        status: AskStatus,
        answer: str,
        redaction: Redaction,
        chunks: Sequence[Chunk],
        *,
        citations: list[str] | None = None,
        flagged: list[CitationCheck] | None = None,
        **produced,
    ) -> AskAnswer:
        cited_units = {c.split("(", 1)[0] for c in citations or []}
        sources = [
            Source(
                ref=unit_label(c),
                title=c.title,
                page=c.page,
                page_end=c.page_end,
                text=c.text,
                cited=unit_label(c) in cited_units,
            )
            for c in chunks
        ]
        return AskAnswer(
            question=asked,
            status=status,
            answer=answer,
            citations=citations or [],
            flagged=flagged or [],
            sources=sources,
            redaction=redaction,
            prompt_version=self.prompt_version,
            **produced,
        )


def _user_message(question: str, chunks: Sequence[Chunk]) -> str:
    excerpts = "\n".join(
        f'<excerpt ref="{unit_label(c)}" title="{c.title or ""}" pages="{c.page}-{c.page_end}">\n'
        f"{c.text}\n</excerpt>"
        for c in chunks
    )
    return f"<question>{question}</question>\n<excerpts>\n{excerpts}\n</excerpts>"

"""Ask the Law: question -> redact -> retrieve -> grounded answer -> checked citations.

Brief Module C and Section 4.3. The steps, in order:

1. **Redact** the question (``core/privacy/redaction.py``), so identifiers never
   reach the provider, the retriever or the conversation memory.
2. **Plan the search** (optional, on by default): the model lists each separate
   issue the question raises, with one or two short queries for each in the law's
   own words. Business owners ask "someone hacked our email list"; the NDPA says
   "personal data breach".
3. **Retrieve issue by issue** (``core/retrieval/selection.py``): one search with the
   question itself and one per issue, fused so that the question and each issue have
   one vote each. One passage per provision; a provision the question names
   ("section 40") goes first. A few places go to provisions linked to those found
   (``core/retrieval/links.py``): GAID Art. 11 with NDPA s.32, the provisions saying
   who is "of major importance" with any that use the term. A follow-up question is
   searched together with the previous one.
4. **Ask the model** for JSON: ``answerable`` and ``answer``. The model is
   shown only the passages, and judges whether they answer the question. This
   is the out-of-scope check: retrieval scores alone cannot make it, because
   in-scope and out-of-scope questions get overlapping scores (docs/evaluation.md).
5. **Check citations** (``core/citations/validator.py``) and **figures**
   (``core/citations/support.py``): a sentence whose numbers are not in the law it
   cites is removed. An answer with no verified citation left is withheld:
   Olùṣọ́ never shows an uncited answer.
   Citations written in round brackets or named in the sentence are put in square
   brackets first (``core/citations/forms.py``), so they are checked too.
6. **Remove unsupported "you don't need to" claims** (``core/citations/negatives.py``):
   a passage can show what the law requires, not that nothing else does.
7. **Flag claims of silence.** "The law does not specify..." from a model that saw
   only some passages is the other way an answer misleads, so such answers carry
   a caution. An answer citing a provision whose text is unclear (``ask_cautions.yaml``)
   carries that provision's caution.

Everything here is pure: the retriever and the router arrive as arguments, so
tests run with fakes and no network.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from oluso.core.citations.forms import bracket_citations
from oluso.core.citations.negatives import check_negative_claims
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.citations.support import check_figures
from oluso.core.citations.typography import plain
from oluso.core.citations.validator import CitationCheck, refs_in_brackets, validate_citations
from oluso.core.interfaces import Retriever
from oluso.core.llm.errors import ProviderError
from oluso.core.llm.router import ProviderRouter
from oluso.core.models import Chunk, Message
from oluso.core.privacy.redaction import Redaction, redact
from oluso.core.qa.cautions import cautions_for
from oluso.core.retrieval.links import ProvisionLinks
from oluso.core.retrieval.models import unit_label
from oluso.core.retrieval.query_refs import refs_in_query
from oluso.core.retrieval.selection import fuse_lists, select_passages

NOT_IN_CORPUS = (
    "Not found in the NDPA/GAID corpus. Olùṣọ́ answers only from the Nigeria Data "
    "Protection Act 2023 and the GAID 2025, and the passages it found do not answer this "
    "question."
)
UNVERIFIED = (
    "Olùṣọ́ drafted an answer but could not verify its citations against the passages "
    "it retrieved, so the answer is not shown. The passages it found are below."
)
CAUTION_SILENCE = (
    "Olùṣọ́ answered from part of the law only. Where it says something is not set out, "
    "or will be set later, check the full NDPA and GAID: another provision may cover it."
)
_SILENCE = re.compile(
    r"(?i)\b(?:(?:is|are) not (?:specified|stated|set out|defined|covered|mentioned|provided)|"
    r"(?:does|do) not (?:specify|state|say|set out|define|mention|provide)|"
    r"(?:will|would) be (?:set|prescribed|specified|determined)|"
    r"to be (?:prescribed|determined|specified)|(?:is|are) silent)\b"
)
_MAX_ISSUES = 4
_MAX_QUERIES_PER_ISSUE = 2
_MAX_QUERY_CHARS = 150


class AskStatus(StrEnum):
    ANSWERED = "answered"
    NOT_IN_CORPUS = "not_in_corpus"
    UNVERIFIED = "unverified"


class SearchIssue(BaseModel):
    issue: str = Field(description="one separate issue the question raises, in a few words")
    queries: list[str] = Field(description="one or two short queries in the law's own words")


class SearchPlan(BaseModel):
    """The JSON the model must return (prompt ``search_queries``)."""

    issues: list[SearchIssue] = Field(description="one to four separate issues")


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
    search_queries: list[str] = Field(default_factory=list)  # every query, issue by issue
    search_issues: list[str] = Field(default_factory=list)  # the issues the plan found
    removed_statements: list[str] = Field(default_factory=list)  # failed the figures check
    removed_claims: list[str] = Field(default_factory=list)  # unsupported "need not" claims
    caution: str | None = None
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
        search_prompt: str | None = None,
        k: int = 5,
        search_depth: int = 20,
        links: ProvisionLinks | None = None,
        link_places: int = 0,
        history_turns: int = 3,
    ) -> None:
        self.retriever = retriever
        self.router = router
        self.corpus = corpus
        self.prompt = prompt
        self.prompt_version = prompt_version
        self.search_prompt = search_prompt  # None: search with the question only
        self.k = k  # passages shown to the model
        self.search_depth = search_depth  # results read from each search
        self.links = links  # provisions that belong together (core/retrieval/links.py)
        self.link_places = link_places
        self.history_turns = history_turns

    def ask(self, question: str, history: Sequence[Turn] = ()) -> AskAnswer:
        redaction = redact(question.strip())
        asked = redaction.text
        recent = list(history)[-self.history_turns :] if self.history_turns else []
        previous = recent[-1].question if recent else None
        plan = self._search_plan(asked, previous)
        chunks = self._retrieve(f"{previous} {asked}" if previous else asked, plan, asked)
        found = {
            "search_queries": [q for _, queries in plan for q in queries],
            "search_issues": [issue for issue, _ in plan],
        }
        if not chunks:
            return self._reply(
                asked, AskStatus.NOT_IN_CORPUS, NOT_IN_CORPUS, redaction, chunks, **found
            )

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
            **found,
        }
        if not draft.answerable or not draft.answer.strip():
            return self._reply(
                asked, AskStatus.NOT_IN_CORPUS, NOT_IN_CORPUS, redaction, chunks, **produced
            )
        checked = validate_citations(bracket_citations(plain(draft.answer)), chunks, self.corpus)
        figures = check_figures(checked.text, chunks, self.corpus)
        negatives = check_negative_claims(figures.text, chunks)
        remaining = list(dict.fromkeys(refs_in_brackets(negatives.text)))
        notes = {
            "flagged": list(checked.flagged),
            "removed_statements": list(figures.removed),
            "removed_claims": list(negatives.removed),
        }
        if not remaining:
            return self._reply(
                asked, AskStatus.UNVERIFIED, UNVERIFIED, redaction, chunks, **notes, **produced
            )
        return self._reply(
            asked,
            AskStatus.ANSWERED,
            negatives.text,
            redaction,
            chunks,
            citations=remaining,
            caution=_caution(negatives.text, remaining),
            **notes,
            **produced,
        )

    def _search_plan(self, question: str, previous: str | None) -> list[tuple[str, list[str]]]:
        """Each issue with its queries in the law's own words; empty if off or failed.

        A failure here never stops the answer: searching with the question alone is
        what Olùṣọ́ did before this step existed.
        """
        if self.search_prompt is None:
            return []
        context = f"<previous_question>{previous}</previous_question>\n" if previous else ""
        messages = [
            Message(role="system", content=self.search_prompt),
            Message(role="user", content=f"{context}<question>{question}</question>"),
        ]
        try:
            found, _ = self.router.generate_structured(messages, SearchPlan)
        except ProviderError:
            return []
        plan: list[tuple[str, list[str]]] = []
        seen: set[str] = set()
        for item in found.issues[:_MAX_ISSUES]:
            queries = []
            for query in item.queries[:_MAX_QUERIES_PER_ISSUE]:
                cleaned = " ".join(query.split())[:_MAX_QUERY_CHARS]
                if cleaned and cleaned.lower() not in seen:
                    seen.add(cleaned.lower())
                    queries.append(cleaned)
            if queries:
                plan.append((" ".join(item.issue.split())[:_MAX_QUERY_CHARS], queries))
        return plan

    def _retrieve(
        self, query: str, plan: Sequence[tuple[str, Sequence[str]]], question: str
    ) -> list[Chunk]:
        """One search with the question, one per issue (its queries fused), then fused."""
        question_list = self.retriever.retrieve(query, k=self.search_depth)
        issue_lists = []
        for _, queries in plan:
            ranked = [self.retriever.retrieve(q, k=self.search_depth) for q in queries]
            issue_lists.append(fuse_lists(ranked))
        named = [str(ref) for ref in refs_in_query(question)]
        return select_passages(
            [question_list, *issue_lists], self.k, named, self.links, self.link_places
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
        removed_statements: list[str] | None = None,
        removed_claims: list[str] | None = None,
        caution: str | None = None,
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
            removed_statements=removed_statements or [],
            removed_claims=removed_claims or [],
            caution=caution,
            **produced,
        )


def _caution(text: str, citations: list[str]) -> str | None:
    found = ([CAUTION_SILENCE] if _SILENCE.search(text) else []) + cautions_for(citations)
    return "\n\n".join(found) or None


def _user_message(question: str, chunks: Sequence[Chunk]) -> str:
    excerpts = "\n".join(
        f'<excerpt ref="{unit_label(c)}" title="{c.title or ""}" pages="{c.page}-{c.page_end}">\n'
        f"{c.text}\n</excerpt>"
        for c in chunks
    )
    return f"<question>{question}</question>\n<excerpts>\n{excerpts}\n</excerpts>"

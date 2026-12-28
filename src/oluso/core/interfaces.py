"""Ports: the only ways the domain talks to the outside world.

These are ``typing.Protocol`` classes (structural typing). An adapter does not
need to inherit from them; it only needs matching methods. That keeps adapters
free of any dependency on core internals beyond the models, and lets tests pass
in simple fakes.

Each port names the adapters that implement it, or will in a later milestone.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel

from oluso.core.models import Chunk, LLMResult, Message
from oluso.core.retrieval.models import RetrievalFilters


@runtime_checkable
class LLMProvider(Protocol):
    """A language model. Adapters (M3): Gemini, Groq, Ollama, Fake."""

    name: str
    model: str
    data_leaves_machine: bool

    def generate(self, messages: list[Message], schema: type[BaseModel] | None = None) -> LLMResult:
        """Return a completion. If ``schema`` is given, the text must be JSON for it."""
        ...


@runtime_checkable
class ResponseCache(Protocol):
    """Stored LLM replies keyed by a hash of provider, model, prompt and schema. Adapter (M3): disk.

    For development and evaluation runs only, to spare free-tier quotas. It is off in the
    public demo and in Pilot Mode, because a cached prompt can contain what a visitor typed.
    """

    def get(self, key: str) -> LLMResult | None: ...

    def put(self, key: str, result: LLMResult) -> None: ...


@runtime_checkable
class Retriever(Protocol):
    """Search over the NDPA/GAID corpus. Adapter (M2): numpy embeddings + BM25 hybrid."""

    def retrieve(
        self, query: str, k: int = 5, filters: RetrievalFilters | None = None
    ) -> list[Chunk]: ...


@runtime_checkable
class Embedder(Protocol):
    """Turns text into vectors for dense search. Adapters (M2): fastembed, Fake.

    Documents and queries have separate methods because some models (BGE)
    expect an instruction prefix on queries only. Vectors are L2-normalised,
    so a dot product is the cosine similarity.
    """

    model_id: str
    dim: int

    def embed_documents(self, texts: Sequence[str]) -> Sequence[Sequence[float]]: ...

    def embed_query(self, text: str) -> Sequence[float]: ...


@runtime_checkable
class DocumentStore(Protocol):
    """Somewhere to keep generated drafts. Adapter (M7): in-memory.

    Production would back this with encrypted object storage (S3 + KMS).
    """

    def put(self, key: str, content: bytes) -> None: ...

    def get(self, key: str) -> bytes | None: ...

    def delete(self, key: str) -> None: ...


@runtime_checkable
class SessionStore(Protocol):
    """Per-session state such as budgets and conversation memory. Adapter (M3): in-memory.

    No implementation may persist visitor input to disk (brief Section 4.2).
    """

    def get(self, session_id: str, key: str) -> Any: ...

    def set(self, session_id: str, key: str, value: Any) -> None: ...

    def wipe(self, session_id: str) -> None:
        """Delete everything held for the session (Pilot Mode "delete session")."""
        ...


@runtime_checkable
class Clock(Protocol):
    """The current time. Injected so deadline logic is testable with a fixed date."""

    def now(self) -> datetime: ...

    def today(self) -> date: ...

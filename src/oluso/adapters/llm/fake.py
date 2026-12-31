"""A deterministic provider for tests and CI (brief Section 6.2). No network, no keys.

Give it a list of replies (returned in order, the last one repeated) or a
function from messages to a reply. A reply may also be an exception instance,
which is raised instead, so tests can script rate limits and outages.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pydantic import BaseModel

from oluso.core.models import LLMResult, Message

Reply = str | Exception


class FakeProvider:
    def __init__(
        self,
        replies: Sequence[Reply] | Callable[[list[Message]], Reply] = ("{}",),
        *,
        name: str = "fake",
        model: str = "fake-model",
        data_leaves_machine: bool = False,
    ) -> None:
        self.name = name
        self.model = model
        self.data_leaves_machine = data_leaves_machine
        self._replies = replies
        self.calls: list[list[Message]] = []

    def generate(self, messages: list[Message], schema: type[BaseModel] | None = None) -> LLMResult:
        self.calls.append(list(messages))
        if callable(self._replies):
            reply = self._replies(list(messages))
        else:
            index = min(len(self.calls) - 1, len(self._replies) - 1)
            reply = self._replies[index]
        if isinstance(reply, Exception):
            raise reply
        return LLMResult(
            text=reply,
            provider=self.name,
            model=self.model,
            latency_ms=0.0,
            data_leaves_machine=self.data_leaves_machine,
        )

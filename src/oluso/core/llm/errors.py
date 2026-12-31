"""Errors every LLM adapter translates its vendor's exceptions into.

The router decides what to do from the error type alone, so adding a provider
never touches the fallback logic: rate limited means wait and retry, then move
on; unavailable means move on at once.
"""

from __future__ import annotations


class ProviderError(Exception):
    """Base class. The message is safe to log: never include prompts or keys."""


class RateLimitedError(ProviderError):
    """The provider refused for quota or rate reasons. Worth a short wait and a retry."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ProviderUnavailableError(ProviderError):
    """Timeouts, server errors, refused connections, bad keys: try the next provider."""


class AllProvidersFailedError(ProviderError):
    """Every provider in the chain failed. The UI shows a friendly message, never a crash."""

    def __init__(self, failures: list[tuple[str, str]]) -> None:
        self.failures = failures  # (provider name, error class name), safe to show
        names = ", ".join(f"{name}: {kind}" for name, kind in failures) or "no provider configured"
        super().__init__(f"no provider could answer ({names})")


class InvalidStructuredOutputError(ProviderError):
    """The model's reply was not valid JSON for the schema, even after one repair attempt."""

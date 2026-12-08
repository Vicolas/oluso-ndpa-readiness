"""Clock adapters: the real clock and a fixed one for tests and evaluation runs."""

from __future__ import annotations

from datetime import UTC, date, datetime

# Nigeria uses West Africa Time (UTC+1) all year. M0 keeps UTC; deadline logic
# (M6) decides whether a local date is needed and records that in an ADR.


class SystemClock:
    """Reads the operating system clock, in UTC."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def today(self) -> date:
        return self.now().date()


class FixedClock:
    """Always returns the same instant, so date-dependent tests are repeatable."""

    def __init__(self, fixed: datetime) -> None:
        if fixed.tzinfo is None:
            raise ValueError("FixedClock needs a timezone-aware datetime")
        self._fixed = fixed

    def now(self) -> datetime:
        return self._fixed

    def today(self) -> date:
        return self._fixed.date()

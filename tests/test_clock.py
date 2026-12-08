from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from oluso.adapters.clock import FixedClock, SystemClock
from oluso.core.interfaces import Clock


def test_clocks_satisfy_the_port() -> None:
    assert isinstance(SystemClock(), Clock)
    assert isinstance(FixedClock(datetime(2027, 1, 1, tzinfo=UTC)), Clock)


def test_fixed_clock_is_fixed() -> None:
    clock = FixedClock(datetime(2027, 3, 31, 9, 0, tzinfo=UTC))
    assert clock.today() == date(2027, 3, 31)
    assert clock.now() == clock.now()


def test_fixed_clock_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError):
        FixedClock(datetime(2027, 1, 1))  # deliberately naive

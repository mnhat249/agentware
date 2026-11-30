"""A minimum gap between requests to one API (Semantic Scholar: 1 per second)."""

from __future__ import annotations

import time
from collections.abc import Callable


class RateLimiter:
    """``wait()`` blocks until ``min_interval_s`` has passed since the previous call.

    The clock and the sleep are injected so tests run on a fake clock; in the app the sleep
    is the kill switch's, so a stop cuts the wait short.
    """

    def __init__(
        self,
        min_interval_s: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._gap = min_interval_s
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def wait(self) -> float:
        """Sleep as long as needed, mark a request as made, return the seconds slept."""
        slept = 0.0
        if self._last is not None:
            slept = max(0.0, self._last + self._gap - self._clock())
            if slept > 0:
                self._sleep(slept)
        self._last = self._clock() + slept
        return slept

"""Daily request budget per provider/model (S04 T04).

Gemini's free counters reset at midnight Pacific; Groq's are tracked per UTC day. Limits are
learned at runtime: a per-day 429 marks the model exhausted until its next reset, and a
configured cap keeps usage below the free allowance even before any 429 arrives.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from agentware.store import repo

PACIFIC = ZoneInfo("America/Los_Angeles")


def day_key(provider: str, now: datetime) -> str:
    if provider == "gemini":
        return now.astimezone(PACIFIC).date().isoformat()
    return now.astimezone(UTC).date().isoformat()


def next_reset(provider: str, now: datetime) -> datetime:
    tz = PACIFIC if provider == "gemini" else UTC
    local = now.astimezone(tz)
    midnight = datetime.combine(local.date() + timedelta(days=1), time(0), tzinfo=tz)
    return midnight.astimezone(UTC)


class Budget:
    def __init__(self, conn: sqlite3.Connection, *, now: datetime, caps: dict[str, int]) -> None:
        self._conn = conn
        self._now = now
        self._caps = caps

    def available(self, provider: str, model: str) -> bool:
        usage = repo.get_usage(self._conn, provider, model, day_key(provider, self._now))
        if usage.exhausted_until is not None and usage.exhausted_until > self._now:
            return False
        cap = self._caps.get(provider)
        return cap is None or usage.requests < cap

    def record(self, provider: str, model: str, *, tokens: int) -> None:
        repo.add_usage(
            self._conn, provider, model, day_key(provider, self._now), requests=1, tokens=tokens
        )

    def exhaust(self, provider: str, model: str) -> datetime:
        until = next_reset(provider, self._now)
        repo.set_exhausted(self._conn, provider, model, day_key(provider, self._now), until=until)
        return until

    def used_today(self, provider: str) -> int:
        day = day_key(provider, self._now)
        return sum(
            u.requests for u in repo.usage_for_day(self._conn, day) if u.provider == provider
        )

"""UTC time helpers shared by the store, traces and CLI."""

from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def ensure_aware(dt: datetime) -> datetime:
    """Reject naive datetimes; every timestamp in Agentware is timezone-aware."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("naive datetime: use timezone-aware UTC datetimes")
    return dt.astimezone(UTC)


def to_iso(dt: datetime, *, timespec: str = "milliseconds") -> str:
    """ISO-8601 UTC text with a trailing Z, e.g. 2026-11-30T09:00:01.123Z."""
    return ensure_aware(dt).isoformat(timespec=timespec).replace("+00:00", "Z")


def from_iso(text: str) -> datetime:
    """Parse ISO-8601 text; values without an offset are taken as UTC."""
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def compact(dt: datetime) -> str:
    """Filename-safe UTC stamp, e.g. 20261130T090001Z."""
    return ensure_aware(dt).strftime("%Y%m%dT%H%M%SZ")

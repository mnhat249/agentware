"""Plain data for one paper, as stored in ``paper_meta`` (migration 0003)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

# New ids (2611.12345) and old ids (cs/0112017); a version suffix (v2) is dropped.
_ARXIV_ID = re.compile(
    r"(?:arxiv:)?(?P<id>\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?", re.IGNORECASE
)

MAX_TEXT = 4000  # abstract / tldr / bibtex limit
MAX_NAME = 200


def normalize_arxiv_id(value: str) -> str | None:
    """``arXiv:2401.01234v2`` / ``2401.01234`` -> ``2401.01234``; None when it is no id."""
    match = _ARXIV_ID.fullmatch(value.strip())
    return match["id"].lower() if match else None


def clamp(value: object, limit: int = MAX_TEXT) -> str | None:
    """A whitespace-normalised string of at most ``limit`` characters, else None."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text[:limit] or None


def safe_https_url(value: object) -> str | None:
    """Only ``https`` links are kept: an API can never hand the UI ``file:`` or ``javascript:``."""
    text = clamp(value, 500)
    return text if text and text.lower().startswith("https://") and " " not in text else None


@dataclass(frozen=True)
class Link:
    name: str
    url: str


@dataclass
class PaperMeta:
    arxiv_id: str
    title: str = ""
    story_id: int | None = None
    authors: list[str] = field(default_factory=list)
    author_ids: list[str | None] = field(default_factory=list)
    abstract: str | None = None
    tldr: str | None = None
    venue: str | None = None
    year: int | None = None
    bibtex: str | None = None
    code_url: str | None = None
    models: list[Link] = field(default_factory=list)
    datasets: list[Link] = field(default_factory=list)
    citation_count: int | None = None
    influential_count: int | None = None
    fetched_at: datetime | None = None
    refreshed_at: datetime | None = None
    not_found_until: datetime | None = None

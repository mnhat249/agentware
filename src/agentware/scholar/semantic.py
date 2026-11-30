"""Semantic Scholar Graph API: TLDR, citation counts, venue, BibTeX for a batch of papers.

``POST /graph/v1/paper/batch`` with ``arXiv:<id>`` ids. The key (optional, free) goes in the
``x-api-key`` header and is never traced. The keyless pool answers 429 often: that raises
:class:`ScholarUnavailable` and the caller tries again later. Data is credited to
"Semantic Scholar" (ODC-BY).
"""

from __future__ import annotations

from typing import Any

from agentware.scholar.limiter import RateLimiter
from agentware.scholar.models import MAX_NAME, PaperMeta, clamp, normalize_arxiv_id
from agentware.tools.http import HttpError, HttpGateway, HttpStatusError

BATCH_URL = "https://api.semanticscholar.org/graph/v1/paper/batch"
FIELDS = (
    "title,abstract,year,venue,tldr,citationCount,influentialCitationCount,"
    "citationStyles,authors.authorId,authors.name"
)
MAX_BATCH = 100
MAX_AUTHORS = 50


class ScholarUnavailable(Exception):
    """The API refused or could not be reached; try again on a later run."""


class SemanticScholarClient:
    def __init__(
        self, http: HttpGateway, limiter: RateLimiter, *, api_key: str | None = None
    ) -> None:
        self._http = http
        self._limiter = limiter
        self._key = api_key

    def fetch(self, arxiv_ids: list[str]) -> dict[str, PaperMeta | None]:
        """Metadata per id; ``None`` for a paper S2 does not know (yet)."""
        out: dict[str, PaperMeta | None] = {}
        for start in range(0, len(arxiv_ids), MAX_BATCH):
            chunk = arxiv_ids[start : start + MAX_BATCH]
            out.update(zip(chunk, self._batch(chunk), strict=True))
        return out

    def _batch(self, ids: list[str]) -> list[PaperMeta | None]:
        self._limiter.wait()
        headers = {"x-api-key": self._key} if self._key else None
        try:
            response = self._http.post(
                f"{BATCH_URL}?fields={FIELDS}",
                source="scholar:semanticscholar",
                step="scholar",
                json_body={"ids": [f"arXiv:{i}" for i in ids]},
                headers=headers,
            )
            rows = response.json()
        except HttpStatusError as exc:
            raise ScholarUnavailable(f"Semantic Scholar answered {exc.status}") from exc
        except HttpError as exc:
            raise ScholarUnavailable("Semantic Scholar could not be reached") from exc
        except ValueError as exc:
            raise ScholarUnavailable("Semantic Scholar sent unreadable data") from exc
        if not isinstance(rows, list) or len(rows) != len(ids):
            raise ScholarUnavailable("Semantic Scholar sent an unexpected answer")
        return [_parse(i, row) for i, row in zip(ids, rows, strict=True)]


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _parse(arxiv_id: str, row: Any) -> PaperMeta | None:
    if not isinstance(row, dict):
        return None
    authors = [a for a in row.get("authors") or [] if isinstance(a, dict)][:MAX_AUTHORS]
    named = [(clamp(a.get("name"), MAX_NAME), clamp(a.get("authorId"), 40)) for a in authors]
    named = [(n, i) for n, i in named if n]
    tldr = row.get("tldr")
    styles = row.get("citationStyles")
    year = row.get("year")
    return PaperMeta(
        arxiv_id=normalize_arxiv_id(arxiv_id) or arxiv_id,
        title=clamp(row.get("title"), 300) or "",
        authors=[n for n, _ in named if n],
        author_ids=[i for _, i in named],
        abstract=clamp(row.get("abstract")),
        tldr=clamp(tldr.get("text")) if isinstance(tldr, dict) else None,
        venue=clamp(row.get("venue"), MAX_NAME),
        year=year if isinstance(year, int) and 1900 < year < 2200 else None,
        bibtex=clamp(styles.get("bibtex")) if isinstance(styles, dict) else None,
        citation_count=_count(row.get("citationCount")),
        influential_count=_count(row.get("influentialCitationCount")),
    )

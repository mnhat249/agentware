"""Semantic Scholar citation graph: what a paper cites and who cites it (GET only).

Only papers that have an arXiv id are kept (the app works with arXiv ids), the most
influential first. Titles are untrusted text and are clamped like all API text.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agentware.scholar.limiter import RateLimiter
from agentware.scholar.models import clamp, normalize_arxiv_id
from agentware.scholar.semantic import ScholarUnavailable
from agentware.tools.http import (
    HttpError,
    HttpGateway,
    HttpResponse,
    HttpStatusError,
    RateLimitedError,
)

BASE = "https://api.semanticscholar.org/graph/v1/paper"
FIELDS = "title,year,externalIds,isInfluential"
LIMIT = 100
KEEP = 20  # per direction


@dataclass(frozen=True)
class Neighbor:
    arxiv_id: str
    title: str
    year: int | None
    influential: bool


class GraphClient:
    def __init__(
        self, http: HttpGateway, limiter: RateLimiter, *, api_key: str | None = None
    ) -> None:
        self._http = http
        self._limiter = limiter
        self._key = api_key

    def references(self, arxiv_id: str) -> list[Neighbor]:
        return self._fetch(arxiv_id, "references", "citedPaper")

    def citations(self, arxiv_id: str) -> list[Neighbor]:
        return self._fetch(arxiv_id, "citations", "citingPaper")

    def _fetch(self, arxiv_id: str, edge: str, node: str) -> list[Neighbor]:
        self._limiter.wait()
        headers = {"x-api-key": self._key} if self._key else None
        try:
            response = self._http.get(
                f"{BASE}/arXiv:{arxiv_id}/{edge}?fields={FIELDS}&limit={LIMIT}",
                source="scholar:semanticscholar",
                step="scholar",
                conditional=False,
                headers=headers,
                retry_on_429=False,  # the keyless pool is busy often; try again next run
            )
            if not isinstance(response, HttpResponse):
                return []
            data = response.json()
        except HttpStatusError as exc:
            if exc.status == 404:
                return []  # S2 does not know the paper (yet)
            raise ScholarUnavailable(f"Semantic Scholar answered {exc.status}") from exc
        except RateLimitedError as exc:
            raise ScholarUnavailable("Semantic Scholar answered 429") from exc
        except HttpError as exc:
            raise ScholarUnavailable("Semantic Scholar could not be reached") from exc
        except ValueError as exc:
            raise ScholarUnavailable("Semantic Scholar sent unreadable data") from exc
        return _parse(data, node)


def _parse(data: Any, node: str) -> list[Neighbor]:
    rows = data.get("data") if isinstance(data, dict) else None
    found: list[Neighbor] = []
    for row in rows if isinstance(rows, list) else []:
        paper = row.get(node) if isinstance(row, dict) else None
        if not isinstance(paper, dict):
            continue
        ids = paper.get("externalIds")
        raw = ids.get("ArXiv") if isinstance(ids, dict) else None
        arxiv_id = normalize_arxiv_id(raw) if isinstance(raw, str) else None
        title = clamp(paper.get("title"), 300)
        if not arxiv_id or not title:
            continue
        year = paper.get("year")
        found.append(
            Neighbor(
                arxiv_id,
                title,
                year if isinstance(year, int) and 1900 < year < 2200 else None,
                bool(row.get("isInfluential")),
            )
        )
    found.sort(key=lambda n: (not n.influential, -(n.year or 0)))
    return found[:KEEP]

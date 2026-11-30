"""Hugging Face: the code repository, models and datasets linked to a paper (GET only)."""

from __future__ import annotations

from typing import Any

from agentware.scholar.limiter import RateLimiter
from agentware.scholar.models import Link, clamp, safe_https_url
from agentware.tools.http import HttpError, HttpGateway, HttpResponse

BASE = "https://huggingface.co"
MAX_LINKS = 10


class HuggingFaceClient:
    def __init__(self, http: HttpGateway, limiter: RateLimiter) -> None:
        self._http = http
        self._limiter = limiter

    def code_url(self, arxiv_id: str) -> str | None:
        """The GitHub repository named on the paper's HF page, when the paper is listed."""
        data = self._get(f"{BASE}/api/papers/{arxiv_id}")
        return safe_https_url(data.get("githubRepo")) if isinstance(data, dict) else None

    def models(self, arxiv_id: str) -> list[Link]:
        return self._links(f"{BASE}/api/models", arxiv_id, prefix="")

    def datasets(self, arxiv_id: str) -> list[Link]:
        return self._links(f"{BASE}/api/datasets", arxiv_id, prefix="datasets/")

    def _links(self, url: str, arxiv_id: str, *, prefix: str) -> list[Link]:
        data = self._get(f"{url}?filter=arxiv:{arxiv_id}&limit={MAX_LINKS}")
        links: list[Link] = []
        for row in data if isinstance(data, list) else []:
            name = clamp(row.get("id"), 120) if isinstance(row, dict) else None
            if name and " " not in name and not name.startswith("/") and ".." not in name:
                links.append(Link(name, f"{BASE}/{prefix}{name}"))
        return links[:MAX_LINKS]

    def _get(self, url: str) -> Any:
        """Parsed JSON, or None when HF does not list the paper or the call fails."""
        self._limiter.wait()
        try:
            response = self._http.get(
                url, source="scholar:huggingface", step="scholar", conditional=False
            )
            return response.json() if isinstance(response, HttpResponse) else None
        except (HttpError, ValueError):
            return None  # an unlisted paper answers 404; that is not an error here

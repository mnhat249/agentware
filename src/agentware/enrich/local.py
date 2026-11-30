"""Local article-text fallback: GET the page through the gateway, extract with trafilatura."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from agentware.tools.http import HttpError, HttpResponse, NotModified


class Getter(Protocol):
    def get(
        self,
        url: str,
        *,
        source: str,
        conditional: bool = True,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
        step: str = "collect",
    ) -> HttpResponse | NotModified: ...


def extract(html: str) -> str | None:
    import trafilatura  # heavy import, only when the fallback is used

    text = trafilatura.extract(html, include_comments=False, include_tables=False)
    return text.strip() if text and text.strip() else None


def fetch_text(http: Getter, url: str, *, max_chars: int) -> str | None:
    try:
        response = http.get(url, source="enrich_local", conditional=False, step="enrich")
    except HttpError:
        return None
    if isinstance(response, NotModified):
        return None
    content_type = response.headers.get("content-type", "")
    if content_type and "html" not in content_type and "xml" not in content_type:
        return None
    text = extract(response.text)
    return text[:max_chars] if text else None

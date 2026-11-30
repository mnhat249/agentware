"""Article text for the stories about to be summarized (S04 T05).

For each story: cached text (< 24 h) → Keenable (keyed, else keyless) → local trafilatura
extraction → the feed text already in the store. The trace records where each story's text
came from: ``keenable``, ``keenable_public``, ``local``, ``cache:<source>`` or ``feed``.
Fetched text is untrusted and is treated exactly like feed text by the summarizer.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit

from agentware.enrich import local
from agentware.enrich.keenable import KeenableClient
from agentware.store import repo
from agentware.tools.llm import Poster
from agentware.trace.writer import TraceSink

# Discussion pages (the article is what they link to) and arXiv: the abstract is already
# stored with the item, so the page is not fetched.
SKIP_HOSTS = frozenset(
    {"news.ycombinator.com", "bsky.app", "www.bsky.app", "arxiv.org", "export.arxiv.org"}
)
CACHE_HOURS = 24
_SCRIPTISH = re.compile(r"(?is)<(script|style|form)\b.*?</\1>")


@dataclass(frozen=True)
class ArticleText:
    story_id: int
    url: str | None
    text: str
    source: str  # keenable | keenable_public | local | feed (or cache:<source>)


class Fetcher(Poster, local.Getter, Protocol):
    """Anything with both ``get`` and ``post`` (the HTTP gateway)."""


def article_url(conn: sqlite3.Connection, story_id: int) -> str | None:
    """The best page to read for a story: its items' own links, discussion pages skipped."""
    for item in repo.list_story_items(conn, story_id):
        host = (urlsplit(item.url).hostname or "").lower()
        if item.url.startswith("http") and host not in SKIP_HOSTS:
            return item.url
    return None


def feed_text(conn: sqlite3.Connection, story_id: int, *, limit: int = 800) -> str:
    texts = [i.text for i in repo.list_story_items(conn, story_id) if i.text]
    return " ".join(texts)[:limit]


def clean(text: str, max_chars: int) -> str:
    text = _SCRIPTISH.sub(" ", text)
    return text.strip()[:max_chars]


def fetch_texts(
    conn: sqlite3.Connection,
    story_ids: list[int],
    *,
    http: Fetcher,
    trace: TraceSink,
    now: datetime,
    keenable_key: str | None,
    monthly_cap: int,
    max_chars: int,
    max_urls: int,
    sleep: Callable[[float], None],
    use_local: bool = True,
) -> dict[int, ArticleText]:
    out: dict[int, ArticleText] = {}
    wanted: dict[int, str] = {}
    for story_id in story_ids[:max_urls]:
        url = article_url(conn, story_id)
        if url is None:
            continue
        cached = repo.get_article(conn, url, since=now - timedelta(hours=CACHE_HOURS))
        if cached is not None:
            out[story_id] = ArticleText(story_id, url, cached[0], f"cache:{cached[1]}")
        else:
            wanted[story_id] = url

    if wanted:
        client = KeenableClient(
            http,
            conn,
            trace=trace,
            now=now,
            api_key=keenable_key,
            monthly_cap=monthly_cap,
            max_chars=max_chars,
            sleep=sleep,
        )
        pages = client.fetch(list(dict.fromkeys(wanted.values())))
        for story_id, url in wanted.items():
            page = pages.get(url)
            if page is not None and page.text:
                text = clean(page.text, max_chars)
                repo.put_article(conn, url, text, page.source, at=now)
                out[story_id] = ArticleText(story_id, url, text, page.source)
                continue
            if page is not None and page.error:
                trace.emit(
                    "enrich",
                    "decision",
                    decision="page_error",
                    story=story_id,
                    url=url,
                    code=page.error,
                )
            extracted = local.fetch_text(http, url, max_chars=max_chars) if use_local else None
            if extracted:
                extracted = clean(extracted, max_chars)
                repo.put_article(conn, url, extracted, "local", at=now)
                out[story_id] = ArticleText(story_id, url, extracted, "local")

    for story_id in story_ids:
        if story_id not in out:
            out[story_id] = ArticleText(story_id, None, feed_text(conn, story_id), "feed")
        trace.emit(
            "enrich",
            "decision",
            decision="article_text",
            story=story_id,
            source=out[story_id].source,
            chars=len(out[story_id].text),
        )
    return out

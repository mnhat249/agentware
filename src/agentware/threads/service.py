"""Thread, author-following and neighbour logic behind the Threads screen (F12-F15).

* :class:`ThreadService` works on the local database only (it is used by the UI bridge).
* :func:`refresh_links` is the one networked step: it fetches references and citations from
  Semantic Scholar for papers in threads, a few per run, through the scholar layer.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from agentware.scholar.graph import GraphClient
from agentware.scholar.models import clamp, normalize_arxiv_id
from agentware.scholar.semantic import ScholarUnavailable
from agentware.store import threads as store
from agentware.threads.match import build_query, rank_stories

WINDOW_DAYS = 30
MAX_TIMELINE = 50
MAX_KEYWORDS = 8
MAX_THREADS = 20
LINKS_PER_RUN = 6  # papers whose citation links are fetched per agent run
_ARXIV_IN_TEXT = re.compile(r"\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7}")


class ThreadError(ValueError):
    """A reader-facing problem (shown as text in the UI)."""


def parse_paper_ref(text: str) -> str | None:
    """An arXiv id from an id or a link (``arxiv.org/abs/2401.01234v2``, ``.../pdf/...``)."""
    value = text.strip()
    direct = normalize_arxiv_id(value)
    if direct:
        return direct
    if "arxiv.org/" in value.lower():
        match = _ARXIV_IN_TEXT.search(value)
        return normalize_arxiv_id(match.group(0)) if match else None
    return None


class ThreadService:
    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], datetime]) -> None:
        self._conn = conn
        self._clock = clock

    # --- threads ----------------------------------------------------------------------

    def create(self, name: str, keywords: list[str], seeds: list[str]) -> int:
        title = clamp(name, 80)
        if not title:
            raise ThreadError("Give the thread a name.")
        if len(store.list_threads(self._conn)) >= MAX_THREADS:
            raise ThreadError("That is a lot of threads - remove one first.")
        words = [k for k in (clamp(k, 40) for k in keywords) if k][:MAX_KEYWORDS]
        ids: list[str] = []
        for ref in seeds:
            arxiv_id = parse_paper_ref(ref)
            if arxiv_id is None:
                raise ThreadError(f"'{ref[:40]}' is not an arXiv id or link.")
            ids.append(arxiv_id)
        now = self._clock()
        thread_id = store.create_thread(self._conn, title, words, now)
        for arxiv_id in ids:
            store.add_paper(self._conn, thread_id, arxiv_id, seed=True, now=now)
        return thread_id

    def add_paper(self, thread_id: int, ref: str, *, seed: bool = False) -> str:
        if store.get_thread(self._conn, thread_id) is None:
            raise ThreadError("That thread no longer exists.")
        arxiv_id = parse_paper_ref(ref)
        if arxiv_id is None:
            raise ThreadError("That is not an arXiv id or link.")
        store.add_paper(self._conn, thread_id, arxiv_id, seed=seed, now=self._clock())
        return arxiv_id

    def summary(self) -> list[dict[str, Any]]:
        """Every thread with how many stories are new since the reader last looked."""
        out = []
        for t in store.list_threads(self._conn):
            matched = self._matches(t)
            since = t.seen_at or t.created_at
            out.append(
                {
                    "id": t.id,
                    "name": t.name,
                    "keywords": t.keywords,
                    "papers": len(store.thread_papers(self._conn, t.id)),
                    "new": sum(1 for s, _ in matched if _first_seen(s) > since),
                    "total": len(matched),
                }
            )
        return out

    def open(self, thread_id: int, *, mark_seen: bool = True) -> dict[str, Any] | None:
        t = store.get_thread(self._conn, thread_id)
        if t is None:
            return None
        since = t.seen_at or t.created_at
        matched = self._matches(t)[:MAX_TIMELINE]
        view = {
            "id": t.id,
            "name": t.name,
            "keywords": t.keywords,
            "papers": store.thread_papers(self._conn, t.id),
            "timeline": [
                {
                    "id": s["id"],
                    "title": s["title_en"] or s["title"],
                    "first_seen_at": s["first_seen_at"],
                    "is_new": _first_seen(s) > since,
                }
                for s, _ in matched
            ],
            "scoops": store.scoop_candidates(self._conn, t.id),
        }
        if mark_seen:
            store.mark_seen(self._conn, t.id, self._clock())
        return view

    def delete(self, thread_id: int) -> None:
        store.delete_thread(self._conn, thread_id)

    def _matches(self, t: store.Thread) -> list[tuple[dict[str, Any], float]]:
        papers = store.thread_papers(self._conn, t.id)
        query = build_query(
            t.keywords, [f"{p['title']} {p['abstract']}" for p in papers if p["seed"]]
        )
        stories = store.candidate_stories(self._conn, self._clock() - timedelta(days=WINDOW_DAYS))
        own = {p["story_id"] for p in papers if p["story_id"]}
        return rank_stories(query, stories, exclude=own)

    # --- authors and neighbours --------------------------------------------------------

    def set_following(self, author_id: str, name: str, follow: bool) -> None:
        if follow:
            store.follow_author(self._conn, author_id, clamp(name, 200) or author_id, self._clock())
        else:
            store.unfollow_author(self._conn, author_id)

    def followed(self) -> dict[str, Any]:
        return {
            "authors": store.followed_authors(self._conn),
            "papers": store.papers_by_followed_authors(self._conn),
        }

    def neighbors(self, arxiv_id: str) -> dict[str, Any]:
        return {
            "earlier": store.links_for(self._conn, arxiv_id, "references"),
            "later": store.links_for(self._conn, arxiv_id, "citations"),
            "authors": store.authors_of(self._conn, arxiv_id),
        }


def _first_seen(story: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(str(story["first_seen_at"]))


@dataclass
class LinksResult:
    papers: int = 0
    problems: list[str] = field(default_factory=list)


def refresh_links(
    conn: sqlite3.Connection, graph: GraphClient, now: datetime, *, limit: int = LINKS_PER_RUN
) -> LinksResult:
    """Fetch references and citations of thread papers that have none yet (or a week-old
    copy). Stops at the first API problem; the rest is tried on the next run."""
    result = LinksResult()
    for arxiv_id in store.papers_needing_links(conn, now, limit=limit):
        try:
            refs = graph.references(arxiv_id)
            cites = graph.citations(arxiv_id)
        except ScholarUnavailable as exc:
            result.problems.append(str(exc))
            break
        store.save_links(conn, arxiv_id, "references", refs, now)
        store.save_links(conn, arxiv_id, "citations", cites, now)
        store.mark_links_fetched(conn, arxiv_id, now)
        result.papers += 1
    return result

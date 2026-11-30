"""Fill ``paper_meta`` for the arXiv papers the agent has collected.

One call to :meth:`ScholarService.sync` per run: it asks Semantic Scholar for a batch, then
Hugging Face for the code, model and dataset links of papers HF lists. A failing API never
fails the run; it is reported in :class:`SyncResult` and tried again on the next run.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from contextlib import closing, nullcontext
from dataclasses import dataclass, field
from datetime import datetime

from agentware.keys import get_key
from agentware.scholar.huggingface import HuggingFaceClient
from agentware.scholar.limiter import RateLimiter
from agentware.scholar.models import PaperMeta
from agentware.scholar.semantic import ScholarUnavailable, SemanticScholarClient
from agentware.store import connect, papers
from agentware.timeutil import utcnow
from agentware.tools.http import HttpGateway

S2_KEY_NAME = "SEMANTIC_SCHOLAR_API_KEY"
S2_GAP_S = 1.0  # Semantic Scholar: at most one request per second
HF_GAP_S = 0.5
DEFAULT_LIMIT = 30  # papers per run; a new paper costs up to 3 Hugging Face calls


@dataclass
class SyncResult:
    found: int = 0
    missing: int = 0
    hf_linked: int = 0
    problems: list[str] = field(default_factory=list)


class ScholarService:
    def __init__(
        self,
        http: HttpGateway,
        *,
        conn: sqlite3.Connection | None = None,
        api_key: str | None = None,
        clock: Callable[[], datetime] = utcnow,
        s2_limiter: RateLimiter | None = None,
        hf_limiter: RateLimiter | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        nap = sleep or time.sleep
        self._s2 = SemanticScholarClient(
            http,
            s2_limiter or RateLimiter(S2_GAP_S, sleep=nap),
            api_key=api_key if api_key is not None else get_key(S2_KEY_NAME),
        )
        self._hf = HuggingFaceClient(http, hf_limiter or RateLimiter(HF_GAP_S, sleep=nap))
        self._conn = conn  # the run's own connection; None = open (and close) one per sync
        self._clock = clock

    def sync(self, *, limit: int = DEFAULT_LIMIT) -> SyncResult:
        result = SyncResult()
        now = self._clock()
        with nullcontext(self._conn) if self._conn is not None else closing(connect()) as conn:
            todo = papers.papers_to_sync(conn, now, limit=limit)
            if not todo:
                return result
            story_of = dict(todo)
            try:
                found = self._s2.fetch([i for i, _ in todo])
            except ScholarUnavailable as exc:
                result.problems.append(str(exc))
                return result  # nothing cached: the same papers are retried next run
            for arxiv_id, meta in found.items():
                if meta is None:
                    papers.mark_not_found(conn, arxiv_id, story_of[arxiv_id], now)
                    result.missing += 1
                    continue
                meta.story_id = story_of[arxiv_id]
                if (known := papers.get_paper(conn, arxiv_id)) is None or not known.title:
                    self._add_links(meta, result)  # links are fetched once per paper
                papers.upsert_paper(conn, meta, now)
                result.found += 1
        return result

    def _add_links(self, meta: PaperMeta, result: SyncResult) -> None:
        """Code / model / dataset links. Already-known links are not asked for again."""
        if meta.code_url is None:
            meta.code_url = self._hf.code_url(meta.arxiv_id)
        meta.models = self._hf.models(meta.arxiv_id)
        meta.datasets = self._hf.datasets(meta.arxiv_id)
        if meta.code_url or meta.models or meta.datasets:
            result.hf_linked += 1

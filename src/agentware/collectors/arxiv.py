"""arXiv: the newest papers in the configured categories, from the official API.

* One request per fetch (``cat:a OR cat:b``, newest submissions first). arXiv's terms allow
  at most one request every three seconds on a single connection; sources are collected one
  after another and the gateway never retries this host sooner than that.
* Links go to the abstract page, as arXiv asks. A new version of a paper (v2, v3...) keeps
  the same identity, and the entity key merges it with the Hugging Face Daily Papers entry.
* Only the metadata and abstract are read; no PDF is downloaded.
"""

from __future__ import annotations

import re

import feedparser

from agentware.collectors.base import (
    CollectContext,
    CollectorError,
    clean_text,
    parse_dt,
    too_old,
)
from agentware.models import RawItem
from agentware.tools.http import NotModified

API_URL = "https://export.arxiv.org/api/query"
DEFAULT_CATEGORIES = ("cs.AI", "cs.CL", "cs.CV", "cs.LG")
DEFAULT_MAX_RESULTS = 100
MAX_RESULTS_LIMIT = 200
MAX_AUTHORS = 3

# cs.LG, stat.ML, eess.AS, math.OC, quant-ph, cond-mat.dis-nn
_CATEGORY = re.compile(r"[a-z]+(?:-[a-z]+)*(?:\.[A-Za-z]+(?:-[A-Za-z]+)*)?")
# New ids (2611.12345) and pre-2007 ids (cs/0112017), with an optional version suffix.
_ABS_ID = re.compile(
    r"arxiv\.org/abs/(?P<id>\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?$"
)


class ArxivCollector:
    kind = "arxiv"

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        cfg = ctx.config
        query = " OR ".join(f"cat:{c}" for c in _categories(ctx))
        response = ctx.http.get(
            API_URL,
            source=cfg.id,
            params={
                "search_query": query,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
                "start": 0,
                "max_results": _max_results(ctx),
            },
            conditional=False,
            retry_on_429=False,  # the registry pauses the source until arXiv's retry time
        )
        if isinstance(response, NotModified):
            ctx.unchanged = True
            return []
        feed = feedparser.parse(response.content)
        if not feed.entries:
            if feed.bozo or not feed.get("version"):
                raise CollectorError("arXiv did not return a valid Atom feed")
            return []
        first = feed.entries[0]
        if "/api/errors" in str(first.get("id") or ""):
            detail = clean_text(first.get("summary"), limit=200)
            raise CollectorError(f"arXiv API error: {detail}")

        items: list[RawItem] = []
        for entry in feed.entries:
            try:
                item = _to_item(ctx, entry)
            except Exception as exc:  # one malformed entry never fails the source
                ctx.skip("malformed entry", error=f"{type(exc).__name__}: {exc}")
                continue
            if item is not None:
                items.append(item)
        return items


def _to_item(ctx: CollectContext, entry: feedparser.FeedParserDict) -> RawItem | None:
    raw_id = str(entry.get("id") or "").strip()
    match = _ABS_ID.search(raw_id)
    title = clean_text(entry.get("title"), limit=300)
    if match is None or not title:
        ctx.skip("entry without arXiv id or title", item=raw_id or title[:80] or None)
        return None
    paper_id = match["id"]
    published = parse_dt(entry.get("published_parsed") or entry.get("updated_parsed"))
    if too_old(published, ctx.now, ctx.config.opt("max_age_days")):
        ctx.skip_quietly("older than max_age_days")
        return None
    return RawItem(
        source_id=ctx.config.id,
        external_id=paper_id,
        url=f"https://arxiv.org/abs/{paper_id}",
        entity_key=f"arxiv:{paper_id.lower()}",
        title=title,
        text=clean_text(entry.get("summary")),
        author=_authors(entry),
        published_at=published or ctx.now,
        date_is_estimated=published is None,
        fetched_at=ctx.now,
        source_tags=[str(t.get("term")) for t in entry.get("tags") or [] if t.get("term")],
    )


def _categories(ctx: CollectContext) -> list[str]:
    configured = ctx.config.opt("categories")
    if configured is None:
        return list(DEFAULT_CATEGORIES)
    values = configured if isinstance(configured, list) else [configured]
    valid: list[str] = []
    for value in values:
        if isinstance(value, str) and _CATEGORY.fullmatch(value.strip()):
            valid.append(value.strip())
        else:
            ctx.note(f"ignored invalid arXiv category {str(value)[:40]!r}")
    if not valid:
        raise CollectorError("No valid arXiv category configured")
    return valid


def _max_results(ctx: CollectContext) -> int:
    value = ctx.config.opt("max_results", DEFAULT_MAX_RESULTS)
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        ctx.note("ignored invalid arXiv max_results")
        return DEFAULT_MAX_RESULTS
    return min(value, MAX_RESULTS_LIMIT)


def _authors(entry: feedparser.FeedParserDict) -> str | None:
    names = [clean_text(a.get("name"), limit=80) for a in entry.get("authors") or []]
    names = [n for n in names if n]
    if not names:
        return None
    listed = ", ".join(names[:MAX_AUTHORS])
    return f"{listed} et al." if len(names) > MAX_AUTHORS else listed

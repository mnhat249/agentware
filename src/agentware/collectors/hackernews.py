"""Hacker News via the Algolia search API (title-only matching, recent stories)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from agentware.collectors.base import CollectContext, CollectorError, clean_text, parse_dt
from agentware.models import RawItem
from agentware.tools.http import NotModified

SEARCH_URL = "https://hn.algolia.com/api/v1/search_by_date"
ITEM_URL = "https://news.ycombinator.com/item?id={}"
KEPT_TAGS = frozenset({"show_hn", "ask_hn", "front_page"})


class HackerNewsCollector:
    kind = "hackernews"

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        cfg = ctx.config
        # Always look back the full window (not just since the last run) so points on
        # stories < 48 h old are re-scored.
        window = timedelta(hours=float(cfg.opt("window_hours", 48)))
        after = int((ctx.now - window).timestamp())
        min_points = int(cfg.opt("min_points", 20))
        items: dict[str, RawItem] = {}
        for term in cfg.opt("terms", []):
            response = ctx.http.get(
                SEARCH_URL,
                source=cfg.id,
                conditional=False,
                params={
                    "tags": "story",
                    "query": str(term),
                    "restrictSearchableAttributes": "title",
                    "numericFilters": f"points>{min_points},created_at_i>{after}",
                    "hitsPerPage": int(cfg.opt("hits_per_page", 50)),
                },
            )
            if isinstance(response, NotModified):
                continue
            try:
                hits = response.json()["hits"]
            except (ValueError, KeyError, TypeError) as exc:
                raise CollectorError("Hacker News search returned unexpected JSON") from exc
            for hit in hits if isinstance(hits, list) else []:
                try:
                    item = self._to_item(ctx, hit)
                except Exception as exc:  # one malformed hit never fails the source
                    ctx.skip("malformed hit", error=f"{type(exc).__name__}: {exc}")
                    continue
                if item is not None and item.external_id not in items:
                    items[item.external_id] = item
        return list(items.values())

    def _to_item(self, ctx: CollectContext, hit: Any) -> RawItem | None:
        if not isinstance(hit, dict) or not hit.get("objectID") or not hit.get("title"):
            ctx.skip("malformed hit")
            return None
        object_id = str(hit["objectID"])
        hn_url = ITEM_URL.format(object_id)
        link = str(hit.get("url") or "").strip()
        published = parse_dt(hit.get("created_at_i")) or parse_dt(hit.get("created_at"))
        tags = [str(t) for t in hit.get("_tags") or [] if str(t) in KEPT_TAGS]
        return RawItem(
            source_id=ctx.config.id,
            external_id=object_id,
            # A linked story keeps the original link (e.g. the GitHub repo) as its URL and
            # the HN thread as a second link; Ask HN posts link to the thread.
            url=link or hn_url,
            discussion_url=hn_url if link else None,
            title=clean_text(str(hit["title"]), limit=300),
            text=clean_text(hit.get("story_text")),
            author=hit.get("author"),
            published_at=published or ctx.now,
            date_is_estimated=published is None,
            metric_name="points",
            metric_value=float(hit.get("points") or 0),
            fetched_at=ctx.now,
            source_tags=tags,
        )

"""RSS/Atom: AI lab blogs and user-added feeds.

* Invalid XML still yields whatever entries feedparser recovers (flagged in status).
* Entries without a date use the fetch time and are flagged ``date_is_estimated``.
* A feed whose newest entry is older than ``stale_after_days`` is flagged stale.
* ``title_prefix`` keeps only matching titles (AINews issues inside the Latent Space feed).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import feedparser

from agentware.collectors.base import (
    CollectContext,
    CollectorError,
    clean_text,
    parse_dt,
    stable_id,
    too_old,
)
from agentware.models import RawItem
from agentware.tools.http import HttpResponse, NotModified


class RssCollector:
    kind = "rss"

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        cfg = ctx.config
        url = str(cfg.opt("url"))
        response = ctx.http.get(url, source=cfg.id)
        if isinstance(response, NotModified):
            ctx.unchanged = True
            return []
        if response.moved_to:
            ctx.note(f"moved to {response.moved_to}")
        feed = feedparser.parse(response.content, response_headers=_headers(response))
        broken = _is_broken(feed)
        if not feed.entries:
            if broken:
                raise CollectorError("Not a valid RSS/Atom feed")
            return []
        if broken:
            ctx.note("feed has XML errors; read what was possible")

        prefix = cfg.opt("title_prefix")
        newest: datetime | None = None
        items: list[RawItem] = []
        for entry in feed.entries:
            try:
                title = clean_text(entry.get("title"), limit=300)
                link = str(entry.get("link") or "").strip()
                if not title or not link:
                    ctx.skip("entry without title or link", item=link or title or None)
                    continue
                published = parse_dt(entry.get("published_parsed") or entry.get("updated_parsed"))
                if published is not None and (newest is None or published > newest):
                    newest = published
                if prefix and not title.startswith(str(prefix)):
                    ctx.skip("title does not start with prefix", item=title[:80], prefix=prefix)
                    continue
                if too_old(published, ctx.now, cfg.opt("max_age_days")):
                    ctx.skip_quietly("older than max_age_days")
                    continue
                items.append(
                    RawItem(
                        source_id=cfg.id,
                        external_id=str(entry.get("id") or link or stable_id(cfg.id, title)),
                        url=link,
                        title=title,
                        text=clean_text(_body(entry)),
                        author=entry.get("author"),
                        published_at=published or ctx.now,
                        date_is_estimated=published is None,
                        fetched_at=ctx.now,
                        source_tags=[
                            str(t.get("term")) for t in entry.get("tags") or [] if t.get("term")
                        ],
                    )
                )
            except Exception as exc:  # one malformed entry never fails the source
                ctx.skip("malformed entry", error=f"{type(exc).__name__}: {exc}")

        stale_days = cfg.opt("stale_after_days")
        if stale_days and newest is not None and newest < ctx.now - timedelta(days=stale_days):
            ctx.note(f"Feed has not changed in {int(stale_days)} days (stale)")
        return items


def _is_broken(feed: feedparser.FeedParserDict) -> bool:
    """True for real XML problems; a wrong Content-Type (Mistral sends text/plain) or an
    encoding override is harmless when the XML itself parsed."""
    if not feed.bozo:
        return False
    harmless = (feedparser.NonXMLContentType, feedparser.CharacterEncodingOverride)
    return not isinstance(feed.get("bozo_exception"), harmless)


def _body(entry: feedparser.FeedParserDict) -> str:
    content = entry.get("content")
    if content and isinstance(content, list) and content[0].get("value"):
        return str(content[0]["value"])
    return str(entry.get("summary") or "")


def _headers(response: HttpResponse) -> dict[str, str]:
    content_type = response.headers.get("content-type")
    return {"content-type": content_type} if content_type else {}

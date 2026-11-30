"""Bluesky: recent posts (no replies, no reposts) from a list of handles, no login."""

from __future__ import annotations

from typing import Any

from agentware.collectors.base import (
    CollectContext,
    CollectorError,
    clean_text,
    first_line,
    parse_dt,
    too_old,
)
from agentware.models import RawItem
from agentware.tools.http import NotModified

FEED_URL = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"


def post_url(handle: str, uri: str) -> str:
    """``at://did/app.bsky.feed.post/<rkey>`` → ``https://bsky.app/profile/<handle>/post/<rkey>``."""
    return f"https://bsky.app/profile/{handle}/post/{uri.rsplit('/', 1)[-1]}"


class BlueskyCollector:
    kind = "bluesky"

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        handle = str(ctx.config.opt("handle"))
        response = ctx.http.get(
            FEED_URL,
            source=ctx.config.id,
            conditional=False,
            params={
                "actor": handle,
                "filter": "posts_no_replies",
                "limit": int(ctx.config.opt("limit", 30)),
            },
        )
        if isinstance(response, NotModified):
            ctx.unchanged = True
            return []
        try:
            feed = response.json()["feed"]
        except (ValueError, KeyError, TypeError) as exc:
            raise CollectorError("Bluesky returned unexpected JSON") from exc
        items: list[RawItem] = []
        if not isinstance(feed, list):
            raise CollectorError("Bluesky returned unexpected JSON")
        for entry in feed:
            try:
                item = self._to_item(ctx, handle, entry)
            except Exception as exc:  # one malformed post never fails the source
                ctx.skip("malformed feed entry", error=f"{type(exc).__name__}: {exc}")
                continue
            if item is not None:
                items.append(item)
        return items

    def _to_item(self, ctx: CollectContext, handle: str, entry: Any) -> RawItem | None:
        if not isinstance(entry, dict) or not isinstance(entry.get("post"), dict):
            ctx.skip("malformed feed entry")
            return None
        post = entry["post"]
        uri = str(post.get("uri") or "")
        if entry.get("reason"):  # reposts carry a "reason" (reasonRepost / reasonPin)
            reason_type = str(entry["reason"].get("$type", ""))
            if "Repost" in reason_type:
                ctx.skip("repost", item=uri or None)
                return None
        author = post.get("author") or {}
        if author.get("handle") and author["handle"] != handle:
            ctx.skip("post by another account", item=uri or None)
            return None
        record = post.get("record") or {}
        if not uri:
            ctx.skip("post without uri")
            return None
        text = clean_text(record.get("text"))
        published = parse_dt(record.get("createdAt") or post.get("indexedAt"))
        if too_old(published, ctx.now, ctx.config.opt("max_age_days")):
            ctx.skip_quietly("older than max_age_days")
            return None
        own_url = post_url(handle, uri)
        external = _external_embed(post)
        # Title = first line of the raw post (clean_text collapses newlines).
        raw_first = first_line(str(record.get("text") or ""))
        title = clean_text(raw_first, limit=120) or (
            clean_text(external.get("title"), limit=120) if external else ""
        )
        if not title:
            ctx.skip("post without text", item=uri)
            return None
        link = str(external.get("uri") or "") if external else ""
        if external and external.get("title"):
            text = f"{text} · Link: {clean_text(external['title'], limit=200)}"
        likes = float(post.get("likeCount") or 0) + float(post.get("repostCount") or 0)
        return RawItem(
            source_id=ctx.config.id,
            external_id=uri,
            # A post sharing a link points at that link; the post itself is the second link.
            url=link or own_url,
            discussion_url=own_url if link else None,
            title=title,
            text=text,
            author=handle,
            published_at=published or ctx.now,
            date_is_estimated=published is None,
            metric_name="likes_reposts",
            metric_value=likes,
            fetched_at=ctx.now,
            source_tags=_hashtags(record),
        )


def _external_embed(post: dict[str, Any]) -> dict[str, Any] | None:
    embed = post.get("embed") or {}
    external = embed.get("external")
    if isinstance(external, dict) and external.get("uri"):
        return external
    media = embed.get("media") or {}  # recordWithMedia
    external = media.get("external") if isinstance(media, dict) else None
    return external if isinstance(external, dict) and external.get("uri") else None


def _hashtags(record: dict[str, Any]) -> list[str]:
    tags: list[str] = []
    for facet in record.get("facets") or []:
        for feature in facet.get("features") or []:
            if feature.get("$type") == "app.bsky.richtext.facet#tag" and feature.get("tag"):
                tags.append(str(feature["tag"]))
    return tags

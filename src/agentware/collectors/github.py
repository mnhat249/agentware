"""GitHub: new AI repos via the Search API, and releases via per-repo Atom feeds.

Star velocity is not a GitHub field: the registry stores a snapshot of ``stars`` for every
repo it sees, and ``store.repo.star_velocity`` turns two snapshots into stars gained.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

import feedparser

from agentware.collectors.base import (
    CollectContext,
    CollectorError,
    clean_text,
    parse_dt,
    too_old,
)
from agentware.models import RawItem
from agentware.tools.http import HttpStatusError, NotModified, RateLimitedError

SEARCH_URL = "https://api.github.com/search/repositories"
API_HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
_PRERELEASE = re.compile(r"(?:[-.]|(?<=\d))(rc|alpha|beta|pre|dev|nightly)\d*\b", re.IGNORECASE)


def _auth_headers(ctx: CollectContext) -> dict[str, str]:
    headers = dict(API_HEADERS)
    token = ctx.secrets.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _rate_limit_reset(exc: HttpStatusError, now: datetime) -> datetime | None:
    """GitHub signals a rate limit with 403/429 plus ``retry-after`` or remaining == 0."""
    if exc.status not in (403, 429):
        return None
    retry_after = exc.headers.get("retry-after", "").strip()
    if retry_after.isdigit():
        return now + timedelta(seconds=int(retry_after))
    if exc.headers.get("x-ratelimit-remaining") != "0":
        return None
    reset = exc.headers.get("x-ratelimit-reset", "")
    if reset.isdigit():
        return datetime.fromtimestamp(int(reset), UTC)
    return now + timedelta(minutes=1)


class GitHubSearchCollector:
    kind = "github_search"

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        cfg = ctx.config
        since = (ctx.now - timedelta(days=int(cfg.opt("created_within_days", 7)))).date()
        queries = [f"topic:{t} created:>{since}" for t in cfg.opt("topics", [])]
        queries += [f'"{k}" created:>{since}' for k in cfg.opt("keywords", [])]
        by_key: dict[str, RawItem] = {}
        for query in queries:
            try:
                response = ctx.http.get(
                    SEARCH_URL,
                    source=cfg.id,
                    conditional=False,  # search sends no validators
                    params={
                        "q": query,
                        "sort": "stars",
                        "order": "desc",
                        "per_page": int(cfg.opt("per_page", 50)),
                    },
                    headers=_auth_headers(ctx),
                    retry_on_429=False,  # our own rate-limit handling below runs at once
                )
            except (HttpStatusError, RateLimitedError) as exc:
                if isinstance(exc, RateLimitedError):
                    reset = exc.retry_at or ctx.now + timedelta(minutes=1)
                else:
                    maybe_reset = _rate_limit_reset(exc, ctx.now)
                    if maybe_reset is None:
                        raise
                    reset = maybe_reset
                # Stop this run's GitHub calls; keep what we already have.
                if not by_key:
                    raise RateLimitedError(
                        url=exc.url, retry_at=reset, headers=exc.headers
                    ) from exc
                ctx.note(f"Rate limited, resets at {reset.astimezone().strftime('%H:%M')}")
                break
            if isinstance(response, NotModified):
                continue
            try:
                payload = response.json()
                repos = payload["items"]
            except (ValueError, KeyError, TypeError) as exc:
                raise CollectorError("GitHub search returned unexpected JSON") from exc
            if payload.get("incomplete_results"):
                ctx.note("GitHub search returned incomplete results")
            for repo_data in repos:
                item = self._to_item(ctx, repo_data)
                if item is None:
                    continue
                assert item.entity_key is not None
                if item.entity_key in by_key:
                    known = by_key[item.entity_key]
                    known.source_tags = list(dict.fromkeys(known.source_tags + item.source_tags))
                else:
                    by_key[item.entity_key] = item
        return list(by_key.values())

    def _to_item(self, ctx: CollectContext, data: Any) -> RawItem | None:
        try:
            full_name = str(data["full_name"])
            url = str(data["html_url"])
            stars = float(data.get("stargazers_count") or 0)
        except (KeyError, TypeError, ValueError):
            ctx.skip("malformed repository entry")
            return None
        if data.get("fork"):
            ctx.skip("fork", item=full_name)
            return None
        if data.get("archived"):
            ctx.skip("archived", item=full_name)
            return None
        description = clean_text(data.get("description"), limit=300)
        title = f"{full_name}: {description}" if description else full_name
        topics = [str(t) for t in data.get("topics") or []]
        language = data.get("language")
        text_parts = [description, f"Language: {language}" if language else ""]
        if topics:
            text_parts.append("Topics: " + ", ".join(topics))
        pushed = parse_dt(data.get("pushed_at"))
        if pushed is not None:
            text_parts.append(f"Last push: {pushed.date().isoformat()}")
        owner = data.get("owner") or {}
        return RawItem(
            source_id=ctx.config.id,
            external_id=full_name.lower(),
            url=url,
            entity_key=f"gh:{full_name.lower()}",
            title=title[:300],
            text=" · ".join(p for p in text_parts if p),
            author=owner.get("login") if isinstance(owner, dict) else None,
            published_at=parse_dt(data.get("created_at")),
            metric_name="stars",
            metric_value=stars,
            fetched_at=ctx.now,
            source_tags=topics,
        )


class GitHubReleasesCollector:
    kind = "github_releases"

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        repo_name = str(ctx.config.opt("repo"))
        url = f"https://github.com/{repo_name}/releases.atom"
        response = ctx.http.get(url, source=ctx.config.id)
        if isinstance(response, NotModified):
            ctx.unchanged = True
            return []
        feed = feedparser.parse(response.content)
        if feed.bozo and not feed.entries:
            raise CollectorError(f"{repo_name} releases feed is not valid Atom")
        items: list[RawItem] = []
        for entry in feed.entries:
            entry_id = str(entry.get("id") or entry.get("link") or "")
            link = str(entry.get("link") or "")
            tag = link.rsplit("/", 1)[-1] if link else entry_id.rsplit("/", 1)[-1]
            if not entry_id or not link:
                ctx.skip("release without id or link", item=entry_id or None)
                continue
            if _PRERELEASE.search(tag):
                ctx.skip("pre-release", item=tag)
                continue
            published = parse_dt(entry.get("updated_parsed") or entry.get("published_parsed"))
            if too_old(published, ctx.now, ctx.config.opt("max_age_days")):
                ctx.skip_quietly("older than max_age_days")
                continue
            content = entry.get("content") or [{}]
            body = clean_text(content[0].get("value") or entry.get("summary"))
            items.append(
                RawItem(
                    source_id=ctx.config.id,
                    external_id=entry_id,
                    url=link,
                    title=f"{repo_name} {entry.get('title') or tag}"[:300],
                    text=body,
                    author=entry.get("author"),
                    published_at=published or ctx.now,
                    date_is_estimated=published is None,
                    fetched_at=ctx.now,
                    source_tags=["release"],
                )
            )
        return items

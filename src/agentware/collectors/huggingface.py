"""Hugging Face: Daily Papers (today and yesterday) and trending models.

Both endpoints are undocumented but live-tested; a shape change raises a clear
``CollectorError`` so the source pauses on its own instead of yielding junk.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from agentware.collectors.base import CollectContext, CollectorError, clean_text, parse_dt
from agentware.models import RawItem
from agentware.tools.http import NotModified

PAPERS_URL = "https://huggingface.co/api/daily_papers"
MODELS_URL = "https://huggingface.co/api/models"


def _headers(ctx: CollectContext) -> dict[str, str]:
    token = ctx.secrets.get("HF_TOKEN", "").strip()
    return {"Authorization": f"Bearer {token}"} if token else {}


def _json_list(response: Any, what: str) -> list[Any]:
    try:
        data = response.json()
    except ValueError as exc:
        raise CollectorError(f"Hugging Face {what} returned invalid JSON") from exc
    if not isinstance(data, list):
        raise CollectorError(f"Hugging Face {what} returned an unexpected shape")
    return data


class HFPapersCollector:
    kind = "hf_papers"

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        items: dict[str, RawItem] = {}
        for day in (ctx.now.date(), (ctx.now - timedelta(days=1)).date()):
            response = ctx.http.get(
                PAPERS_URL,
                source=ctx.config.id,
                params={"date": day.isoformat(), "limit": 100},
                headers=_headers(ctx),
            )
            if isinstance(response, NotModified):
                continue
            for entry in _json_list(response, "daily papers"):
                try:
                    item = self._to_item(ctx, entry)
                except Exception as exc:  # one malformed paper never fails the source
                    ctx.skip("malformed paper entry", error=f"{type(exc).__name__}: {exc}")
                    continue
                if item is not None and item.external_id not in items:
                    items[item.external_id] = item
        return list(items.values())

    def _to_item(self, ctx: CollectContext, entry: Any) -> RawItem | None:
        paper = entry.get("paper") if isinstance(entry, dict) else None
        if not isinstance(paper, dict) or not paper.get("id") or not paper.get("title"):
            ctx.skip("malformed paper entry")
            return None
        paper_id = str(paper["id"])
        authors = [
            str(a.get("name"))
            for a in paper.get("authors") or []
            if isinstance(a, dict) and a.get("name")
        ]
        author = ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")
        published = parse_dt(paper.get("publishedAt") or entry.get("publishedAt"))
        return RawItem(
            source_id=ctx.config.id,
            external_id=paper_id,
            url=f"https://huggingface.co/papers/{paper_id}",
            entity_key=f"arxiv:{paper_id}",
            title=clean_text(str(paper["title"]), limit=300),
            text=clean_text(paper.get("ai_summary") or paper.get("summary")),
            author=author or None,
            published_at=published or ctx.now,
            date_is_estimated=published is None,
            metric_name="upvotes",
            metric_value=float(paper.get("upvotes") or 0),
            fetched_at=ctx.now,
            source_tags=[str(k) for k in paper.get("ai_keywords") or []],
        )


class HFModelsCollector:
    kind = "hf_models"

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        response = ctx.http.get(
            MODELS_URL,
            source=ctx.config.id,
            params={"sort": "trendingScore", "limit": int(ctx.config.opt("limit", 30))},
            headers=_headers(ctx),
        )
        if isinstance(response, NotModified):
            return []
        items: list[RawItem] = []
        for entry in _json_list(response, "models"):
            try:
                item = self._to_item(ctx, entry)
            except Exception as exc:  # one malformed model never fails the source
                ctx.skip("malformed model entry", error=f"{type(exc).__name__}: {exc}")
                continue
            if item is not None:
                items.append(item)
        return items

    def _to_item(self, ctx: CollectContext, entry: Any) -> RawItem | None:
        if not isinstance(entry, dict) or not entry.get("id"):
            ctx.skip("malformed model entry")
            return None
        model_id = str(entry["id"])
        if entry.get("private"):
            ctx.skip("private model", item=model_id)
            return None
        pipeline = entry.get("pipeline_tag")
        tags = [str(t) for t in entry.get("tags") or []]
        # Tags are copied as-is; they include "base_model:..." entries that S03 uses to merge
        # quantized re-uploads (GGUF etc.) into their base model's story.
        source_tags = ([str(pipeline)] if pipeline else []) + tags
        parts = [
            f"Task: {pipeline}" if pipeline else "",
            f"Library: {entry['library_name']}" if entry.get("library_name") else "",
            f"Downloads: {entry['downloads']}" if entry.get("downloads") is not None else "",
            f"Trending score: {entry['trendingScore']}"
            if entry.get("trendingScore") is not None
            else "",
        ]
        published = parse_dt(entry.get("createdAt"))
        return RawItem(
            source_id=ctx.config.id,
            external_id=model_id,
            url=f"https://huggingface.co/{model_id}",
            entity_key=f"hf:model:{model_id.lower()}",
            title=model_id,
            text=" · ".join(p for p in parts if p),
            author=model_id.split("/", 1)[0] if "/" in model_id else None,
            published_at=published or ctx.now,
            date_is_estimated=published is None,
            metric_name="likes",
            metric_value=float(entry.get("likes") or 0),
            fetched_at=ctx.now,
            source_tags=source_tags,
        )

"""Pipeline glue (S03 T05): raw items → ranked stories, every decision traced.

Order per item: canonicalize → tombstone check → junk rules / allowlist / popularity gate
(probation) → dedupe → (per touched story) display title + fields → rank all recent stories.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from agentware.config import Settings
from agentware.models import DropReason, RawItem, Story
from agentware.pipeline import fields as fields_mod
from agentware.pipeline.canonical import canonical_url, entity_key
from agentware.pipeline.dedupe import Deduper
from agentware.pipeline.embed import Embedder
from agentware.pipeline.filter import JunkFilter, Relevance, Velocity, Verdict
from agentware.pipeline.rank import Ranked, rank_stories
from agentware.store import repo, retention
from agentware.trace.writer import TraceSink

# Which source gives a cluster its display title (higher wins).
AUTHORITY = {
    "rss": 5,
    "arxiv": 4,
    "hf_papers": 4,
    "hf_models": 4,
    "github_search": 3,
    "github_releases": 3,
    "hackernews": 2,
    "bluesky": 1,
}

# Drops that are never re-judged: re-fetching the item must not re-count or re-trace it.
# LOW_POPULARITY is not final (probation can promote it).
FINAL_DROPS = frozenset(set(DropReason) - {DropReason.LOW_POPULARITY})


@dataclass
class PipelineResult:
    processed: int = 0
    drops: Counter[str] = field(default_factory=Counter)
    probation: int = 0
    promoted: int = 0
    merges: Counter[str] = field(default_factory=Counter)
    created: list[int] = field(default_factory=list)
    updated: list[int] = field(default_factory=list)
    ambiguous_story_ids: set[int] = field(default_factory=set)
    ranked: list[Ranked] = field(default_factory=list)
    stories_needing_summary: list[int] = field(default_factory=list)

    @property
    def dropped(self) -> int:
        return sum(self.drops.values())

    @property
    def merged(self) -> int:
        return sum(self.merges.values())


def _velocity(conn: sqlite3.Connection, now: datetime) -> Velocity:
    def velocity(item: RawItem) -> float | None:
        if not item.entity_key:
            return None
        v = repo.star_velocity(conn, item.entity_key, now=now)
        if v is None or v.span_hours <= 0:
            return None
        # Scale a longer span down to 24 h; never extrapolate a short span upwards.
        return v.gained * min(1.0, 24 / v.span_hours)

    return velocity


def process(
    items: list[RawItem],
    *,
    conn: sqlite3.Connection,
    trace: TraceSink,
    now: datetime,
    settings: Settings,
    embedder: Embedder | None = None,
    junk: JunkFilter | None = None,
) -> PipelineResult:
    result = PipelineResult()
    kinds = repo.source_kinds(conn)
    junk = junk or JunkFilter()
    deduper = Deduper(conn, now=now, embedder=embedder)
    velocity = _velocity(conn, now)
    touched: set[int] = set()

    # Strong sources first, so they seed clusters others attach to.
    ordered = sorted(items, key=lambda i: -AUTHORITY.get(kinds.get(i.source_id, ""), 0))
    for item in ordered:
        if item.id is None:
            raise ValueError("pipeline items must be stored first (registry sets item.id)")
        result.processed += 1
        kind = kinds.get(item.source_id, "")
        # Collectors hand over fresh items (no disposition): the pipeline's own state lives
        # in the store, so take drop_reason / probation_until from the stored row.
        _load_disposition(conn, item)
        if item.drop_reason in FINAL_DROPS:
            continue  # decided on an earlier run; not a new decision
        was_on_probation = item.drop_reason is DropReason.LOW_POPULARITY
        _canonicalize(conn, item)

        fingerprints = retention.item_fingerprints(item.entity_key, item.canonical_url)
        if any(repo.is_tombstoned(conn, fp) for fp in fingerprints):
            _drop(conn, trace, item, result, DropReason.TOMBSTONED, None)
            continue

        existing = repo.story_id_for_item(conn, item.id)
        if existing is not None:  # seen before: refresh, metrics already updated on ingest
            rule = junk.junk(f"{item.title}\n{item.text[:300]}")
            if rule is not None:  # the rules changed since: take it out again
                repo.detach_item(conn, item.id)
                _drop(conn, trace, item, result, rule.reason, None, rule.pattern.pattern)
                touched.add(existing)
                continue
            repo.touch_story(conn, existing, at=now)
            result.updated.append(existing)
            touched.add(existing)
            continue

        exact = deduper.find_exact(item)
        if (
            was_on_probation
            and exact is None
            and item.probation_until is not None
            and item.probation_until <= now
        ):
            # Probation already ran out on an earlier fetch: stays dropped, not re-counted.
            # Corroborating a kept story (exact is not None) can still promote it below.
            continue
        verdict = junk.check(
            item, kind=kind, now=now, velocity=velocity, corroborates=exact is not None
        )
        if verdict.verdict is Verdict.DROP:
            assert verdict.reason is not None
            _drop(conn, trace, item, result, verdict.reason, verdict.probation_until, verdict.rule)
            continue
        if verdict.verdict is Verdict.PROBATION:
            if was_on_probation and verdict.probation_until == item.probation_until:
                continue  # still waiting on the same probation: nothing new to record
            repo.set_item_disposition(
                conn,
                item.id,
                drop_reason=DropReason.LOW_POPULARITY,
                probation_until=verdict.probation_until,
            )
            result.probation += 1
            trace.emit(
                "pipeline",
                "decision",
                decision="probation",
                item=item.id,
                source=item.source_id,
                metric=item.metric_value,
                until=verdict.probation_until,
            )
            continue
        if item.drop_reason is not None:
            repo.set_item_disposition(conn, item.id, drop_reason=None, probation_until=None)
        if verdict.verdict is Verdict.PROMOTED:
            result.promoted += 1
            trace.emit(
                "pipeline",
                "decision",
                decision="promoted_from_probation",
                item=item.id,
                source=item.source_id,
                metric=item.metric_value,
            )

        story_id = _cluster(conn, trace, deduper, item, now, result)
        touched.add(story_id)
        if verdict.relevance is Relevance.AMBIGUOUS and story_id in result.created:
            result.ambiguous_story_ids.add(story_id)

    for story_id in sorted(touched):
        _refresh_story(conn, story_id, kinds)

    result.ranked = rank_stories(conn, now=now, weights=settings.rank)
    order = {r.story_id: i for i, r in enumerate(result.ranked)}
    candidates = sorted(
        set(result.created) | set(result.updated), key=lambda sid: order.get(sid, 1 << 30)
    )
    result.stories_needing_summary = repo.story_ids_without_done_summary(conn, candidates)
    result.updated = sorted(set(result.updated) - set(result.created))
    trace.emit(
        "pipeline",
        "decision",
        decision="pipeline_summary",
        processed=result.processed,
        dropped=dict(result.drops),
        probation=result.probation,
        promoted=result.promoted,
        merged=dict(result.merges),
        new_stories=len(result.created),
        updated_stories=len(result.updated),
    )
    return result


def _load_disposition(conn: sqlite3.Connection, item: RawItem) -> None:
    assert item.id is not None
    stored = repo.get_raw_item(conn, item.id)
    if stored is not None:
        item.drop_reason = stored.drop_reason
        item.probation_until = stored.probation_until


def _canonicalize(conn: sqlite3.Connection, item: RawItem) -> None:
    assert item.id is not None
    canon = canonical_url(item.url)
    key = entity_key(item)
    if canon != item.canonical_url or key != item.entity_key:
        repo.set_item_keys(conn, item.id, canonical_url=canon, entity_key=key)
        item.canonical_url = canon
        item.entity_key = key


def _drop(
    conn: sqlite3.Connection,
    trace: TraceSink,
    item: RawItem,
    result: PipelineResult,
    reason: DropReason,
    probation_until: datetime | None,
    rule: str | None = None,
) -> None:
    assert item.id is not None
    repo.set_item_disposition(conn, item.id, drop_reason=reason, probation_until=probation_until)
    result.drops[reason.value] += 1
    trace.emit(
        "pipeline",
        "decision",
        decision="drop",
        reason=reason.value,
        rule=rule,
        item=item.id,
        source=item.source_id,
        title=item.title,
    )


def _cluster(
    conn: sqlite3.Connection,
    trace: TraceSink,
    deduper: Deduper,
    item: RawItem,
    now: datetime,
    result: PipelineResult,
) -> int:
    assert item.id is not None
    match = deduper.find(item)
    if match is not None:
        repo.attach_item_to_story(conn, match.story_id, item.id, seen_at=now)
        deduper.register(match.story_id, item, first_seen_at=now)
        if match.story_id not in result.created:
            result.updated.append(match.story_id)
        result.merges[match.layer] += 1
        trace.emit(
            "pipeline",
            "decision",
            decision="merge",
            layer=match.layer,
            score=match.score,
            item=item.id,
            story=match.story_id,
            source=item.source_id,
            title=item.title,
        )
        return match.story_id
    story_id = repo.create_story(conn, Story(title=item.title, first_seen_at=now, last_seen_at=now))
    repo.attach_item_to_story(conn, story_id, item.id, seen_at=now)
    deduper.register(story_id, item, first_seen_at=now)
    result.created.append(story_id)
    trace.emit(
        "pipeline",
        "decision",
        decision="new_story",
        item=item.id,
        story=story_id,
        source=item.source_id,
        title=item.title,
    )
    return story_id


def _refresh_story(conn: sqlite3.Connection, story_id: int, kinds: dict[str, str]) -> None:
    """Display title from the most authoritative source; fields from the whole cluster."""
    story = repo.get_story(conn, story_id)
    if story is None:
        return
    items = repo.list_story_items(conn, story_id)
    if not items:
        return
    best = max(items, key=lambda i: (AUTHORITY.get(kinds.get(i.source_id, ""), 0), -(i.id or 0)))
    new_fields, source = fields_mod.assign(
        items, current_source=story.fields_source, current_fields=story.fields
    )
    if best.title != story.title or new_fields != story.fields or source != story.fields_source:
        story.title = best.title
        story.fields = new_fields
        story.fields_source = source
        repo.update_story(conn, story)


# --- maintenance (daily retention, weekly backup) -------------------------------------


@dataclass
class MaintenanceResult:
    cleanup: retention.CleanupResult | None = None
    backup: Path | None = None


def maintenance(
    conn: sqlite3.Connection,
    *,
    trace: TraceSink,
    now: datetime,
    settings: Settings,
    backups_dir: Path,
) -> MaintenanceResult:
    """Housekeeping after a run. A failing job is traced as an ``error`` and retried next
    run (it is not marked done); it never fails the run that produced the digest."""
    out = MaintenanceResult()
    if retention.due(conn, "retention_last_run", now=now, every=timedelta(days=1)):
        try:
            cleanup = retention.cleanup(conn, now=now, retention_days=settings.retention_days)
            retention.mark_done(conn, "retention_last_run", now=now)
        except Exception as exc:
            _job_failed(trace, "cleanup", exc)
        else:
            out.cleanup = cleanup
            trace.emit(
                "retention",
                "decision",
                decision="cleanup",
                stories_deleted=cleanup.stories_deleted,
                items_deleted=cleanup.items_deleted,
                tombstones_added=cleanup.tombstones_added,
            )
    if retention.due(conn, "backup_last_run", now=now, every=timedelta(days=7)):
        try:
            backup = retention.backup(conn, backups_dir, now=now, keep=settings.backup_keep)
            retention.mark_done(conn, "backup_last_run", now=now)
        except Exception as exc:
            _job_failed(trace, "backup", exc)
        else:
            out.backup = backup
            trace.emit("retention", "decision", decision="backup", file=backup.name)
    return out


def _job_failed(trace: TraceSink, job: str, exc: Exception) -> None:
    trace.emit("retention", "error", job=job, error=type(exc).__name__, message=str(exc))

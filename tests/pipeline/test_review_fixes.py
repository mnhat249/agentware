"""Regression tests for the S03 review findings (F02)."""

from __future__ import annotations

import sqlite3
import sys
import types
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from agentware.config import Settings
from agentware.models import DropReason, RawItem, Story, StoryLabel
from agentware.pipeline import PipelineResult, embed, maintenance, process
from agentware.pipeline.dedupe import Deduper
from agentware.pipeline.filter import JunkFilter
from agentware.pipeline.rank import rank_stories
from agentware.store import repo, retention
from tests.conftest import FakeTrace
from tests.pipeline.conftest import NOW, make_item, register

TITLE = "New open source LLM agent framework for coding tasks"


def collected(conn: sqlite3.Connection, external_id: str, *, metric: float, at: Any) -> RawItem:
    """An item exactly as a collector hands it over: a fresh object with no disposition,
    upserted the way ``Registry._store`` does it, then passed on as-is."""
    item = make_item("hn", external_id, TITLE, metric_value=metric, now=at)
    assert item.drop_reason is None and item.probation_until is None
    item.id = repo.upsert_raw_item(conn, item)
    return item


@pytest.fixture
def hn(conn: sqlite3.Connection) -> sqlite3.Connection:
    register(conn, {"hn": "hackernews"})
    return conn


def run(
    conn: sqlite3.Connection, items: list[RawItem], trace: FakeTrace, now: Any
) -> PipelineResult:
    return process(items, conn=conn, trace=trace, now=now, settings=Settings())


def decisions(trace: FakeTrace, name: str) -> list[dict[str, Any]]:
    return [e for e in trace.events if e.get("decision") == name]


# --- 1. probation state comes from the store -------------------------------------------


def test_gated_item_later_popular_is_promoted_and_cleared(
    hn: sqlite3.Connection, fake_trace: FakeTrace
) -> None:
    first = run(hn, [collected(hn, "1", metric=10, at=NOW)], fake_trace, NOW)
    assert first.probation == 1 and first.created == []
    gated = repo.get_raw_item(hn, 1)
    assert gated is not None and gated.drop_reason is DropReason.LOW_POPULARITY

    later = NOW + timedelta(hours=6)
    fresh = collected(hn, "1", metric=40, at=later)
    result = run(hn, [fresh], fake_trace, later)

    assert result.promoted == 1 and len(result.created) == 1
    assert len(decisions(fake_trace, "promoted_from_probation")) == 1
    stored = repo.get_raw_item(hn, fresh.id or 0)
    assert stored is not None and stored.drop_reason is None and stored.probation_until is None
    assert repo.story_id_for_item(hn, fresh.id or 0) == result.created[0]


def test_probation_is_not_extended_and_expires(
    hn: sqlite3.Connection, fake_trace: FakeTrace
) -> None:
    run(hn, [collected(hn, "1", metric=10, at=NOW)], fake_trace, NOW)
    until = NOW + timedelta(hours=72)

    # Re-fetched while still low, inside the window: same deadline, nothing re-counted.
    mid = NOW + timedelta(hours=24)
    again = run(hn, [collected(hn, "1", metric=12, at=mid)], fake_trace, mid)
    assert again.probation == 0 and again.dropped == 0
    stored = repo.get_raw_item(hn, 1)
    assert stored is not None and stored.probation_until == until
    assert len(decisions(fake_trace, "probation")) == 1

    # Still low after 72 h: stays dropped, deadline unchanged, no story, not re-counted.
    drops_before = len(decisions(fake_trace, "drop"))
    for hours, metric in ((73, 15), (90, 16)):
        at = NOW + timedelta(hours=hours)
        expired = run(hn, [collected(hn, "1", metric=metric, at=at)], fake_trace, at)
        assert expired.drops == Counter() and expired.created == [] and expired.probation == 0
        stored = repo.get_raw_item(hn, 1)
        assert stored is not None
        assert stored.drop_reason is DropReason.LOW_POPULARITY and stored.probation_until == until
    assert len(decisions(fake_trace, "drop")) == drops_before

    # Popular after probation ended: still not let back in.
    late = NOW + timedelta(hours=100)
    final = run(hn, [collected(hn, "1", metric=500, at=late)], fake_trace, late)
    assert final.created == [] and final.promoted == 0
    assert repo.get_raw_item(hn, 1).probation_until == until  # type: ignore[union-attr]


def test_expired_probation_can_still_corroborate(
    hn: sqlite3.Connection, fake_trace: FakeTrace
) -> None:
    register(hn, {"rss:lab": "rss"})
    url = "https://lab.example.ai/blog/agent-release"
    gated = make_item("hn", "9", TITLE, url, metric_value=3)
    gated.id = repo.upsert_raw_item(hn, gated)
    run(hn, [gated], fake_trace, NOW)

    later = NOW + timedelta(hours=100)  # long after the 72 h probation
    hn_again = make_item("hn", "9", TITLE, url, metric_value=3, now=later)
    hn_again.id = repo.upsert_raw_item(hn, hn_again)
    blog = make_item("rss:lab", "post", TITLE, url, now=later)
    blog.id = repo.upsert_raw_item(hn, blog)
    result = run(hn, [hn_again, blog], fake_trace, later)

    assert result.promoted == 1 and len(result.created) == 1
    sid = result.created[0]
    assert repo.story_id_for_item(hn, hn_again.id) == sid
    assert repo.get_raw_item(hn, hn_again.id).drop_reason is None  # type: ignore[union-attr]


# --- 4. final drops are not re-judged --------------------------------------------------


def test_final_drops_are_not_recounted(hn: sqlite3.Connection, fake_trace: FakeTrace) -> None:
    def ad(at: Any) -> RawItem:
        item = make_item(
            "hn", "ad1", "Sponsored: the best LLM hosting deal", now=at, metric_value=99
        )
        item.id = repo.upsert_raw_item(hn, item)
        return item

    def off(at: Any) -> RawItem:
        item = make_item("hn", "off1", "My sourdough bread recipe", now=at, metric_value=99)
        item.id = repo.upsert_raw_item(hn, item)
        return item

    first_ad = ad(NOW)
    first_ad_id = first_ad.id or 0
    first = run(hn, [first_ad, off(NOW)], fake_trace, NOW)
    assert first.drops == Counter({"ad": 1, "off_topic": 1})
    later = NOW + timedelta(hours=1)
    second = run(hn, [ad(later), off(later)], fake_trace, later)
    assert second.drops == Counter() and second.created == []
    assert len(decisions(fake_trace, "drop")) == 2  # only the first run's decisions
    summaries = decisions(fake_trace, "pipeline_summary")
    assert summaries[-1]["dropped"] == {}
    stored = repo.get_raw_item(hn, first_ad_id)
    assert stored is not None and stored.drop_reason is DropReason.AD


# --- 5. "discounted reward" is not an ad -----------------------------------------------


@pytest.mark.parametrize(
    ("text", "is_ad"),
    [
        ("Discounted reward shaping for offline reinforcement learning", False),
        ("On the discount factor in long-horizon RL", False),
        ("Get a 20% discount on GPU credits this week", True),
        ("Exclusive discount for our LLM course readers", True),
        ("Use this discount code for the conference", True),
    ],
)
def test_discount_rule_needs_commerce_context(text: str, is_ad: bool) -> None:
    rule = JunkFilter().junk(text)
    assert (rule is not None and rule.reason is DropReason.AD) is is_ad


# --- 6. stale labels are reset ---------------------------------------------------------


def test_label_reset_outside_the_window(conn: sqlite3.Connection) -> None:
    old_at = NOW - timedelta(days=10)
    old = repo.create_story(
        conn,
        Story(title="Old hot", first_seen_at=old_at, last_seen_at=old_at, label=StoryLabel.HOT),
    )
    assert repo.get_story(conn, old).label is StoryLabel.HOT  # type: ignore[union-attr]
    rank_stories(conn, now=NOW, weights=Settings().rank)
    assert repo.get_story(conn, old).label is StoryLabel.NONE  # type: ignore[union-attr]


# --- 7. exact match against an older story keeps its first_seen_at -------------------


def test_registered_old_story_keeps_its_first_seen(conn: sqlite3.Connection) -> None:
    register(conn, {"hn": "hackernews"})
    old_at = NOW - timedelta(days=10)
    sid = repo.create_story(conn, Story(title=TITLE, first_seen_at=old_at, last_seen_at=old_at))
    deduper = Deduper(conn, now=NOW)
    exact = make_item("hn", "a", TITLE, "https://example.org/same")
    deduper.register(sid, exact, first_seen_at=NOW)
    # A look-alike title must not join a 10-day-old story through the 72 h title layer.
    lookalike = make_item("hn", "b", TITLE + " (2026)", "https://example.org/other")
    assert deduper.find(lookalike) is None


# --- 2. maintenance failures do not fail the run ---------------------------------------


def test_backup_failure_is_traced_and_not_marked_done(
    conn: sqlite3.Connection, fake_trace: FakeTrace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: Any, **_k: Any) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(retention, "backup", boom)
    out = maintenance(conn, trace=fake_trace, now=NOW, settings=Settings(), backups_dir=tmp_path)
    assert out.cleanup is not None and out.backup is None
    errors = [e for e in fake_trace.events if e["event"] == "error"]
    assert errors == [
        {
            "step": "retention",
            "event": "error",
            "job": "backup",
            "error": "OSError",
            "message": "disk full",
        }
    ]
    assert repo.get_setting(conn, "backup_last_run") is None
    assert repo.get_setting(conn, "retention_last_run") is not None


def test_cleanup_failure_does_not_stop_backup(
    conn: sqlite3.Connection, fake_trace: FakeTrace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(retention, "cleanup", boom)
    out = maintenance(conn, trace=fake_trace, now=NOW, settings=Settings(), backups_dir=tmp_path)
    assert out.cleanup is None and out.backup is not None
    assert [e["job"] for e in fake_trace.events if e["event"] == "error"] == ["cleanup"]
    assert repo.get_setting(conn, "retention_last_run") is None


# --- 10. the embedding model is never downloaded during a run --------------------------


def test_fast_embedder_is_local_only(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class FakeTextEmbedding:
        def __init__(self, **kwargs: Any) -> None:
            seen.update(kwargs)

    module = types.ModuleType("fastembed")
    module.TextEmbedding = FakeTextEmbedding  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "fastembed", module)
    assert embed.load_embedder() is not None
    assert seen["local_files_only"] is True
    assert seen["cache_dir"] == str(embed.model_cache_dir())


def test_missing_model_is_a_trace_warning(
    monkeypatch: pytest.MonkeyPatch, fake_trace: FakeTrace
) -> None:
    class Missing:
        def __init__(self, **_k: Any) -> None:
            raise ValueError("model not found in local cache")

    module = types.ModuleType("fastembed")
    module.TextEmbedding = Missing  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "fastembed", module)
    assert embed.load_embedder(fake_trace) is None
    [warning] = [e for e in fake_trace.events if e["event"] == "warning"]
    assert "not found in local cache" in warning["message"] and warning["error"] == "ValueError"
    assert "run `agentware embed --download`" in warning["message"]


def test_fastembed_not_installed_is_silent(
    monkeypatch: pytest.MonkeyPatch, fake_trace: FakeTrace
) -> None:
    monkeypatch.setitem(sys.modules, "fastembed", None)  # import raises ImportError
    assert embed.load_embedder(fake_trace) is None
    assert fake_trace.events == []

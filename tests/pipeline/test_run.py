"""End-to-end pipeline on the labelled fixture (S03 definition of done)."""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from datetime import timedelta
from typing import Any

import pytest

from agentware.config import Settings
from agentware.models import DropReason, Field, RawItem
from agentware.pipeline import PipelineResult, maintenance, process
from agentware.store import repo, retention
from tests.conftest import FakeTrace
from tests.pipeline.conftest import NOW, load_fixture, register, store


@pytest.fixture
def labelled(conn: sqlite3.Connection) -> list[tuple[str, RawItem]]:
    sources, items = load_fixture()
    register(conn, sources)
    store(conn, [item for _, item in items])
    repo.add_tombstone(conn, "gh:old/deleted", at=NOW - timedelta(days=40))
    return items


def run(
    conn: sqlite3.Connection, items: list[RawItem], trace: FakeTrace, now: Any = NOW
) -> PipelineResult:
    return process(items, conn=conn, trace=trace, now=now, settings=Settings())


def story_of(conn: sqlite3.Connection, item: RawItem) -> int | None:
    return repo.story_id_for_item(conn, item.id or 0)


def test_clusters_drops_and_top_five(
    conn: sqlite3.Connection, labelled: list[tuple[str, RawItem]], fake_trace: FakeTrace
) -> None:
    result = run(conn, [i for _, i in labelled], fake_trace)

    # Clusters: every item with the same label lands in the same story, labels never mix.
    by_label: dict[str, set[int | None]] = {}
    for label, item in labelled:
        if not label.startswith(("drop:", "probation")):
            by_label.setdefault(label, set()).add(story_of(conn, item))
    assert all(len(ids) == 1 and None not in ids for ids in by_label.values()), by_label
    story_ids = [next(iter(ids)) for ids in by_label.values()]
    assert len(set(story_ids)) == len(story_ids)  # D1 and D2 stay separate, etc.

    # Drops and probation, with reasons.
    expected = Counter(label.split(":", 1)[1] for label, _ in labelled if label.startswith("drop:"))
    assert result.drops == expected
    assert result.probation == sum(1 for label, _ in labelled if label == "probation")
    for label, item in labelled:
        stored = repo.get_raw_item(conn, item.id or 0)
        assert stored is not None
        if label.startswith("drop:"):
            assert stored.drop_reason is DropReason(label.split(":", 1)[1])
        if label == "probation":
            assert stored.drop_reason is DropReason.LOW_POPULARITY
            assert stored.probation_until == NOW + timedelta(hours=72)

    # Top 5 order follows the formula.
    sid = {label: next(iter(ids)) for label, ids in by_label.items()}
    top5 = [r.story_id for r in result.ranked[:5]]
    assert top5 == [sid["A"], sid["B"], sid["C"], sid["E"], sid["D1"]]

    # Every source of a cluster is listed; display title from the strongest source.
    a = repo.get_story(conn, sid["A"])
    assert a is not None and a.title.startswith("acme/fastllm")
    assert {s.source_id for s in repo.list_story_sources(conn, sid["A"])} == {
        "gh",
        "hn",
        "bluesky:x",
    }
    c = repo.get_story(conn, sid["C"])
    assert c is not None and c.title.startswith("Introducing Gemini 4 Ultra")

    # Fields from source tags.
    b = repo.get_story(conn, sid["B"])
    assert b is not None and b.fields == [Field.CV, Field.ML]
    assert a.fields == [Field.MLOPS_INFRA, Field.NLP]

    # Ambiguous items are flagged for S04; new stories need summaries.
    assert sid["AMB"] in result.ambiguous_story_ids
    assert set(result.stories_needing_summary) == set(result.created)


def test_every_drop_and_merge_is_traced(
    conn: sqlite3.Connection, labelled: list[tuple[str, RawItem]], fake_trace: FakeTrace
) -> None:
    result = run(conn, [i for _, i in labelled], fake_trace)
    decisions = Counter(e["decision"] for e in fake_trace.events if e["event"] == "decision")
    assert decisions["drop"] == result.dropped
    assert decisions["merge"] == result.merged
    assert decisions["probation"] == result.probation
    assert decisions["new_story"] == len(result.created)
    merge_layers = {e["layer"] for e in fake_trace.events if e.get("decision") == "merge"}
    assert {"canonical_url", "entity_key", "title"} <= merge_layers


def test_late_trending_repo_is_promoted(
    conn: sqlite3.Connection, labelled: list[tuple[str, RawItem]], fake_trace: FakeTrace
) -> None:
    run(conn, [i for _, i in labelled], fake_trace)
    repo_item = next(i for label, i in labelled if i.external_id == "small/new-agent")
    later = NOW + timedelta(hours=6)
    refetched = repo_item.model_copy(update={"metric_value": 80.0, "fetched_at": later})
    refetched.id = repo.upsert_raw_item(conn, refetched)
    current = repo.get_raw_item(conn, refetched.id)
    assert current is not None and current.drop_reason is DropReason.LOW_POPULARITY
    result = run(conn, [current], fake_trace, now=later)
    assert result.promoted == 1 and len(result.created) == 1
    assert any(e.get("decision") == "promoted_from_probation" for e in fake_trace.events)
    assert repo.get_raw_item(conn, refetched.id).drop_reason is None  # type: ignore[union-attr]


def test_refetched_item_updates_its_story(
    conn: sqlite3.Connection, labelled: list[tuple[str, RawItem]], fake_trace: FakeTrace
) -> None:
    run(conn, [i for _, i in labelled], fake_trace)
    hn_a = next(i for label, i in labelled if i.external_id == "1001")
    later = NOW + timedelta(hours=1)
    result = run(conn, [hn_a], fake_trace, now=later)
    sid = story_of(conn, hn_a)
    assert result.created == [] and result.updated == [sid]
    story = repo.get_story(conn, sid or 0)
    assert story is not None and story.last_seen_at == later


def test_new_junk_rule_removes_item_from_existing_story(
    conn: sqlite3.Connection, labelled: list[tuple[str, RawItem]], fake_trace: FakeTrace
) -> None:
    from agentware.pipeline.filter import JunkFilter, Rule, load_junk_rules

    run(conn, [i for _, i in labelled], fake_trace)
    release = next(i for label, i in labelled if label == "R")
    sid = story_of(conn, release)
    stricter = JunkFilter(rules=[Rule(DropReason.AD, re.compile(r"v2\.0\.0")), *load_junk_rules()])
    result = process(
        [release], conn=conn, trace=fake_trace, now=NOW, settings=Settings(), junk=stricter
    )
    assert result.drops == Counter({"ad": 1})
    assert story_of(conn, release) is None and repo.get_story(conn, sid or 0) is None


def test_deleted_story_refetched_is_tombstoned(
    conn: sqlite3.Connection, labelled: list[tuple[str, RawItem]], fake_trace: FakeTrace
) -> None:
    run(conn, [i for _, i in labelled], fake_trace)
    gone = next(i for label, i in labelled if label == "R")
    sid = story_of(conn, gone)
    much_later = NOW + timedelta(days=31)
    retention.cleanup(conn, now=much_later, retention_days=30)
    assert repo.get_story(conn, sid or 0) is None
    again = gone.model_copy(
        update={"id": None, "fetched_at": much_later, "canonical_url": None, "entity_key": None}
    )
    again.id = repo.upsert_raw_item(conn, again)
    result = run(conn, [again], fake_trace, now=much_later)
    assert result.drops == Counter({"tombstoned": 1}) and result.created == []


def test_maintenance_runs_daily_and_weekly(
    conn: sqlite3.Connection, fake_trace: FakeTrace, tmp_path: Any
) -> None:
    first = maintenance(conn, trace=fake_trace, now=NOW, settings=Settings(), backups_dir=tmp_path)
    assert first.cleanup is not None and first.backup is not None
    second = maintenance(
        conn,
        trace=fake_trace,
        now=NOW + timedelta(hours=2),
        settings=Settings(),
        backups_dir=tmp_path,
    )
    assert second.cleanup is None and second.backup is None

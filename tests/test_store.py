from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from agentware.models import (
    DropReason,
    Field,
    FieldsSource,
    RawItem,
    RunStatus,
    SourceState,
    Story,
    StoryLabel,
    Summary,
    SummaryStatus,
)
from agentware.store import (
    LATEST_VERSION,
    SchemaTooNewError,
    StoreLockedError,
    connect,
    repo,
    transaction,
)

T0 = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)


def _source(conn: sqlite3.Connection, source_id: str = "hn") -> None:
    repo.upsert_source(conn, source_id=source_id, kind=source_id, name=source_id.upper())


def _item(external_id: str = "1", **overrides: object) -> RawItem:
    data: dict[str, object] = {
        "source_id": "hn",
        "external_id": external_id,
        "url": f"https://example.com/{external_id}",
        "title": f"Story {external_id}",
        "fetched_at": T0,
    }
    data.update(overrides)
    return RawItem.model_validate(data)


def _story(title: str = "A story") -> Story:
    return Story(title=title, first_seen_at=T0, last_seen_at=T0)


# --- connection and schema -----------------------------------------------------------


def test_connect_sets_wal_foreign_keys_and_version(conn: sqlite3.Connection) -> None:
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    assert conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION


def test_all_tables_exist(conn: sqlite3.Connection) -> None:
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    expected = {
        "sources", "http_cache", "raw_items", "stories", "story_items", "story_sources",
        "summaries", "user_state", "tombstones", "star_snapshots", "llm_usage", "runs",
        "settings", "glossary", "glossary_fts", "glossary_mentions",
    }  # fmt: skip
    assert expected <= names


def test_reopen_does_not_reapply_migrations(tmp_path: Path) -> None:
    path = tmp_path / "again.db"
    first = connect(path)
    _source(first)
    first.close()
    second = connect(path)
    assert repo.get_source_status(second, "hn") is not None
    second.close()


def test_newer_schema_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "future.db"
    raw = sqlite3.connect(path)
    raw.execute(f"PRAGMA user_version = {LATEST_VERSION + 1}")
    raw.close()
    with pytest.raises(SchemaTooNewError, match=r"only knows up to version"):
        connect(path)


def test_locked_database_gives_clear_error(tmp_path: Path) -> None:
    path = tmp_path / "locked.db"
    holder = sqlite3.connect(path, isolation_level=None)
    holder.execute("CREATE TABLE t (x)")
    holder.execute("BEGIN EXCLUSIVE")
    try:
        with pytest.raises(StoreLockedError, match="locked by another process"):
            connect(path, busy_timeout_ms=50, attempts=2, retry_delay_s=0.01)
    finally:
        holder.execute("ROLLBACK")
        holder.close()


def test_busy_writer_gives_clear_error(tmp_path: Path) -> None:
    path = tmp_path / "busy.db"
    first = connect(path)
    second = connect(path, busy_timeout_ms=50)
    first.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(StoreLockedError, match="busy"), transaction(second):
            pass
    finally:
        first.execute("ROLLBACK")
        first.close()
        second.close()


def test_transaction_rolls_back_on_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(RuntimeError), transaction(conn):
        repo.set_setting(conn, "k", "v")
        raise RuntimeError("boom")
    assert repo.get_setting(conn, "k") is None


# --- sources ------------------------------------------------------------------------


def test_source_failure_then_success_resets(conn: sqlite3.Connection) -> None:
    _source(conn)
    status = repo.record_source_result(conn, "hn", ok=False, at=T0, error="Timed out after 20 s")
    assert status.state is SourceState.ERROR and status.fail_count == 1
    paused = repo.record_source_result(
        conn, "hn", ok=False, at=T0, error="HTTP 404", paused_until=T0 + timedelta(minutes=30)
    )
    assert paused.state is SourceState.PAUSED and paused.fail_count == 2
    assert paused.paused_until == T0 + timedelta(minutes=30)
    ok = repo.record_source_result(conn, "hn", ok=True, at=T0, item_count=17)
    assert ok.state is SourceState.OK and ok.fail_count == 0
    assert ok.last_error is None and ok.last_item_count == 17 and ok.last_ok_at == T0


def test_upsert_source_keeps_health(conn: sqlite3.Connection) -> None:
    _source(conn)
    repo.record_source_result(conn, "hn", ok=False, at=T0, error="x")
    updated = repo.upsert_source(conn, source_id="hn", kind="hn", name="Hacker News")
    assert updated.name == "Hacker News" and updated.fail_count == 1


def test_record_result_for_unknown_source(conn: sqlite3.Connection) -> None:
    with pytest.raises(KeyError):
        repo.record_source_result(conn, "nope", ok=True, at=T0)


# --- raw items ----------------------------------------------------------------------


def test_raw_item_round_trip_with_unicode(conn: sqlite3.Connection) -> None:
    _source(conn)
    item = _item(
        title="Mô hình mới 🚀 — «Ünïcödé» 模型",
        text="naïve café",
        published_at=T0 - timedelta(hours=1),
        source_tags=["cs.CV", "cs.LG", "cs.CV"],
        metric_name="points",
        metric_value=42,
        discussion_url="https://news.ycombinator.com/item?id=1",
    )
    item_id = repo.upsert_raw_item(conn, item)
    loaded = repo.get_raw_item(conn, item_id)
    assert loaded is not None
    assert loaded.title == item.title and loaded.text == "naïve café"
    assert loaded.source_tags == ["cs.CV", "cs.LG"]
    assert loaded.published_at == T0 - timedelta(hours=1)
    assert loaded.metric_value == 42.0


def test_upsert_raw_item_updates_and_keeps_disposition(conn: sqlite3.Connection) -> None:
    _source(conn)
    item_id = repo.upsert_raw_item(conn, _item(metric_value=10))
    repo.set_item_disposition(
        conn, item_id, drop_reason=DropReason.LOW_POPULARITY, probation_until=T0
    )
    again = repo.upsert_raw_item(conn, _item(metric_value=99, title="Updated"))
    assert again == item_id
    loaded = repo.get_raw_item(conn, item_id)
    assert loaded is not None
    assert loaded.metric_value == 99 and loaded.title == "Updated"
    assert loaded.drop_reason is DropReason.LOW_POPULARITY and loaded.probation_until == T0


def test_raw_item_needs_known_source(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        repo.upsert_raw_item(conn, _item(source_id="unknown"))


def test_raw_item_text_is_capped_and_naive_dates_rejected() -> None:
    assert len(_item(text="x" * 5000).text) == 2000
    with pytest.raises(ValidationError):
        _item(fetched_at=datetime(2026, 11, 30, 9, 0))


# --- stories ------------------------------------------------------------------------


def test_attach_items_lists_every_source(conn: sqlite3.Connection) -> None:
    _source(conn, "hn")
    _source(conn, "github")
    story_id = repo.create_story(conn, _story())
    a = repo.upsert_raw_item(
        conn,
        _item("1", entity_key="gh:o/r", discussion_url="https://news.ycombinator.com/item?id=1"),
    )
    b = repo.upsert_raw_item(
        conn, _item("2", source_id="github", url="https://github.com/o/r", entity_key="gh:o/r")
    )
    repo.attach_item_to_story(conn, story_id, a, seen_at=T0)
    repo.attach_item_to_story(conn, story_id, b, seen_at=T0 + timedelta(hours=2))
    repo.attach_item_to_story(conn, story_id, b, seen_at=T0 + timedelta(hours=3))  # idempotent
    sources = repo.list_story_sources(conn, story_id)
    assert {s.source_id for s in sources} == {"hn", "github"}
    assert len(sources) == 3  # HN link + HN discussion + GitHub link
    story = repo.get_story(conn, story_id)
    assert story is not None and story.last_seen_at == T0 + timedelta(hours=2)
    assert len(repo.list_story_items(conn, story_id)) == 2


def test_item_cannot_join_two_stories(conn: sqlite3.Connection) -> None:
    _source(conn)
    first = repo.create_story(conn, _story("one"))
    second = repo.create_story(conn, _story("two"))
    item_id = repo.upsert_raw_item(conn, _item())
    repo.attach_item_to_story(conn, first, item_id, seen_at=T0)
    with pytest.raises(ValueError, match="already belongs"):
        repo.attach_item_to_story(conn, second, item_id, seen_at=T0)


def test_get_story_by_entity_key_or_canonical_url(conn: sqlite3.Connection) -> None:
    _source(conn)
    story_id = repo.create_story(conn, _story())
    item_id = repo.upsert_raw_item(
        conn, _item(entity_key="arxiv:2501.01234", canonical_url="https://arxiv.org/abs/2501.01234")
    )
    repo.attach_item_to_story(conn, story_id, item_id, seen_at=T0)
    by_key = repo.get_story_by_key(conn, "arxiv:2501.01234")
    by_url = repo.get_story_by_key(conn, "https://arxiv.org/abs/2501.01234")
    assert by_key is not None and by_key.id == story_id
    assert by_url is not None and by_url.id == story_id
    assert repo.get_story_by_key(conn, "gh:nobody/nothing") is None


def test_update_story_fields_and_rank(conn: sqlite3.Connection) -> None:
    story_id = repo.create_story(conn, _story())
    story = repo.get_story(conn, story_id)
    assert story is not None
    story.score = 0.8
    story.label = StoryLabel.HOT
    story.fields = [Field.CV, Field.ML, Field.CV]
    story.fields_source = FieldsSource.SOURCE_TAGS
    story.importance = 4
    repo.update_story(conn, story)
    loaded = repo.get_story(conn, story_id)
    assert loaded is not None
    assert loaded.label is StoryLabel.HOT and loaded.fields == [Field.CV, Field.ML]
    assert loaded.fields_source is FieldsSource.SOURCE_TAGS and loaded.importance == 4


def test_story_fields_capped_at_three() -> None:
    with pytest.raises(ValidationError):
        Story(
            title="x",
            first_seen_at=T0,
            last_seen_at=T0,
            fields=[Field.CV, Field.ML, Field.NLP, Field.RL],
        )


# --- summaries, user state, tombstones ------------------------------------------------


def test_summary_upsert_and_status_rules(conn: sqlite3.Connection) -> None:
    story_id = repo.create_story(conn, _story())
    pending = Summary(
        story_id=story_id,
        status=SummaryStatus.PENDING,
        reason="no API key set",
        created_at=T0,
    )
    repo.set_summary(conn, pending)
    done = Summary(
        story_id=story_id,
        status=SummaryStatus.DONE,
        title_en="New model",
        intro="Intro.",
        whats_new="New.",
        what_for="For.",
        model="gemini-3.5-flash-lite",
        created_at=T0,
    )
    repo.set_summary(conn, done)
    loaded = repo.get_summary(conn, story_id)
    assert loaded is not None and loaded.status is SummaryStatus.DONE
    with pytest.raises(ValidationError):
        Summary(story_id=story_id, status=SummaryStatus.PENDING, created_at=T0)
    with pytest.raises(ValidationError):
        Summary(story_id=story_id, status=SummaryStatus.DONE, title_en="x", created_at=T0)


def test_read_and_saved_state(conn: sqlite3.Connection) -> None:
    story_id = repo.create_story(conn, _story())
    assert repo.get_user_state(conn, story_id).read_at is None
    repo.mark_read(conn, story_id, at=T0)
    assert repo.get_user_state(conn, story_id).read_at == T0
    repo.mark_unread(conn, story_id)
    assert repo.get_user_state(conn, story_id).read_at is None
    assert repo.toggle_saved(conn, story_id, at=T0) is True
    assert repo.get_user_state(conn, story_id).saved_at == T0
    assert repo.toggle_saved(conn, story_id, at=T0) is False


def test_deleting_story_cascades(conn: sqlite3.Connection) -> None:
    _source(conn)
    story_id = repo.create_story(conn, _story())
    item_id = repo.upsert_raw_item(conn, _item())
    repo.attach_item_to_story(conn, story_id, item_id, seen_at=T0)
    repo.mark_read(conn, story_id, at=T0)
    with transaction(conn):
        conn.execute("DELETE FROM stories WHERE id = ?", (story_id,))
    assert repo.list_story_sources(conn, story_id) == []
    assert repo.get_user_state(conn, story_id).read_at is None


def test_tombstones(conn: sqlite3.Connection) -> None:
    assert not repo.is_tombstoned(conn, "gh:o/r")
    repo.add_tombstone(conn, "gh:o/r", at=T0)
    repo.add_tombstone(conn, "gh:o/r", at=T0)  # idempotent
    assert repo.is_tombstoned(conn, "gh:o/r")


# --- runs, settings -----------------------------------------------------------------


def test_run_history(conn: sqlite3.Connection) -> None:
    repo.start_run(conn, "r_1", started_at=T0, trace_file="traces/run-1.jsonl")
    repo.start_run(conn, "r_2", started_at=T0 + timedelta(hours=1), trace_file=None)
    repo.finish_run(
        conn, "r_1", status=RunStatus.OK, finished_at=T0 + timedelta(seconds=5), counts={"a": 1}
    )
    runs = repo.list_runs(conn)
    assert [r.id for r in runs] == ["r_2", "r_1"]
    assert runs[0].status is RunStatus.RUNNING
    first = repo.get_run(conn, "r_1")
    assert first is not None and first.counts == {"a": 1} and first.status is RunStatus.OK
    with pytest.raises(KeyError):
        repo.finish_run(conn, "missing", status=RunStatus.OK, finished_at=T0, counts={})


def test_settings_key_value(conn: sqlite3.Connection) -> None:
    assert repo.get_setting(conn, "next_run_at") is None
    repo.set_setting(conn, "next_run_at", "2026-11-30T10:00:00Z")
    repo.set_setting(conn, "next_run_at", "2026-11-30T11:00:00Z")
    assert repo.get_setting(conn, "next_run_at") == "2026-11-30T11:00:00Z"


def test_glossary_fts_trigger(conn: sqlite3.Connection) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO glossary (term, norm_term, explanation, status, created_at, updated_at)
            VALUES ('Mixture of experts', 'mixture of experts', 'A model made of parts.',
                    'auto', '2026-11-30T00:00:00Z', '2026-11-30T00:00:00Z')
            """
        )
    rows = conn.execute("SELECT rowid FROM glossary_fts WHERE glossary_fts MATCH 'experts'")
    assert len(rows.fetchall()) == 1


def test_dateless_item_keeps_stored_published_at(conn: sqlite3.Connection) -> None:
    _source(conn)
    first = T0
    later = T0 + timedelta(hours=6)
    item_id = repo.upsert_raw_item(
        conn, _item(published_at=first, date_is_estimated=True, fetched_at=first)
    )
    repo.upsert_raw_item(conn, _item(published_at=later, date_is_estimated=True, fetched_at=later))
    loaded = repo.get_raw_item(conn, item_id)
    assert loaded is not None
    assert loaded.published_at == first and loaded.date_is_estimated is True
    assert loaded.fetched_at == later


def test_real_date_still_replaces_stored_date(conn: sqlite3.Connection) -> None:
    _source(conn)
    item_id = repo.upsert_raw_item(conn, _item(published_at=T0, date_is_estimated=True))
    real = T0 - timedelta(days=2)
    repo.upsert_raw_item(conn, _item(published_at=real, date_is_estimated=False))
    loaded = repo.get_raw_item(conn, item_id)
    assert loaded is not None
    assert loaded.published_at == real and loaded.date_is_estimated is False


def test_dated_item_not_downgraded_by_dateless_refresh(conn: sqlite3.Connection) -> None:
    _source(conn)
    real = T0 - timedelta(days=2)
    item_id = repo.upsert_raw_item(conn, _item(published_at=real, date_is_estimated=False))
    repo.upsert_raw_item(conn, _item(published_at=T0, date_is_estimated=True))
    loaded = repo.get_raw_item(conn, item_id)
    assert loaded is not None
    assert loaded.published_at == real and loaded.date_is_estimated is False


def test_success_with_keep_note_keeps_previous_note(conn: sqlite3.Connection) -> None:
    _source(conn)
    repo.record_source_result(conn, "hn", ok=True, at=T0, note="moved to X")
    kept = repo.record_source_result(conn, "hn", ok=True, at=T0, keep_note=True)
    assert kept.last_error == "moved to X"
    cleared = repo.record_source_result(conn, "hn", ok=True, at=T0)
    assert cleared.last_error is None


def test_depth_plan_tables_exist(tmp_path: Path) -> None:
    conn = connect(tmp_path / "t.db")
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    paper = {"paper_meta", "paper_authors", "threads", "thread_papers", "followed_authors"}
    reader = {"feedback", "profiles", "profile_seeds", "queue", "takeaways", "review_cards"}
    reader |= {"ideas", "idea_links", "deadlines"}
    assert paper <= names and reader <= names

from __future__ import annotations

import dataclasses
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import agentware.agent as agent_pkg
from agentware import paths
from agentware.agent import (
    KEY_NEXT_RUN_AT,
    KEY_NOTIFY_SENT_IDS,
    KEY_NOTIFY_SENT_LOG,
    KEY_PAUSED,
    KEY_RUN_NOW,
    DigestInput,
    DigestSource,
    DigestStory,
    NewTerm,
    NotifyResult,
    RunContext,
    StatusSnapshot,
    SummaryOutcome,
    digest_dir,
    status_file,
)
from agentware.config import DigestSettings, Settings, load_settings, save_settings
from agentware.models import Field, StoryLabel
from agentware.safety.killswitch import KillSwitch
from agentware.tools.http import HttpGateway
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def _snapshot(state: str, age_s: float) -> StatusSnapshot:
    return StatusSnapshot.model_validate(
        {"pid": 42, "state": state, "updated_at": NOW - timedelta(seconds=age_s)}
    )


# --- StatusSnapshot ---------------------------------------------------------------------


def test_status_snapshot_json_round_trip() -> None:
    snap = StatusSnapshot(
        pid=1234,
        run_id="20261130-120000",
        state="running",
        step="collect",
        source="hn",
        items=17,
        llm_calls=2,
        usage={"gemini": 1500},
        last_error="boom",
        next_run_at=NOW + timedelta(hours=1),
        updated_at=NOW,
    )
    again = StatusSnapshot.model_validate_json(snap.model_dump_json())
    assert again == snap
    assert again.updated_at.tzinfo is not None


def test_status_snapshot_defaults() -> None:
    snap = StatusSnapshot(pid=1, state="idle", updated_at=NOW)
    assert snap.run_id is None and snap.step is None and snap.source is None
    assert snap.items == 0 and snap.llm_calls == 0 and snap.usage == {}
    assert snap.last_error is None and snap.next_run_at is None


def test_status_snapshot_usage_default_not_shared() -> None:
    a = StatusSnapshot(pid=1, state="idle", updated_at=NOW)
    b = StatusSnapshot(pid=2, state="idle", updated_at=NOW)
    a.usage["x"] = 1
    assert b.usage == {}


@pytest.mark.parametrize("field_name", ["updated_at", "next_run_at"])
def test_status_snapshot_rejects_naive_datetimes(field_name: str) -> None:
    data: dict[str, object] = {"pid": 1, "state": "idle", "updated_at": NOW}
    data[field_name] = datetime(2026, 11, 30, 12, 0)  # naive
    with pytest.raises(ValueError):
        StatusSnapshot.model_validate(data)


def test_status_snapshot_rejects_naive_iso_string() -> None:
    raw = '{"pid": 1, "state": "idle", "updated_at": "2026-11-30T12:00:00"}'
    with pytest.raises(ValueError):
        StatusSnapshot.model_validate_json(raw)


def test_status_snapshot_rejects_unknown_state() -> None:
    with pytest.raises(ValueError):
        StatusSnapshot.model_validate({"pid": 1, "state": "sleeping", "updated_at": NOW})


@pytest.mark.parametrize(
    ("state", "age_s", "stale"),
    [
        ("running", 121, True),
        ("running", 119, False),
        ("running", 0, False),
        ("idle", 10_000, False),
        ("paused", 10_000, False),
        ("killed", 10_000, False),
    ],
)
def test_is_stale(state: str, age_s: float, stale: bool) -> None:
    assert _snapshot(state, age_s).is_stale(NOW) is stale


def test_is_stale_custom_max_age() -> None:
    snap = _snapshot("running", 30)
    assert snap.is_stale(NOW, max_age_s=10) is True
    assert snap.is_stale(NOW, max_age_s=60) is False


# --- SummaryOutcome ---------------------------------------------------------------------


def test_summary_outcome_unavailable() -> None:
    out = SummaryOutcome.unavailable([1, 2], "x")
    assert out.available is False
    assert out.pending == {1: "x", 2: "x"}
    assert out.done == [] and out.failed == {} and out.usage == {} and out.new_terms == []


def test_summary_outcome_unavailable_empty() -> None:
    out = SummaryOutcome.unavailable([], "x")
    assert out.available is False and out.pending == {}


def test_summary_outcome_defaults_not_shared() -> None:
    a = SummaryOutcome(available=True)
    b = SummaryOutcome(available=True)
    a.done.append(1)
    assert b.done == []


# --- digest/notify dataclasses ----------------------------------------------------------


def test_digest_types_are_frozen() -> None:
    term = NewTerm("RAG", "Retrieval-augmented generation.", (Field.NLP,), 7, "A story")
    story = DigestStory(
        story_id=7,
        title="A story",
        title_en=None,
        intro=None,
        whats_new=None,
        what_for=None,
        label=StoryLabel.HOT,
        fields=(Field.NLP, Field.AGENTS),
        sources=(DigestSource("Hacker News", "https://news.ycombinator.com/item?id=1"),),
        pending_reason="summaries unavailable",
    )
    inp = DigestInput(
        run_id="r1", generated_at=NOW, stories=(story,), new_terms=(term,), group_by_field=False
    )
    assert inp.stories[0].sources[0].name == "Hacker News"
    assert story.label is StoryLabel.HOT and story.label == "hot"
    with pytest.raises(dataclasses.FrozenInstanceError):
        story.title = "other"  # type: ignore[misc]


def test_notify_result_defaults() -> None:
    res = NotifyResult()
    assert (res.sent, res.suppressed, res.overflow, res.reasons) == (0, 0, 0, {})


# --- constants and paths ----------------------------------------------------------------


def test_settings_keys() -> None:
    assert KEY_NEXT_RUN_AT == "agent.next_run_at"
    assert KEY_PAUSED == "agent.paused"
    assert KEY_RUN_NOW == "agent.run_now"
    assert KEY_NOTIFY_SENT_IDS == "notify.sent_story_ids"
    assert KEY_NOTIFY_SENT_LOG == "notify.sent_log"


def test_paths_honour_agentware_home(isolated_home: Path) -> None:
    assert status_file() == isolated_home / "status.json"
    assert not status_file().exists()
    target = digest_dir()
    assert target == isolated_home / "digests"
    assert target.is_dir()
    assert digest_dir() == target  # idempotent


def test_paths_accept_explicit_data_dir(tmp_path: Path, isolated_home: Path) -> None:
    explicit = tmp_path / "explicit"
    assert status_file(explicit) == explicit / "status.json"
    assert digest_dir(explicit) == explicit / "digests"
    assert (explicit / "digests").is_dir()
    assert not (isolated_home / "digests").exists()


def test_run_context_with_fakes_is_frozen(
    tmp_path: Path, fake_trace: FakeTrace, conn: sqlite3.Connection
) -> None:
    ks = KillSwitch(stop_file=tmp_path / "STOP")
    with HttpGateway(killswitch=ks, trace=fake_trace) as http:
        ctx = RunContext(
            run_id="r1",
            trigger="manual",
            now=NOW,
            conn=conn,
            trace=fake_trace,
            killswitch=ks,
            http=http,
            settings=Settings(),
            data_dir=tmp_path,
        )
        assert ctx.dry_run is False
        assert ctx.now.tzinfo is not None
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.dry_run = True  # type: ignore[misc]
        dry = dataclasses.replace(ctx, dry_run=True)
        assert dry.dry_run is True and dry.http is http


def test_paths_follow_env_change(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    other = tmp_path / "other-home"
    monkeypatch.setenv("AGENTWARE_HOME", str(other))
    assert status_file() == other / "status.json"
    assert digest_dir() == other / "digests"


def test_public_names_reexported() -> None:
    for name in agent_pkg.__all__:
        assert hasattr(agent_pkg, name), name
    assert "RunContext" in agent_pkg.__all__ and "Summarizer" in agent_pkg.__all__


# --- DigestSettings ---------------------------------------------------------------------


def test_digest_settings_defaults() -> None:
    settings, warnings = load_settings()
    assert warnings == []
    assert settings.digest == DigestSettings(top_n=20, group_by_field=False)


def test_old_settings_without_digest_load_unchanged() -> None:
    paths.settings_file().write_text(
        'interval_min = 30\n\n[notify]\nquiet_hours_start = "22:00"\n', encoding="utf-8"
    )
    settings, warnings = load_settings()
    assert warnings == []
    assert settings.interval_min == 30
    assert settings.notify.quiet_hours_start == "22:00"
    assert settings.digest.top_n == 20 and settings.digest.group_by_field is False


def test_digest_section_is_read() -> None:
    paths.settings_file().write_text(
        "[digest]\ntop_n = 5\ngroup_by_field = true\n", encoding="utf-8"
    )
    settings, warnings = load_settings()
    assert warnings == []
    assert settings.digest.top_n == 5 and settings.digest.group_by_field is True


@pytest.mark.parametrize("bad", [0, 101, -1])
def test_digest_top_n_out_of_range_gives_defaults_with_warning(bad: int) -> None:
    paths.settings_file().write_text(f"interval_min = 30\n[digest]\ntop_n = {bad}\n", "utf-8")
    settings, warnings = load_settings()
    assert len(warnings) == 1 and "digest.top_n" in warnings[0]
    assert settings.digest.top_n == 20
    assert settings.interval_min == 60  # same behaviour as other invalid values: all defaults


@pytest.mark.parametrize("edge", [1, 100])
def test_digest_top_n_bounds_accepted(edge: int) -> None:
    paths.settings_file().write_text(f"[digest]\ntop_n = {edge}\n", "utf-8")
    settings, warnings = load_settings()
    assert warnings == [] and settings.digest.top_n == edge


def test_digest_settings_round_trip(tmp_path: Path) -> None:
    target = tmp_path / "settings.toml"
    settings = Settings()
    settings.digest.top_n = 42
    settings.digest.group_by_field = True
    save_settings(settings, target)
    loaded, warnings = load_settings(target)
    assert warnings == []
    assert loaded.digest.top_n == 42 and loaded.digest.group_by_field is True


def test_digest_assignment_is_validated() -> None:
    settings = Settings()
    with pytest.raises(ValueError):
        settings.digest.top_n = 0

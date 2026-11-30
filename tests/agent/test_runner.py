from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from agentware import paths
from agentware.agent import (
    DigestInput,
    DigestStory,
    NewTerm,
    NotifyResult,
    RunContext,
    SummaryOutcome,
)
from agentware.agent.runner import RunnerDeps, RunOutcome, run_once
from agentware.agent.status import StatusWriter, read_status
from agentware.collectors.base import CollectContext, SourceConfig
from agentware.collectors.registry import Registry
from agentware.config import NotifySettings, Settings
from agentware.models import Field, RawItem, RunStatus, StoryLabel, Summary, SummaryStatus
from agentware.safety.killswitch import KillSwitch
from agentware.store import connect, repo
from agentware.tools.http import HttpGateway
from agentware.trace.writer import TraceSink, read_events

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
TITLES = {
    "blog:a": "OpenAI releases a new open-weight language model for reasoning",
    "blog:b": "DeepMind unveils a robotics transformer trained on video",
    "blog:c": "Meta ships a speech recognition model for 100 languages",
}


class FakeCollector:
    """One AI-news item per source; can trip the kill switch after a given source."""

    def __init__(self, kind: str = "fake") -> None:
        self.kind = kind
        self.calls: list[str] = []
        self.trip_after: str | None = None
        self.killswitch: KillSwitch | None = None

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        sid = ctx.config.id
        self.calls.append(sid)
        item = RawItem(
            source_id=sid,
            external_id=f"{sid}-1",
            url=f"https://example.org/{sid.replace(':', '-')}",
            title=TITLES.get(sid, f"New large language model benchmark from {sid}"),
            text="A new large language model and AI research result.",
            fetched_at=ctx.now,
            published_at=ctx.now - timedelta(hours=1),
        )
        if self.trip_after == sid and self.killswitch is not None:
            self.killswitch.stop("test: STOP mid-collect")
        return [item]


class Recorder:
    def __init__(self) -> None:
        self.digest_inputs: list[DigestInput] = []
        self.notified: list[list[DigestStory]] = []
        self.summarize_calls: list[list[int]] = []
        self.contexts: list[RunContext] = []
        self.digest_error: Exception | None = None
        self.summarize_error: Exception | None = None
        self.summary: SummaryOutcome | None = None

    def summarizer(self, ctx: RunContext, story_ids: list[int]) -> SummaryOutcome:
        self.summarize_calls.append(list(story_ids))
        self.contexts.append(ctx)
        if self.summarize_error is not None:
            raise self.summarize_error
        if self.summary is not None:
            return self.summary
        return SummaryOutcome(available=True, pending={s: "queued for tomorrow" for s in story_ids})

    def digest_writer(self, inp: DigestInput, out_dir: Path) -> Path:
        self.digest_inputs.append(inp)
        if self.digest_error is not None:
            raise self.digest_error
        path = out_dir / "latest.md"
        path.write_text(f"{len(inp.stories)} stories\n", encoding="utf-8")
        return path

    def notifier(
        self,
        conn: sqlite3.Connection,
        stories: Sequence[DigestStory],
        *,
        settings: NotifySettings,
        now: datetime,
        sender: Any,
        trace: TraceSink,
    ) -> NotifyResult:
        self.notified.append(list(stories))
        return NotifyResult(sent=len(stories))


class NullSender:
    def send(self, title: str, body: str) -> None:
        pass


def make_deps(
    recorder: Recorder,
    collector: FakeCollector,
    *,
    sources: Sequence[str] = ("blog:a", "blog:b", "blog:c"),
    killswitch: KillSwitch | None = None,
    **overrides: Any,
) -> RunnerDeps:
    configs = [SourceConfig(id=s, kind="fake", name=f"Blog {s[-1].upper()}") for s in sources]

    def registry(conn: sqlite3.Connection) -> Registry:
        return Registry(conn, configs, {"fake": collector})

    values: dict[str, Any] = {
        "summarizer": recorder.summarizer,
        "digest_writer": recorder.digest_writer,
        "notifier": recorder.notifier,
        "toast_sender": NullSender(),
        "embedder_loader": lambda _trace: None,
        "clock": lambda: NOW,
        "killswitch": killswitch,
        "registry_factory": registry,
        "settings_loader": lambda: (Settings(), []),
        "secrets": dict,
        "watcher_poll_s": 0.05,
    }
    values.update(overrides)
    return RunnerDeps(**values)


def events_of(outcome: RunOutcome) -> list[dict[str, Any]]:
    assert outcome.trace_path is not None
    return read_events(outcome.trace_path)


def test_full_run_builds_digest_and_notifies() -> None:
    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", deps=make_deps(rec, col))

    assert outcome.status is RunStatus.OK
    assert col.calls == ["blog:a", "blog:b", "blog:c"]
    assert outcome.counts["items"] == 3
    assert outcome.counts["digest_written"] == 1
    assert outcome.counts["notified"] == len(rec.notified[0])
    assert outcome.digest_path is not None and outcome.digest_path.name == "latest.md"
    assert outcome.digest_path.parent == paths.data_dir() / "digests"

    inp = rec.digest_inputs[0]
    assert inp.run_id == outcome.run_id and len(inp.stories) >= 1
    story = inp.stories[0]
    assert story.pending_reason == "queued for tomorrow"
    assert story.label in set(StoryLabel)
    assert story.sources and story.sources[0].url.startswith("https://example.org/")
    assert story.sources[0].name.startswith("Blog ")
    # One gateway per run, shared through the context.
    ctx = rec.contexts[0]
    assert isinstance(ctx.http, HttpGateway) and ctx.run_id == outcome.run_id

    events = events_of(outcome)
    assert events[0]["event"] == "run_start" and events[-1]["event"] == "run_end"
    decisions = {e.get("decision") for e in events if e["event"] == "decision"}
    assert "digest_written" in decisions
    with closing(connect()) as db:
        run = repo.get_run(db, outcome.run_id)
        assert run is not None and run.status is RunStatus.OK
        assert run.counts["digest_written"] == 1


def test_digest_uses_done_summary_rows(tmp_path: Path) -> None:
    rec, col = Recorder(), FakeCollector()

    def summarizer(ctx: RunContext, story_ids: list[int]) -> SummaryOutcome:
        sid = story_ids[0]
        repo.set_summary(
            ctx.conn,
            Summary(
                story_id=sid,
                status=SummaryStatus.DONE,
                title_en="English title",
                intro="Intro.",
                whats_new="New.",
                what_for="For.",
                created_at=ctx.now,
            ),
        )
        term = NewTerm("RLHF", "Learning from human feedback.", (Field.RL,), sid, "t")
        return SummaryOutcome(available=True, done=[sid], new_terms=[term])

    outcome = run_once(trigger="test", deps=make_deps(rec, col, summarizer=summarizer))
    assert outcome.counts["summarized"] == 1
    inp = rec.digest_inputs[0]
    done = [s for s in inp.stories if s.title_en == "English title"]
    assert len(done) == 1 and done[0].pending_reason is None and done[0].intro == "Intro."
    assert [t.term for t in inp.new_terms] == ["RLHF"]


def test_top_n_limits_digest_stories() -> None:
    rec, col = Recorder(), FakeCollector()
    settings = Settings.model_validate({"digest": {"top_n": 1, "group_by_field": True}})
    deps = make_deps(rec, col, settings_loader=lambda: (settings, []))
    outcome = run_once(trigger="test", deps=deps)
    assert outcome.status is RunStatus.OK
    assert len(rec.digest_inputs[0].stories) == 1
    assert rec.digest_inputs[0].group_by_field is True


def test_stop_file_mid_collect_kills_the_run() -> None:
    rec, col = Recorder(), FakeCollector()
    killswitch = KillSwitch()
    col.trip_after, col.killswitch = "blog:a", killswitch
    outcome = run_once(trigger="test", deps=make_deps(rec, col, killswitch=killswitch))

    assert outcome.status is RunStatus.KILLED
    assert col.calls == ["blog:a"]  # remaining sources are not called
    assert rec.digest_inputs == [] and rec.notified == [] and rec.summarize_calls == []
    assert outcome.digest_path is None
    events = events_of(outcome)
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "killed"
    status = read_status(paths.data_dir() / "status.json")
    assert status is not None and status.state == "killed"


def test_summarizer_raising_still_writes_digest() -> None:
    rec, col = Recorder(), FakeCollector()
    rec.summarize_error = RuntimeError("model exploded")
    outcome = run_once(trigger="test", deps=make_deps(rec, col))

    assert outcome.status is RunStatus.OK
    assert outcome.digest_path is not None
    reasons = {s.pending_reason for s in rec.digest_inputs[0].stories}
    assert reasons == {"summarizer error: RuntimeError"}
    errors = [e for e in events_of(outcome) if e["event"] == "error"]
    assert errors and errors[0]["step"] == "summarize" and errors[0]["error"] == "RuntimeError"


def test_default_seam_without_s04_marks_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib

    from agentware.agent import summarize_seam

    real_import = importlib.import_module

    def fake_import(name: str) -> Any:
        if name == summarize_seam.MODULE:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return real_import(name)

    rec, col = Recorder(), FakeCollector()
    step = summarize_seam.make_summarize_step(fake_import)
    outcome = run_once(trigger="test", deps=make_deps(rec, col, summarizer=step))
    assert outcome.status is RunStatus.OK
    reasons = {s.pending_reason for s in rec.digest_inputs[0].stories}
    assert reasons == {summarize_seam.NOT_INSTALLED}
    assert outcome.summary is not None and outcome.summary.available is False


def test_digest_oserror_still_notifies() -> None:
    rec, col = Recorder(), FakeCollector()
    rec.digest_error = PermissionError("read-only digest dir")
    outcome = run_once(trigger="test", deps=make_deps(rec, col))

    assert outcome.status is RunStatus.OK
    assert outcome.digest_path is None
    assert outcome.counts["digest_written"] == 0
    assert len(rec.notified) == 1 and rec.notified[0]
    errors = [e for e in events_of(outcome) if e["event"] == "error"]
    assert [e["step"] for e in errors] == ["digest"]
    status = read_status(paths.data_dir() / "status.json")
    assert status is not None and status.last_error is not None
    assert status.last_error.startswith("digest: PermissionError")


def test_notifier_failure_is_isolated() -> None:
    rec, col = Recorder(), FakeCollector()

    def bad_notifier(*_a: Any, **_k: Any) -> NotifyResult:
        raise ValueError("toast backend broken")

    outcome = run_once(trigger="test", deps=make_deps(rec, col, notifier=bad_notifier))
    assert outcome.status is RunStatus.OK and outcome.digest_path is not None
    assert outcome.counts["notified"] == 0
    assert any(e["step"] == "notify" and e["event"] == "error" for e in events_of(outcome))


def test_missing_writer_and_notifier_are_skipped() -> None:
    rec, col = Recorder(), FakeCollector()
    deps = make_deps(rec, col, digest_writer=None, notifier=None)
    outcome = run_once(trigger="test", deps=deps)
    assert outcome.status is RunStatus.OK and outcome.digest_path is None
    skips = [e for e in events_of(outcome) if e.get("decision") == "skip"]
    assert {e["step"] for e in skips} == {"digest", "notify"}


def test_dry_run_makes_no_gateway_calls() -> None:
    rec, col = Recorder(), FakeCollector()
    opened: list[object] = []

    def gateway(*args: Any) -> HttpGateway:
        opened.append(args)
        raise AssertionError("dry run must not open a gateway")

    outcome = run_once(
        trigger="test", dry_run=True, deps=make_deps(rec, col, gateway_factory=gateway)
    )
    assert outcome.status is RunStatus.OK
    assert opened == [] and col.calls == []
    assert rec.summarize_calls == [] and rec.digest_inputs == []
    events = events_of(outcome)
    assert events[0]["event"] == "run_start" and events[-1]["event"] == "run_end"


def test_sources_only_collects_and_stops() -> None:
    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", sources_only=True, deps=make_deps(rec, col))
    assert outcome.status is RunStatus.OK
    assert outcome.collected is not None and outcome.processed is None
    assert rec.summarize_calls == [] and rec.digest_inputs == []


def test_only_filter_and_unknown_source() -> None:
    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", only={"blog:b"}, deps=make_deps(rec, col))
    assert outcome.status is RunStatus.OK and col.calls == ["blog:b"]

    outcome = run_once(trigger="test", only={"nope"}, deps=make_deps(rec, FakeCollector()))
    assert outcome.status is RunStatus.FAILED
    assert outcome.error is not None and "unknown source id" in outcome.error


def test_pipeline_failure_fails_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    from agentware import pipeline

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("pipeline broke")

    monkeypatch.setattr(pipeline, "process", boom)
    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", deps=make_deps(rec, col))
    assert outcome.status is RunStatus.FAILED
    assert rec.digest_inputs == []
    assert events_of(outcome)[-1]["status"] == "failed"


def test_maintenance_failure_keeps_run_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    from agentware import pipeline

    def boom(*_a: Any, **_k: Any) -> Any:
        raise OSError("backup disk full")

    monkeypatch.setattr(pipeline, "maintenance", boom)
    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", deps=make_deps(rec, col))
    assert outcome.status is RunStatus.OK and outcome.digest_path is not None
    errors = [e for e in events_of(outcome) if e["event"] == "error"]
    assert [e["step"] for e in errors] == ["maintenance"]


def test_start_run_failure_is_a_clean_failed_outcome(monkeypatch: pytest.MonkeyPatch) -> None:
    def locked(*_a: Any, **_k: Any) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(repo, "start_run", locked)
    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", deps=make_deps(rec, col))
    assert outcome.status is RunStatus.FAILED
    assert col.calls == []
    events = events_of(outcome)
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "failed"
    assert any(e["event"] == "error" and e["error"] == "OperationalError" for e in events)


def test_connect_failure_returns_failed_outcome() -> None:
    def no_db() -> sqlite3.Connection:
        raise sqlite3.OperationalError("unable to open database file")

    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", deps=make_deps(rec, col, connect=no_db))
    assert outcome.status is RunStatus.FAILED and outcome.trace_path is None
    status = read_status(paths.data_dir() / "status.json")
    assert status is not None and status.state == "idle" and status.last_error


def test_status_is_live_during_run_and_idle_after() -> None:
    rec, col = Recorder(), FakeCollector()
    seen: list[dict[str, Any]] = []

    def summarizer(ctx: RunContext, story_ids: list[int]) -> SummaryOutcome:
        seen.append(json.loads((paths.data_dir() / "status.json").read_text(encoding="utf-8")))
        return SummaryOutcome(available=True, usage={"gemini": 2})

    outcome = run_once(trigger="test", deps=make_deps(rec, col, summarizer=summarizer))
    mid = seen[0]
    assert mid["state"] == "running" and mid["step"] == "summarize"
    assert mid["run_id"] == outcome.run_id and mid["items"] == 3
    final = read_status(paths.data_dir() / "status.json")
    assert final is not None and final.state == "idle" and final.step is None
    assert final.usage == {"gemini": 2}


def test_warnings_are_traced() -> None:
    rec, col = Recorder(), FakeCollector()
    deps = make_deps(rec, col, settings_loader=lambda: (Settings(), ["bad settings"]))
    outcome = run_once(trigger="test", dry_run=True, deps=deps)
    assert outcome.warnings == ["bad settings"]
    assert any(e["event"] == "warning" for e in events_of(outcome))


def test_paused_status_and_next_run_survive_a_run() -> None:
    path = paths.data_dir() / "status.json"
    later = NOW + timedelta(hours=1)
    StatusWriter(path, clock=lambda: NOW).update(state="paused", next_run_at=later)
    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", deps=make_deps(rec, col))
    assert outcome.status is RunStatus.OK
    snap = read_status(path)
    assert snap is not None and snap.state == "paused" and snap.next_run_at == later


def test_shared_writer_is_used(tmp_path: Path) -> None:
    writer = StatusWriter(tmp_path / "shared.json", clock=lambda: NOW)
    rec, col = Recorder(), FakeCollector()
    outcome = run_once(trigger="test", deps=make_deps(rec, col, status_writer=writer))
    assert writer.snapshot.run_id == outcome.run_id and writer.snapshot.state == "idle"
    assert not (paths.data_dir() / "status.json").exists()


def test_trace_open_failure_stops_the_watcher(monkeypatch: pytest.MonkeyPatch) -> None:
    from agentware.agent import runner

    def broken(*_a: Any, **_k: Any) -> Any:
        raise OSError("no trace")

    monkeypatch.setattr(runner.RunTrace, "open", broken)
    killswitch = KillSwitch()
    rec, col = Recorder(), FakeCollector()
    with pytest.raises(OSError):
        run_once(trigger="test", deps=make_deps(rec, col, killswitch=killswitch))
    assert killswitch._watcher is None  # stopped by the ExitStack


@pytest.mark.parametrize("where", ["summarize", "digest", "notify"])
def test_kill_during_later_steps(where: str) -> None:
    rec, col = Recorder(), FakeCollector()
    killswitch = KillSwitch()

    def trip(*_a: Any, **_k: Any) -> Any:
        killswitch.stop(f"test: STOP in {where}")
        killswitch.check()

    overrides: dict[str, Any] = {
        "summarize": {"summarizer": trip},
        "digest": {"digest_writer": trip},
        "notify": {"notifier": trip},
    }[where]
    outcome = run_once(trigger="test", deps=make_deps(rec, col, killswitch=killswitch, **overrides))
    assert outcome.status is RunStatus.KILLED
    events = events_of(outcome)
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "killed"
    assert not [e for e in events if e["event"] == "error" and e["step"] == where]
    if where == "summarize":
        assert rec.digest_inputs == [] and rec.notified == []
    if where == "digest":
        assert outcome.digest_path is None and rec.notified == []
    status = read_status(paths.data_dir() / "status.json")
    assert status is not None and status.state == "killed"


def test_arxiv_papers_below_the_top_get_their_own_section() -> None:
    recorder = Recorder()
    settings = Settings()
    settings.digest.top_n = 2
    settings.digest.arxiv_papers = 1
    configs = [
        SourceConfig(id="blog:a", kind="fake", name="Blog A"),
        SourceConfig(id="blog:b", kind="fake", name="Blog B"),
        SourceConfig(id="arxiv", kind="arxiv", name="arXiv"),
    ]

    class Papers(FakeCollector):
        def fetch(self, ctx: CollectContext) -> list[RawItem]:
            return [
                RawItem(
                    source_id="arxiv",
                    external_id=f"2611.0000{i}",
                    url=f"https://arxiv.org/abs/2611.0000{i}",
                    entity_key=f"arxiv:2611.0000{i}",
                    title=title,
                    text="A research result.",
                    fetched_at=ctx.now,
                    published_at=ctx.now - timedelta(days=3),
                )
                for i, title in enumerate(
                    ["Sparse attention for long documents", "Robot grasping from video"]
                )
            ]

    def registry(conn: sqlite3.Connection) -> Registry:
        collectors = {"fake": FakeCollector(), "arxiv": Papers("arxiv")}
        return Registry(conn, configs, collectors)

    deps = make_deps(
        recorder,
        FakeCollector(),
        registry_factory=registry,
        settings_loader=lambda: (settings, []),
    )
    run_once(trigger="test", deps=deps)
    [built] = recorder.digest_inputs
    assert len(built.stories) == 2
    assert all(s.sources[0].name != "arXiv" for s in built.stories)
    [paper] = built.papers
    assert paper.sources[0].url.startswith("https://arxiv.org/abs/")
    [notified] = recorder.notified
    assert paper.story_id not in {s.story_id for s in notified}

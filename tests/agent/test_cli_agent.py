"""CLI wiring for the agent loop (S05 T07): serve, watch, stories, glossary, status, stop."""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
import time
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest

from agentware import cli, paths
from agentware.agent.contracts import KEY_PAUSED, StatusSnapshot, status_file
from agentware.agent.status import StatusWriter
from agentware.collectors.base import CollectContext, SourceConfig
from agentware.models import Field, RawItem, Story
from agentware.store import connect, repo
from agentware.timeutil import utcnow
from agentware.trace.writer import read_events

REPO_SRC = Path(__file__).resolve().parents[2] / "src"


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_SRC) + os.pathsep + env.get("PYTHONPATH", "")
    return env


def test_help_lists_every_command() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "agentware", "--help"],
        capture_output=True,
        text=True,
        env=_env(),
        check=False,
    )
    assert result.returncode == 0
    for command in ("run", "serve", "watch", "stories", "glossary", "status", "stop", "resume"):
        assert command in result.stdout


def test_second_serve_exits_4(tmp_path: Path) -> None:
    """A real first `serve` in another process holds the lock; the second is refused."""
    env = _env()
    (Path(env["AGENTWARE_HOME"])).mkdir(parents=True, exist_ok=True)
    (Path(env["AGENTWARE_HOME"]) / "STOP").write_text("test", encoding="utf-8")  # no real runs
    first = subprocess.Popen(
        [sys.executable, "-m", "agentware", "serve", "--tick-s", "0.2", "--max-ticks", "40"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        lock = Path(env["AGENTWARE_HOME"]) / cli.SERVE_LOCK_NAME
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and not lock.with_suffix(".pid").exists():
            time.sleep(0.1)
        second = subprocess.run(
            [sys.executable, "-m", "agentware", "serve", "--max-ticks", "1"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert second.returncode == cli.EXIT_ALREADY_RUNNING
        # The venv launcher may sit between Popen and the real interpreter: any pid is fine.
        assert re.search(r"already running \(pid \d+\)", second.stderr), second.stderr
    finally:
        first.kill()
        first.wait(timeout=10)


def test_lock_is_free_again_after_release() -> None:
    lock = cli.ServeLock(paths.data_dir() / cli.SERVE_LOCK_NAME)
    assert lock.acquire()
    other = cli.ServeLock(lock.path)
    assert lock.holder_pid() == os.getpid()
    lock.release()
    assert other.acquire()
    other.release()


def test_serve_with_kill_switch_stays_alive_and_never_runs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["stop"])
    assert cli.serve(tick_s=0.01, max_ticks=3) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "Kill switch is active" in out and "Agentware stopped." in out
    with closing(connect()) as db:
        assert repo.list_runs(db) == []
    snap = cli.read_status(status_file())
    assert snap is not None and snap.state == "killed"


class OneItem:
    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        return [
            RawItem(
                source_id=ctx.config.id,
                external_id="1",
                url="https://example.org/llm",
                title="OpenAI releases a new open-weight large language model",
                text="A new large language model for reasoning.",
                fetched_at=ctx.now,
                published_at=ctx.now - timedelta(hours=1),
            )
        ]


def test_serve_runs_on_schedule_and_writes_digest(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], traces_path: Path
) -> None:
    monkeypatch.setattr(
        cli, "load_sources", lambda _f: [SourceConfig(id="fake:1", kind="fake", name="Fake")]
    )
    monkeypatch.setattr(cli, "default_collectors", lambda: {"fake": OneItem()})
    assert cli.serve(tick_s=0.01, max_ticks=2) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "run r_" in out and ": ok" in out
    with closing(connect()) as db:
        runs = repo.list_runs(db)
        assert len(runs) == 1  # the next run is interval_min away
        assert repo.get_setting(db, "agent.next_run_at")
    latest = paths.data_dir() / "digests" / "latest.md"
    assert latest.is_file()
    traces = [read_events(p) for p in sorted(traces_path.glob("run-*.jsonl"))]
    triggers = {e.get("trigger") for events in traces for e in events}
    assert "scheduled" in triggers and "serve" in triggers


def test_watch_once_without_status_file() -> None:
    buf = io.StringIO()
    assert cli.watch(once=True, interval=0.1, out=buf) == cli.EXIT_OK
    assert "agent not running" in buf.getvalue()


def test_watch_once_shows_running_step() -> None:
    writer = StatusWriter(status_file())
    writer.begin_run("r_demo")
    writer.update(step="collect", source="hackernews", items=12)
    buf = io.StringIO()
    cli.watch(once=True, interval=0.1, out=buf)
    line = buf.getvalue()
    assert "state running" in line and "step collect" in line and "source hackernews" in line
    assert "items 12" in line


def test_stale_running_status_is_not_running() -> None:
    old = utcnow() - timedelta(minutes=10)
    snap = StatusSnapshot(pid=1, state="running", updated_at=old)
    assert cli.status_line(snap, utcnow()) == "agent not running"


def _seed(db_path: Path | None = None) -> None:
    now = utcnow()
    with closing(connect()) as db:
        a = repo.create_story(db, Story(title="NLP story", first_seen_at=now, last_seen_at=now))
        b = repo.create_story(db, Story(title="Vision story", first_seen_at=now, last_seen_at=now))
        for sid, field, topic in ((a, Field.NLP, "New models"), (b, Field.CV, "Research")):
            story = repo.get_story(db, sid)
            assert story is not None
            story.fields = [field]
            story.topics = [topic]
            repo.update_story(db, story)
        repo.mark_read(db, b, at=now)


def test_stories_field_filter(capsys: pytest.CaptureFixture[str]) -> None:
    _seed()
    assert cli.main(["stories", "--field", "nlp"]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "NLP story" in out and "Vision story" not in out


def test_stories_topic_and_unread(capsys: pytest.CaptureFixture[str]) -> None:
    _seed()
    cli.main(["stories", "--topic", "research"])
    assert "Vision story" in capsys.readouterr().out
    cli.main(["stories", "--unread"])
    out = capsys.readouterr().out
    assert "NLP story" in out and "Vision story" not in out


def test_stories_bogus_field_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["stories", "--field", "Bogus"]) == cli.EXIT_USAGE
    assert "valid fields" in capsys.readouterr().err


def test_glossary_delegates(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["glossary"]) == 0
    assert "No terms." in capsys.readouterr().out
    assert cli.main(["glossary", "search", "decoding"]) == 0


def test_status_shows_paused_and_agent_state(capsys: pytest.CaptureFixture[str]) -> None:
    with closing(connect()) as db:
        repo.set_setting(db, KEY_PAUSED, "1")
    assert cli.main(["status"]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "Schedule:    PAUSED" in out and "agent not running" in out


def test_kill_switch_demo_stops_a_slow_run_within_2s(tmp_path: Path) -> None:
    """`agentware stop` from another process ends a run `killed` within 2 s."""
    script = tmp_path / "slow_run.py"
    script.write_text(
        "import sys, time\n"
        "from agentware import cli\n"
        "from agentware.collectors.base import SourceConfig\n"
        "from agentware.safety.killswitch import KillSwitch\n"
        "class Slow:\n"
        "    def fetch(self, ctx):\n"
        "        print('collecting', flush=True)\n"
        "        ks = KillSwitch()\n"
        "        for _ in range(600):\n"
        "            ks.check()  # what every gateway call does first\n"
        "            time.sleep(0.05)\n"
        "        return []\n"
        "cli.load_sources = lambda _f: [SourceConfig(id='slow:1', kind='slow', name='Slow')]\n"
        "cli.default_collectors = lambda: {'slow': Slow()}\n"
        "sys.exit(cli.main(['run', '--once']))\n",
        encoding="utf-8",
    )
    env = _env()
    proc = subprocess.Popen(
        [sys.executable, str(script)], stdout=subprocess.PIPE, text=True, env=env
    )
    assert proc.stdout is not None
    assert proc.stdout.readline().strip() == "collecting"
    stopped_at = time.monotonic()
    subprocess.run([sys.executable, "-m", "agentware", "stop"], env=env, check=True)
    code = proc.wait(timeout=15)
    took = time.monotonic() - stopped_at
    out = proc.stdout.read()
    assert code == cli.EXIT_KILLED, out
    assert took < 2.0 + 1.5  # 2 s budget + `agentware stop` process start-up
    assert "stopped by kill switch" in out

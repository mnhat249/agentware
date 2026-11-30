"""Command line: ``run --once``, ``serve``, ``watch``, ``stories``, ``glossary``, ``status``,
``stop``, ``resume``, ``summarize``, ``embed``.

One run is :func:`agentware.agent.runner.run_once`; ``serve`` (and ``run`` without
``--once``) puts it on the :class:`~agentware.agent.scheduler.Scheduler`.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import secrets
import sqlite3
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import IO, Any

from agentware import __version__, keys_cli, paths
from agentware.agent import runner
from agentware.agent.contracts import (
    KEY_NEXT_RUN_AT,
    KEY_PAUSED,
    StatusSnapshot,
    SummaryOutcome,
    status_file,
)
from agentware.agent.scheduler import Scheduler
from agentware.agent.status import StatusWriter, read_status
from agentware.collectors.registry import (
    CollectResult,
    Registry,
    default_collectors,
    load_sources,
)
from agentware.config import Settings, load_settings
from agentware.digest import write as write_digest
from agentware.keys import load_keys
from agentware.models import Field, RunStatus, SummaryStatus
from agentware.notify import make_sender, maybe_send
from agentware.pipeline import PipelineResult, embed
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.store import SchemaTooNewError, StoreLockedError, connect, repo
from agentware.summarize import Summarizer, SummaryResult
from agentware.timeutil import compact, from_iso, to_iso, utcnow
from agentware.tools.http import HttpGateway
from agentware.trace.writer import RunTrace

SECRET_ENV = ("GITHUB_TOKEN", "HF_TOKEN")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_KILLED = 3
EXIT_ALREADY_RUNNING = 4

SERVE_LOCK_NAME = "serve.lock"
_LOCK_OFFSET = 0


def new_run_id(started_at: datetime) -> str:
    return f"r_{compact(started_at)}_{secrets.token_hex(2)}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentware",
        description="Agentware - AI News Digest: collects AI news, merges duplicates, "
        "drops junk and writes short English summaries.",
    )
    parser.add_argument("--version", action="version", version=f"agentware {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    run = sub.add_parser("run", help="run the agent (without --once: the same as `serve`)")
    run.add_argument("--once", action="store_true", help="run one full cycle, then exit")
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="make no network calls; the run and its trace are still recorded",
    )
    run.add_argument(
        "--sources-only",
        action="store_true",
        help="only collect from the sources (no merging or summaries) and print per-source counts",
    )
    run.add_argument(
        "--source",
        action="append",
        metavar="ID",
        help="only this source id (repeatable), e.g. --source hackernews",
    )
    serve_cmd = sub.add_parser(
        "serve", help="keep running: one run every interval_min minutes (Ctrl+C to quit)"
    )
    for command in (run, serve_cmd):
        # Test and demo hooks, not shown in --help.
        command.add_argument("--tick-s", type=float, default=30.0, help=argparse.SUPPRESS)
        command.add_argument("--wake-grace-s", type=float, default=60.0, help=argparse.SUPPRESS)
        command.add_argument("--max-ticks", type=int, default=None, help=argparse.SUPPRESS)

    watch_cmd = sub.add_parser("watch", help="show the agent's live status (status.json)")
    watch_cmd.add_argument("--once", action="store_true", help="print the status once and exit")
    watch_cmd.add_argument("--interval", type=float, default=1.0, help="refresh every N seconds")

    stories = sub.add_parser("stories", help="list ranked stories of the last 7 days")
    stories.add_argument(
        "--field", help=f"only this AI field ({', '.join(f.value for f in Field)})"
    )
    stories.add_argument("--topic", help="only stories with this topic, e.g. 'New models'")
    stories.add_argument("--unread", action="store_true", help="only stories not read yet")
    stories.add_argument("--limit", type=int, default=20, help="at most N stories (default 20)")

    gloss = sub.add_parser(
        "glossary",
        help="the AI glossary: `glossary list [--status auto]` or `glossary search <text>`",
    )
    gloss.add_argument("args", nargs=argparse.REMAINDER, help="list [--status S] | search <text>")

    summ = sub.add_parser("summarize", help="summarize stored stories that have no summary yet")
    summ.add_argument(
        "--smoke",
        action="store_true",
        help="live check: summarize the top 3 stories and print them",
    )

    sub.add_parser("status", help="show the kill switch, schedule, sources and recent runs")
    sub.add_parser("stop", help="activate the kill switch (stops the current and next runs)")
    sub.add_parser("resume", help="clear the kill switch so runs can start again")
    emb = sub.add_parser("embed", help="manage the optional local embedding model (dedup)")
    emb.add_argument(
        "--download",
        action="store_true",
        help="download the embedding model (~67 MB) once; runs never download it",
    )
    ui = sub.add_parser("ui", help="open the reading window (needs the [ui] extra)")
    ui.add_argument("ui_args", nargs=argparse.REMAINDER, help="--large, --pin, --debug")
    keys_cli.register(sub)
    return parser


def _safe_console() -> None:
    """Never crash on a character the console cannot show (cp1252 consoles, pipes):
    keep each stream's encoding, replace what it cannot encode."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            # A detached or closed stream is left as it is.
            with contextlib.suppress(ValueError, OSError):
                reconfigure(errors="replace")


def main(argv: Sequence[str] | None = None) -> int:
    _safe_console()
    args = build_parser().parse_args(argv)
    command: str = args.command
    if command == "serve" or (command == "run" and not args.once):
        return serve(tick_s=args.tick_s, wake_grace_s=args.wake_grace_s, max_ticks=args.max_ticks)
    if command == "run":
        return run_once(
            dry_run=args.dry_run,
            sources_only=args.sources_only,
            only=set(args.source) if args.source else None,
        )
    if command == "watch":
        return watch(once=args.once, interval=args.interval)
    if command == "stories":
        return list_stories(
            field=args.field, topic=args.topic, unread=args.unread, limit=args.limit
        )
    if command == "glossary":
        return glossary(args.args)
    if command == "summarize":
        return summarize_stored(limit=3 if args.smoke else None)
    if command == "status":
        return show_status()
    if command == "stop":
        return stop()
    if command == "resume":
        return resume()
    if command == "embed":
        return embed_command(download=args.download)
    if command == "ui":
        from agentware.ui.shell import main as ui_main  # pywebview loads only for the window

        return ui_main(args.ui_args)
    if command == "keys":
        return keys_cli.handle(args)
    return EXIT_USAGE  # pragma: no cover - argparse rejects unknown commands


# --- wiring ---------------------------------------------------------------------------


def _gateway(
    conn: sqlite3.Connection, trace: RunTrace, killswitch: KillSwitch, settings: Settings
) -> HttpGateway:
    return runner.default_gateway(conn, trace, killswitch, settings)


def _registry(conn: sqlite3.Connection) -> Registry:
    """Built from this module's names so tests can swap the sources and collectors."""
    return Registry(conn, load_sources(paths.user_feeds_file()), default_collectors())


def _secrets() -> dict[str, str]:
    """Collector tokens only (GitHub, Hugging Face); AI keys go to the summarizer."""
    return {k: v for k, v in load_keys().items() if k in SECRET_ENV}


def runner_deps(**overrides: Any) -> runner.RunnerDeps:
    """The real wiring: digest file, notification policy, toast sender, sources."""
    values: dict[str, Any] = {
        "digest_writer": write_digest,
        "notifier": maybe_send,
        "toast_sender": make_sender(),
        "registry_factory": _registry,
        "refresh_reader_calendar": True,
        "secrets": _secrets,
    }
    values.update(overrides)
    return runner.RunnerDeps(**values)


def _summarize(
    conn: sqlite3.Connection,
    trace: RunTrace,
    killswitch: KillSwitch,
    gateway: HttpGateway,
    settings: Settings,
    keys: dict[str, str],
    story_ids: list[int],
    *,
    ambiguous: set[int] | None = None,
) -> tuple[SummaryResult, str]:
    summarizer = Summarizer(
        conn,
        http=gateway,
        trace=trace,
        killswitch=killswitch,
        settings=settings,
        keys=keys,
        now=utcnow(),
    )
    result = summarizer.run(story_ids, ambiguous=frozenset(ambiguous or set()))
    return result, summarizer.usage_line()


# --- console output -------------------------------------------------------------------


def _print_summary(result: SummaryResult, usage: str) -> None:
    reasons = Counter(result.pending.values())
    pending = "; ".join(f"{n}x {why}" for why, n in reasons.most_common(3))
    sources = ", ".join(f"{k} {v}" for k, v in result.text_sources.most_common()) or "none"
    print(
        f"\nsummaries: {len(result.done)} done, {len(result.pending)} pending"
        f"{f' ({pending})' if pending else ''}, {len(result.failed)} failed"
        f" | not AI: {len(result.not_ai)} | article text: {sources}"
    )
    if result.new_terms:
        print(f"new glossary terms: {', '.join(result.new_terms)}")
    for note in result.notes:
        print(f"note: {note}")
    print(usage)


def _print_outcome_summary(summary: SummaryOutcome) -> None:
    if not summary.available:
        reason = next(iter(summary.pending.values()), "summarizer not installed")
        print(f"\nSummaries: not available ({reason})")
        return
    reasons = Counter([*summary.pending.values(), *summary.failed.values()])
    why = "; ".join(f"{n}x {r}" for r, n in reasons.most_common(3))
    pending = len(summary.pending) + len(summary.failed)
    print(
        f"\nSummaries: {len(summary.done)} done, {pending} pending"
        f"{f' ({why})' if why else ''} | not AI: {len(summary.not_ai)}"
    )
    if summary.new_terms:
        print(f"new glossary terms: {', '.join(t.term for t in summary.new_terms)}")
    if summary.usage_line:
        print(summary.usage_line)


def _print_collect(result: CollectResult) -> None:
    print(f"{'source':<38} {'result':<8} {'items':>5} {'ms':>6}  note")
    for run in result.runs:
        print(
            f"{run.source_id:<38} {run.outcome:<8} {len(run.items):>5} {run.ms:>6}  "
            f"{run.message or ''}"
        )
    print(
        f"{len(result.items)} items from {result.count('ok')} sources "
        f"({result.count('error')} failed, {result.count('skipped')} skipped)"
    )


def _print_pipeline(conn: sqlite3.Connection, result: PipelineResult, *, top: int = 10) -> None:
    drops = ", ".join(f"{k} {v}" for k, v in result.drops.most_common()) or "none"
    merges = ", ".join(f"{k} {v}" for k, v in result.merges.most_common()) or "none"
    print(
        f"\nprocessed {result.processed} -> dropped {result.dropped} ({drops}) | "
        f"probation {result.probation} | promoted {result.promoted} -> "
        f"merged {result.merged} ({merges}) -> stories: {len(result.created)} new, "
        f"{len(result.updated)} updated"
    )
    names = {s.source_id: s.name for s in repo.list_source_statuses(conn)}
    print(f"\nTop {top} stories:")
    for position, ranked in enumerate(result.ranked[:top], start=1):
        story = repo.get_story(conn, ranked.story_id)
        if story is None:
            continue
        sources = sorted(
            {
                names.get(s.source_id, s.source_id)
                for s in repo.list_story_sources(conn, story.id or 0)
            }
        )
        label = "" if story.label.value == "none" else f"[{story.label.value.upper()}] "
        fields = f" ({' | '.join(f.value for f in story.fields)})" if story.fields else ""
        summary = repo.get_summary(conn, story.id or 0)
        title = summary.title_en if summary and summary.title_en else story.title
        print(f"{position:>2}. {label}{title[:90]}{fields}")
        if summary and summary.intro:
            print(f"    {summary.intro}")
        elif summary and summary.reason:
            print(f"    (no summary: {summary.reason})")
        print(f"    score {ranked.score:.4f} | seen in {len(sources)}: {', '.join(sources)[:100]}")


# --- run --once -----------------------------------------------------------------------


def run_once(
    *,
    dry_run: bool,
    sources_only: bool = False,
    only: set[str] | None = None,
    trigger: str = "cli",
) -> int:
    """One cycle through the runner, with console output; returns the exit code."""
    outcome = runner.run_once(
        trigger=trigger,
        dry_run=dry_run,
        sources_only=sources_only,
        only=only,
        deps=runner_deps(),
    )
    if outcome.trace_path is None and outcome.status is RunStatus.FAILED:
        print(f"error: {outcome.error}", file=sys.stderr)  # the store could not be opened
        return EXIT_ERROR
    trace_note = str(outcome.trace_path) if outcome.trace_path else "(trace kept in memory only)"
    if outcome.status is RunStatus.OK and outcome.collected is not None:
        _print_collect(outcome.collected)
        if outcome.processed is not None:
            if outcome.summary is not None:
                _print_outcome_summary(outcome.summary)
            with closing(connect()) as conn:
                _print_pipeline(conn, outcome.processed)

    if outcome.status is RunStatus.KILLED:
        print(f"Run {outcome.run_id} stopped by kill switch. Run `agentware resume` to allow runs.")
        print(f"Trace: {trace_note}")
        return EXIT_KILLED
    if outcome.status is RunStatus.FAILED:
        print(f"Run {outcome.run_id} failed; see the trace: {trace_note}", file=sys.stderr)
        return EXIT_ERROR
    label = " (dry run)" if dry_run else " (sources only)" if sources_only else ""
    print(f"Run {outcome.run_id} finished: {outcome.status.value}{label}")
    if outcome.digest_path is not None:
        print(f"Digest: {outcome.digest_path}")
    print(f"Trace: {trace_note}")
    return EXIT_OK


# --- serve ----------------------------------------------------------------------------


class ServeLock:
    """``<data dir>/serve.lock``: one ``serve`` per data dir (S08 adds a named mutex).

    The OS releases the lock when the process dies, so a crash never blocks the next start.
    The holder's pid goes to ``serve.pid`` (a locked file cannot be read on Windows).
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.pid_path = path.with_suffix(".pid")
        self._fd: int | None = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            _lock_byte(fd)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        with contextlib.suppress(OSError):
            self.pid_path.write_text(str(os.getpid()), encoding="ascii")
        return True

    def holder_pid(self) -> int | None:
        try:
            text = self.pid_path.read_text(encoding="ascii").strip()
        except (OSError, UnicodeDecodeError):
            return None
        return int(text) if text.isdigit() else None

    def release(self) -> None:
        if self._fd is None:
            return
        with contextlib.suppress(OSError):
            self.pid_path.unlink()
        with contextlib.suppress(OSError):
            _unlock_byte(self._fd)
        with contextlib.suppress(OSError):
            os.close(self._fd)
        self._fd = None


def _lock_byte(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, _LOCK_OFFSET)


def _unlock_byte(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.lockf(fd, fcntl.LOCK_UN, 1, _LOCK_OFFSET)


def _print_run_line(outcome: runner.RunOutcome) -> None:
    counts = outcome.counts
    digest = f" - digest {outcome.digest_path}" if outcome.digest_path else ""
    print(
        f"[{to_iso(utcnow(), timespec='seconds')}] run {outcome.run_id}: "
        f"{outcome.status.value} - {counts.get('items', 0)} items, "
        f"{counts.get('stories', 0)} stories, {counts.get('summarized', 0)} summarized, "
        f"{counts.get('notified', 0)} toasts{digest}",
        flush=True,
    )


def _tick_sleeper(
    tick_s: float, max_ticks: int | None, stop: Callable[[], None]
) -> Callable[[float], None]:
    """``time.sleep``; with ``max_ticks`` (tests, demos) the loop ends after N ticks."""
    ticks = 0

    def sleep(seconds: float) -> None:
        nonlocal ticks
        if max_ticks is not None and seconds == tick_s:
            ticks += 1
            if ticks >= max_ticks:
                stop()
                return
        time.sleep(seconds)

    return sleep


def serve(*, tick_s: float = 30.0, wake_grace_s: float = 60.0, max_ticks: int | None = None) -> int:
    """Run on a schedule until Ctrl+C. The kill switch halts runs; the process stays up."""
    lock = ServeLock(paths.data_dir() / SERVE_LOCK_NAME)
    if not lock.acquire():
        pid = lock.holder_pid()
        print(f"Agentware is already running (pid {pid or '?'}).", file=sys.stderr)
        return EXIT_ALREADY_RUNNING
    try:
        killswitch = KillSwitch()
        writer = StatusWriter(status_file())
        settings, _ = load_settings()
        deps = runner_deps(killswitch=killswitch, status_writer=writer)
        started = utcnow()
        with RunTrace.open(
            paths.traces_dir(),
            run_id=f"serve_{compact(started)}_{secrets.token_hex(2)}",
            started_at=started,
            fallback_dir=paths.fallback_traces_dir(),
        ) as trace:
            trace.emit(
                "serve",
                "run_start",
                trigger="serve",
                version=__version__,
                interval_min=settings.interval_min,
                pid=os.getpid(),
            )

            def run(trigger: str) -> runner.RunOutcome:
                outcome = runner.run_once(trigger=trigger, deps=deps)
                _print_run_line(outcome)
                return outcome

            def publish(snapshot: StatusSnapshot) -> None:
                writer.update(
                    state=snapshot.state, step=None, source=None, next_run_at=snapshot.next_run_at
                )

            scheduler: Scheduler | None = None

            def halt() -> None:
                if scheduler is not None:
                    scheduler.stop()

            scheduler = Scheduler(
                run,
                connect,
                killswitch,
                sleep=_tick_sleeper(tick_s, max_ticks, halt),
                tick_s=tick_s,
                wake_grace_s=wake_grace_s,
                trace=trace,
                status_writer=publish,
                status_reader=lambda: writer.snapshot,
            )
            print(
                f"Agentware is running (pid {os.getpid()}): one run every "
                f"{settings.interval_min} min. Ctrl+C quits, `agentware stop` halts runs, "
                "`agentware watch` shows live status.",
                flush=True,
            )
            if killswitch.is_stopped():
                print("Kill switch is active: no runs until `agentware resume`.", flush=True)
            scheduler.run_forever()
            trace.emit("serve", "run_end", status="ok")
        if not killswitch.is_stopped():
            writer.update(state="idle", step=None, source=None)
    finally:
        lock.release()
    print("Agentware stopped.")
    return EXIT_OK


# --- watch / stories / glossary -------------------------------------------------------


def status_line(snapshot: StatusSnapshot | None, now: datetime) -> str:
    if snapshot is None or snapshot.is_stale(now):
        return "agent not running"
    parts = [f"state {snapshot.state}"]
    if snapshot.state == "running":
        parts += [f"run {snapshot.run_id}", f"step {snapshot.step or '-'}"]
        if snapshot.source:
            parts.append(f"source {snapshot.source}")
        parts += [f"items {snapshot.items}", f"LLM calls {snapshot.llm_calls}"]
    if snapshot.usage:
        parts.append("usage " + ", ".join(f"{k} {v}" for k, v in sorted(snapshot.usage.items())))
    if snapshot.next_run_at is not None:
        parts.append(f"next run {to_iso(snapshot.next_run_at, timespec='seconds')}")
    if snapshot.last_error:
        parts.append(f"last error: {snapshot.last_error}")
    return " | ".join(parts)


def watch(*, once: bool, interval: float, out: IO[str] | None = None) -> int:
    """Print ``status.json`` whenever it changes, until Ctrl+C."""
    stream = out or sys.stdout
    path = status_file()
    last: str | None = None
    try:
        while True:
            line = status_line(read_status(path), utcnow())
            if line != last:
                print(f"[{to_iso(utcnow(), timespec='seconds')}] {line}", file=stream, flush=True)
                last = line
            if once:
                return EXIT_OK
            time.sleep(max(0.1, interval))
    except KeyboardInterrupt:
        return EXIT_OK


def parse_field(value: str) -> Field | None:
    wanted = value.strip().lower()
    for field in Field:
        if wanted in (field.value.lower(), field.name.lower()):
            return field
    return None


def list_stories(*, field: str | None, topic: str | None, unread: bool, limit: int) -> int:
    wanted: Field | None = None
    if field is not None:
        wanted = parse_field(field)
        if wanted is None:
            valid = ", ".join(f.value for f in Field)
            print(f"error: unknown field {field!r}; valid fields: {valid}", file=sys.stderr)
            return EXIT_USAGE
    try:
        conn = connect()
    except (StoreLockedError, SchemaTooNewError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    shown = 0
    with closing(conn):
        for story in repo.stories_seen_since(conn, since=utcnow() - timedelta(days=7)):
            if shown >= max(0, limit):
                break
            sid = story.id or 0
            if wanted is not None and wanted not in story.fields:
                continue
            if topic and topic.strip().lower() not in {t.lower() for t in story.topics}:
                continue
            if unread and repo.get_user_state(conn, sid).read_at is not None:
                continue
            shown += 1
            summary = repo.get_summary(conn, sid)
            done = summary is not None and summary.status is SummaryStatus.DONE
            title = summary.title_en if summary is not None and done and summary.title_en else None
            label = "" if story.label.value == "none" else f"[{story.label.value.upper()}] "
            fields = " · ".join(f.value for f in story.fields) or "-"
            if done:
                state = "summary done"
            else:
                state = (
                    f"no summary ({summary.reason if summary and summary.reason else 'pending'})"
                )
            print(f"{shown:>2}. {label}{(title or story.title)[:100]}")
            print(f"    #{sid} | {fields} | score {story.score:.4f} | {state}")
    if shown == 0:
        print("No stories match.")
    return EXIT_OK


def glossary(argv: Sequence[str]) -> int:
    from agentware.glossary.__main__ import main as glossary_main

    try:
        return glossary_main(list(argv) or ["list"])
    except SystemExit as exc:  # argparse inside the glossary CLI (bad arguments, --help)
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE


# --- other commands -------------------------------------------------------------------


def summarize_stored(*, limit: int | None) -> int:
    """Summarize the best-ranked stored stories that have no summary (``--smoke``: 3)."""
    settings, _ = load_settings()
    keys = load_keys()
    if not any(keys.get(k) for k in ("GEMINI_API_KEY", "GROQ_API_KEY")):
        print(
            "No AI key found. Put GEMINI_API_KEY (and optionally GROQ_API_KEY) in .env, or set "
            "it as an environment variable, then try again.",
            file=sys.stderr,
        )
        return EXIT_ERROR
    killswitch = KillSwitch()
    started = utcnow()
    run_id = new_run_id(started)
    with (
        closing(connect()) as conn,
        RunTrace.open(
            paths.traces_dir(),
            run_id=run_id,
            started_at=started,
            fallback_dir=paths.fallback_traces_dir(),
        ) as trace,
    ):
        trace.emit("run", "run_start", trigger="cli_summarize", smoke=limit is not None)
        ranked = [s.id for s in repo.stories_seen_since(conn, since=started - timedelta(days=7))]
        todo = repo.story_ids_without_done_summary(conn, [s for s in ranked if s is not None])
        if limit is not None:
            todo = todo[:limit]
            settings.summarize.max_stories_per_run = limit
        status = "ok"
        try:
            with _gateway(conn, trace, killswitch, settings) as gateway:
                result, usage = _summarize(conn, trace, killswitch, gateway, settings, keys, todo)
        except KillSwitchTriggered as exc:
            trace.emit("run", "error", error="KillSwitchTriggered", message=str(exc))
            trace.emit("run", "run_end", status="killed")
            print("Stopped by kill switch.")
            return EXIT_KILLED
        trace.emit(
            "run", "run_end", status=status, done=len(result.done), pending=len(result.pending)
        )
        for story_id in todo:
            story = repo.get_story(conn, story_id)
            summary = repo.get_summary(conn, story_id)
            if story is None or summary is None:
                continue
            print(f"\n- {summary.title_en or story.title}")
            if summary.status.value == "done":
                print(
                    f"  {summary.intro}\n  What's new: {summary.whats_new}\n"
                    f"  What it's for: {summary.what_for}"
                )
                print(f"  ({summary.model})")
            else:
                print(f"  {summary.status.value}: {summary.reason}")
        _print_summary(result, usage)
        print(f"Trace: {trace.path}")
    return EXIT_OK if result.done or not todo else EXIT_ERROR


def _parse_iso(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return from_iso(raw)
    except (TypeError, ValueError):
        return None


def show_status() -> int:
    killswitch = KillSwitch()
    try:
        conn = connect()
    except (StoreLockedError, SchemaTooNewError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    with closing(conn):
        sources = repo.list_source_statuses(conn)
        runs = repo.list_runs(conn, limit=5)
        paused = repo.get_setting(conn, KEY_PAUSED) == "1"
        next_run = _parse_iso(repo.get_setting(conn, KEY_NEXT_RUN_AT))
    snapshot = read_status(status_file())

    print(f"Agentware {__version__}")
    print(f"  Data dir:    {paths.data_dir()}")
    print(f"  Traces dir:  {paths.traces_dir()}")
    if killswitch.is_stopped():
        print("  Kill switch: ACTIVE - runs are blocked (`agentware resume` to clear)")
    else:
        print("  Kill switch: off")
    print(f"  Agent:       {status_line(snapshot, utcnow())}")
    schedule = "PAUSED" if paused else "on"
    if next_run is not None:
        schedule += f", next run {to_iso(next_run, timespec='seconds')}"
    print(f"  Schedule:    {schedule}")

    print("Sources:")
    if not sources:
        print("  none registered yet")
    for src in sources:
        last_ok = to_iso(src.last_ok_at, timespec="seconds") if src.last_ok_at else "never"
        line = (
            f"  {src.source_id:<24} {src.state.value:<7} last ok {last_ok}, "
            f"{src.last_item_count} items"
        )
        if src.last_error:
            line += f" - {src.last_error}"
        print(line)

    print("Recent runs:")
    if not runs:
        print("  none yet")
    for run in runs:
        took = ""
        if run.finished_at is not None:
            took = f" {(run.finished_at - run.started_at).total_seconds():.1f}s"
        print(
            f"  {run.id}  {to_iso(run.started_at, timespec='seconds')}  "
            f"{run.status.value}{took}  {run.trace_file or ''}"
        )
    return EXIT_OK


def stop() -> int:
    killswitch = KillSwitch()
    killswitch.stop("agentware stop")
    print(f"Kill switch activated ({killswitch.stop_file}). Running and new runs will stop.")
    return EXIT_OK


def embed_command(*, download: bool) -> int:
    if not download:
        print(
            f"Embedding model cache: {embed.model_cache_dir()}\n"
            "Use `agentware embed --download` to fetch the model (needs `agentware[embed]`)."
        )
        return EXIT_OK
    try:
        target = embed.download_model()
    except ImportError:
        print(
            'error: fastembed is not installed; run `pip install -e ".[embed]"` first',
            file=sys.stderr,
        )
        return EXIT_ERROR
    except Exception as exc:  # network down, disk full, bad cache ...
        print(f"error: model download failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(f"Embedding model {embed.MODEL_NAME} saved in {target}")
    return EXIT_OK


def resume() -> int:
    removed = KillSwitch().resume()
    print("Kill switch cleared." if removed else "Kill switch was not active.")
    return EXIT_OK

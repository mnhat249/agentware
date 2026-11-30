"""Command line: ``agentware run --once [--dry-run]``, ``status``, ``stop``, ``resume``.

The single-run cycle lives here until S05 moves it to ``agent/runner.py`` and adds
``serve`` and ``watch``.
"""

from __future__ import annotations

import argparse
import secrets
import sys
from collections.abc import Sequence
from contextlib import closing
from datetime import datetime

from agentware import __version__, paths
from agentware.config import load_settings
from agentware.models import RunStatus
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.store import SchemaTooNewError, StoreLockedError, connect, repo
from agentware.timeutil import compact, to_iso, utcnow
from agentware.trace.writer import RunTrace

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_KILLED = 3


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

    run = sub.add_parser("run", help="run the agent")
    run.add_argument("--once", action="store_true", help="run one full cycle, then exit")
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="make no network calls; the run and its trace are still recorded",
    )

    sub.add_parser("status", help="show the kill switch, sources and recent runs")
    sub.add_parser("stop", help="activate the kill switch (stops the current and next runs)")
    sub.add_parser("resume", help="clear the kill switch so runs can start again")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    command: str = args.command
    if command == "run":
        if not args.once:
            print(
                "error: scheduled mode arrives in S05; use `agentware run --once`",
                file=sys.stderr,
            )
            return EXIT_USAGE
        return run_once(dry_run=args.dry_run)
    if command == "status":
        return show_status()
    if command == "stop":
        return stop()
    if command == "resume":
        return resume()
    return EXIT_USAGE  # pragma: no cover - argparse rejects unknown commands


def run_once(*, dry_run: bool, trigger: str = "cli") -> int:
    """One cycle: start trace, check the kill switch, (collect...), finish trace."""
    settings, warnings = load_settings()
    killswitch = KillSwitch()
    started = utcnow()
    run_id = new_run_id(started)
    try:
        conn = connect()
    except (StoreLockedError, SchemaTooNewError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    status = RunStatus.RUNNING
    counts = {"sources": 0, "items": 0, "stories": 0}
    with (
        closing(conn),
        RunTrace.open(
            paths.traces_dir(),
            run_id=run_id,
            started_at=started,
            fallback_dir=paths.fallback_traces_dir(),
        ) as trace,
    ):
        repo.start_run(
            conn,
            run_id,
            started_at=started,
            trace_file=str(trace.path) if trace.path else None,
        )
        trace.emit(
            "run",
            "run_start",
            trigger=trigger,
            dry_run=dry_run,
            version=__version__,
            interval_min=settings.interval_min,
        )
        for warning in warnings:
            trace.emit("config", "warning", message=warning)
        try:
            killswitch.check()
            # S02 wires the collectors in here, S03 the pipeline, S04 the summaries.
            reason = (
                "dry run: no network calls"
                if dry_run
                else "no collectors are registered yet (added in S02)"
            )
            trace.emit("collect", "decision", decision="skip", reason=reason)
            status = RunStatus.OK
        except KillSwitchTriggered as exc:
            status = RunStatus.KILLED
            trace.emit("run", "error", error="KillSwitchTriggered", message=str(exc))
        except Exception as exc:  # recorded in the trace, never swallowed silently
            status = RunStatus.FAILED
            trace.emit("run", "error", error=type(exc).__name__, message=str(exc))
        finally:
            finished = utcnow()
            repo.finish_run(conn, run_id, status=status, finished_at=finished, counts=counts)
            trace.emit(
                "run",
                "run_end",
                status=status.value,
                counts=counts,
                ms=int((finished - started).total_seconds() * 1000),
            )
        trace_note = str(trace.path) if trace.path else "(trace kept in memory only)"

    if status is RunStatus.KILLED:
        print(f"Run {run_id} stopped by kill switch. Run `agentware resume` to allow runs.")
        print(f"Trace: {trace_note}")
        return EXIT_KILLED
    if status is RunStatus.FAILED:
        print(f"Run {run_id} failed; see the trace: {trace_note}", file=sys.stderr)
        return EXIT_ERROR
    label = " (dry run)" if dry_run else ""
    print(f"Run {run_id} finished: {status.value}{label}")
    print(f"Trace: {trace_note}")
    return EXIT_OK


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

    print(f"Agentware {__version__}")
    print(f"  Data dir:    {paths.data_dir()}")
    print(f"  Traces dir:  {paths.traces_dir()}")
    if killswitch.is_stopped():
        print("  Kill switch: ACTIVE - runs are blocked (`agentware resume` to clear)")
    else:
        print("  Kill switch: off")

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


def resume() -> int:
    removed = KillSwitch().resume()
    print("Kill switch cleared." if removed else "Kill switch was not active.")
    return EXIT_OK

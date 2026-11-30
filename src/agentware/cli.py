"""Command line: ``agentware run --once [--dry-run]``, ``status``, ``stop``, ``resume``.

The single-run cycle lives here until S05 moves it to ``agent/runner.py`` and adds
``serve`` and ``watch``.
"""

from __future__ import annotations

import argparse
import contextlib
import secrets
import sqlite3
import sys
from collections import Counter
from collections.abc import Sequence
from contextlib import closing
from datetime import datetime, timedelta

from agentware import __version__, paths, pipeline
from agentware.collectors.registry import (
    CollectResult,
    Registry,
    default_collectors,
    load_sources,
)
from agentware.config import Settings, load_settings
from agentware.keys import load_keys
from agentware.models import RunStatus
from agentware.pipeline import PipelineResult, embed
from agentware.pipeline.embed import load_embedder
from agentware.pipeline.rank import rank_stories
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.store import SchemaTooNewError, StoreLockedError, connect, repo
from agentware.summarize import Summarizer, SummaryResult
from agentware.timeutil import compact, to_iso, utcnow
from agentware.tools.cache import HttpCache
from agentware.tools.http import HttpGateway
from agentware.trace.writer import RunTrace

SECRET_ENV = ("GITHUB_TOKEN", "HF_TOKEN")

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

    summ = sub.add_parser("summarize", help="summarize stored stories that have no summary yet")
    summ.add_argument(
        "--smoke",
        action="store_true",
        help="live check: summarize the top 3 stories and print them",
    )

    sub.add_parser("status", help="show the kill switch, sources and recent runs")
    sub.add_parser("stop", help="activate the kill switch (stops the current and next runs)")
    sub.add_parser("resume", help="clear the kill switch so runs can start again")
    emb = sub.add_parser("embed", help="manage the optional local embedding model (dedup)")
    emb.add_argument(
        "--download",
        action="store_true",
        help="download the embedding model (~67 MB) once; runs never download it",
    )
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
    if command == "run":
        if not args.once:
            print(
                "error: scheduled mode arrives in S05; use `agentware run --once`",
                file=sys.stderr,
            )
            return EXIT_USAGE
        return run_once(
            dry_run=args.dry_run,
            sources_only=args.sources_only,
            only=set(args.source) if args.source else None,
        )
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
    return EXIT_USAGE  # pragma: no cover - argparse rejects unknown commands


def _gateway(
    conn: sqlite3.Connection, trace: RunTrace, killswitch: KillSwitch, settings: Settings
) -> HttpGateway:
    http = settings.http
    return HttpGateway(
        allow_private_hosts=http.allow_private_hosts,
        killswitch=killswitch,
        trace=trace,
        cache=HttpCache(conn),
        timeout_s=http.timeout_s,
        retries=http.retries,
        backoff_base_s=http.backoff_base_s,
        max_retry_after_s=http.max_retry_after_s,
        max_body_bytes=http.max_body_bytes,
    )


def _collect(
    conn: sqlite3.Connection,
    trace: RunTrace,
    killswitch: KillSwitch,
    gateway: HttpGateway,
    keys: dict[str, str],
    *,
    only: set[str] | None,
) -> CollectResult:
    registry = Registry(conn, load_sources(paths.user_feeds_file()), default_collectors())
    if only:
        unknown = only - {s.id for s in registry.sources}
        if unknown:
            raise ValueError(f"unknown source id(s): {', '.join(sorted(unknown))}")
    return registry.collect_all(
        http=gateway,
        trace=trace,
        killswitch=killswitch,
        now=utcnow(),
        force=True,  # a CLI run is "Run now": intervals are ignored, pauses are not
        secrets={k: v for k, v in keys.items() if k in SECRET_ENV},
        only=only,
    )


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


def run_once(
    *,
    dry_run: bool,
    sources_only: bool = False,
    only: set[str] | None = None,
    trigger: str = "cli",
) -> int:
    """One cycle: start trace, check the kill switch, collect, (S03+: process), finish."""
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
    counts = {"sources": 0, "sources_failed": 0, "items": 0, "stories": 0}
    collected: CollectResult | None = None
    processed: PipelineResult | None = None
    summarized: SummaryResult | None = None
    usage = ""
    killswitch.start_watcher()  # `agentware stop` from another terminal cancels this run
    with (
        closing(conn),
        RunTrace.open(
            paths.traces_dir(),
            run_id=run_id,
            started_at=started,
            fallback_dir=paths.fallback_traces_dir(),
        ) as trace,
    ):
        run_recorded = False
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
            # Inside the try: a locked or broken DB fails the run cleanly (trace + message).
            repo.start_run(
                conn,
                run_id,
                started_at=started,
                trace_file=str(trace.path) if trace.path else None,
            )
            run_recorded = True
            killswitch.check()
            if dry_run:
                trace.emit(
                    "collect", "decision", decision="skip", reason="dry run: no network calls"
                )
            else:
                keys = load_keys()
                with _gateway(conn, trace, killswitch, settings) as gateway:
                    collected = _collect(conn, trace, killswitch, gateway, keys, only=only)
                    counts["sources"] = collected.count("ok")
                    counts["sources_failed"] = collected.count("error")
                    counts["items"] = len(collected.items)
                    if not sources_only:
                        killswitch.check()
                        now = utcnow()
                        processed = pipeline.process(
                            collected.items,
                            conn=conn,
                            trace=trace,
                            now=now,
                            settings=settings,
                            embedder=load_embedder(trace),
                        )
                        counts["dropped"] = processed.dropped
                        counts["stories_new"] = len(processed.created)
                        killswitch.check()
                        summarized, usage = _summarize(
                            conn,
                            trace,
                            killswitch,
                            gateway,
                            settings,
                            keys,
                            processed.stories_needing_summary,
                            ambiguous=processed.ambiguous_story_ids,
                        )
                        counts["summaries_done"] = len(summarized.done)
                        counts["summaries_pending"] = len(summarized.pending)
                        # Importance from the summaries feeds the ranking.
                        processed.ranked = rank_stories(conn, now=utcnow(), weights=settings.rank)
                        counts["stories"] = len(processed.ranked)
                        # Never raises: a failed cleanup/backup is traced, the run stays OK.
                        pipeline.maintenance(
                            conn,
                            trace=trace,
                            now=now,
                            settings=settings,
                            backups_dir=paths.backups_dir(),
                        )
            status = RunStatus.OK
        except KillSwitchTriggered as exc:
            status = RunStatus.KILLED
            trace.emit("run", "error", error="KillSwitchTriggered", message=str(exc))
        except Exception as exc:  # recorded in the trace, never swallowed silently
            status = RunStatus.FAILED
            trace.emit("run", "error", error=type(exc).__name__, message=str(exc))
        finally:
            killswitch.stop_watcher()
            finished = utcnow()
            if run_recorded:
                try:
                    repo.finish_run(
                        conn, run_id, status=status, finished_at=finished, counts=counts
                    )
                except sqlite3.Error as exc:
                    if status is RunStatus.OK:  # a killed run stays KILLED
                        status = RunStatus.FAILED
                    trace.emit("run", "error", error=type(exc).__name__, message=str(exc))
            trace.emit(
                "run",
                "run_end",
                status=status.value,
                counts=counts,
                ms=int((finished - started).total_seconds() * 1000),
            )
        trace_note = str(trace.path) if trace.path else "(trace kept in memory only)"
        if status is RunStatus.OK and collected is not None:
            _print_collect(collected)
            if processed is not None:
                if summarized is not None:
                    _print_summary(summarized, usage)
                _print_pipeline(conn, processed)

    if status is RunStatus.KILLED:
        print(f"Run {run_id} stopped by kill switch. Run `agentware resume` to allow runs.")
        print(f"Trace: {trace_note}")
        return EXIT_KILLED
    if status is RunStatus.FAILED:
        print(f"Run {run_id} failed; see the trace: {trace_note}", file=sys.stderr)
        return EXIT_ERROR
    label = " (dry run)" if dry_run else " (sources only)" if sources_only else ""
    print(f"Run {run_id} finished: {status.value}{label}")
    print(f"Trace: {trace_note}")
    return EXIT_OK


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

"""One agent run: collect → pipeline → summarize → maintenance → digest → notify.

Every step after the pipeline is isolated: a failure is traced as ``error`` and the run goes
on (a summarizer failure still gives a digest, a digest failure still lets notify run). The
run is ``failed`` only when starting the run, collecting or the pipeline raised. The kill
switch stops everything: status ``killed``, no digest, no notify, ``run_end`` still written.
"""

from __future__ import annotations

import inspect
import secrets
import sqlite3
from collections.abc import Callable, Mapping
from contextlib import ExitStack, closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from agentware import __version__, paths, pipeline
from agentware.agent.contracts import (
    DigestInput,
    DigestSource,
    DigestStory,
    DigestWriter,
    Notifier,
    RunContext,
    Summarizer,
    SummaryOutcome,
    ToastSender,
    digest_dir,
    status_file,
)
from agentware.agent.status import StatusTrace, StatusWriter
from agentware.agent.summarize_seam import DEFAULT_PENDING, summarize_step, summarizer_error
from agentware.collectors.registry import (
    CollectResult,
    Registry,
    default_collectors,
    load_sources,
)
from agentware.config import Settings, load_settings
from agentware.keys import load_keys
from agentware.learn import deadlines, queue, review
from agentware.learn.state import trim_history
from agentware.models import RunStatus, Story, SummaryStatus
from agentware.notify.policy import maybe_review_reminder
from agentware.pipeline import PipelineResult
from agentware.pipeline.embed import Embedder, load_embedder
from agentware.pipeline.rank import Ranked, rank_stories
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.store import SchemaTooNewError, StoreLockedError, connect, repo
from agentware.timeutil import compact, utcnow
from agentware.tools.cache import HttpCache
from agentware.tools.http import HttpGateway
from agentware.trace.writer import RunTrace, TraceSink

SECRET_ENV = ("GITHUB_TOKEN", "HF_TOKEN")

T = TypeVar("T")


def new_run_id(started_at: datetime) -> str:
    return f"r_{compact(started_at)}_{secrets.token_hex(2)}"


def env_secrets() -> dict[str, str]:
    """Optional collector tokens (GitHub, Hugging Face): environment, then ``.env``."""
    keys = load_keys(SECRET_ENV)
    return {k: v for k, v in keys.items() if v.strip()}


def default_registry(conn: sqlite3.Connection) -> Registry:
    return Registry(conn, load_sources(paths.user_feeds_file()), default_collectors())


def default_gateway(
    conn: sqlite3.Connection, trace: TraceSink, killswitch: KillSwitch, settings: Settings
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


def default_embedder(trace: TraceSink) -> Embedder | None:
    """``load_embedder(trace)`` when it takes the trace (F02), else ``load_embedder()``."""
    loader: Callable[..., Embedder | None] = load_embedder
    try:
        takes_trace = bool(inspect.signature(loader).parameters)
    except (TypeError, ValueError):
        takes_trace = False
    return loader(trace) if takes_trace else loader()


@dataclass
class RunnerDeps:
    """Everything the runner talks to; all injectable for tests and for ``serve``.

    ``digest_writer`` / ``notifier`` / ``toast_sender`` left as None skip that step (traced
    as a ``decision``); the CLI wires the real ones from ``digest`` and ``notify``.

    ``serve`` must pass ONE shared :class:`StatusWriter` as ``status_writer`` (the same one
    the scheduler uses), so ``next_run_at`` and the paused state survive every run. Left
    as None, each run makes its own writer seeded from the existing ``status.json``.
    """

    summarizer: Summarizer = summarize_step
    digest_writer: DigestWriter | None = None
    notifier: Notifier | None = None
    toast_sender: ToastSender | None = None
    embedder_loader: Callable[[TraceSink], Embedder | None] = default_embedder
    clock: Callable[[], datetime] = utcnow
    killswitch: KillSwitch | None = None
    status_writer: StatusWriter | None = None
    connect: Callable[[], sqlite3.Connection] = connect
    settings_loader: Callable[[], tuple[Settings, list[str]]] = load_settings
    registry_factory: Callable[[sqlite3.Connection], Registry] = default_registry
    gateway_factory: Callable[
        [sqlite3.Connection, TraceSink, KillSwitch, Settings], HttpGateway
    ] = default_gateway
    secrets: Callable[[], Mapping[str, str]] = env_secrets
    data_dir: Callable[[], Path] = paths.data_dir
    traces_dir: Callable[[], Path] = paths.traces_dir
    fallback_traces_dir: Callable[[], Path] = paths.fallback_traces_dir
    backups_dir: Callable[[], Path] = paths.backups_dir
    watcher_poll_s: float = 0.5
    refresh_reader_calendar: bool = False


@dataclass
class RunOutcome:
    status: RunStatus
    run_id: str
    trace_path: Path | None
    counts: dict[str, int]
    digest_path: Path | None = None
    # Extras for the CLI's console output.
    error: str | None = None
    collected: CollectResult | None = None
    processed: PipelineResult | None = None
    summary: SummaryOutcome | None = None
    warnings: list[str] = field(default_factory=list)


class _Run:
    """State of one run while its steps execute."""

    def __init__(
        self,
        *,
        deps: RunnerDeps,
        conn: sqlite3.Connection,
        trace: TraceSink,
        killswitch: KillSwitch,
        settings: Settings,
        run_id: str,
        trigger: str,
        dry_run: bool,
        started: datetime,
    ) -> None:
        self.deps = deps
        self.started = started
        self.conn = conn
        self.trace = trace
        self.killswitch = killswitch
        self.settings = settings
        self.run_id = run_id
        self.trigger = trigger
        self.dry_run = dry_run
        self.counts: dict[str, int] = {"sources": 0, "sources_failed": 0, "items": 0, "stories": 0}
        self.collected: CollectResult | None = None
        self.processed: PipelineResult | None = None
        self.summary: SummaryOutcome | None = None
        self.digest_path: Path | None = None
        self.status_writer: StatusWriter | None = None

    def set_step(self, step: str) -> None:
        if self.status_writer is not None:
            self.status_writer.update(step=step, source=None)

    def isolated(self, step: str, fn: Callable[[], T]) -> T | None:
        """Run ``fn``; any failure except the kill switch is traced and returns None."""
        self.set_step(step)
        try:
            return fn()
        except KillSwitchTriggered:
            raise
        except Exception as exc:
            self.trace.emit(step, "error", error=type(exc).__name__, message=str(exc))
            return None

    # --- steps ----------------------------------------------------------------------

    def collect(self, gateway: HttpGateway, only: set[str] | None) -> CollectResult:
        self.set_step("collect")
        registry = self.deps.registry_factory(self.conn)
        if only:
            unknown = only - {s.id for s in registry.sources}
            if unknown:
                raise ValueError(f"unknown source id(s): {', '.join(sorted(unknown))}")
        result = registry.collect_all(
            http=gateway,
            trace=self.trace,
            killswitch=self.killswitch,
            now=self.deps.clock(),
            force=True,  # a direct run is "Run now": intervals are ignored, pauses are not
            secrets=self.deps.secrets(),
            only=only,
        )
        self.counts["sources"] = result.count("ok")
        self.counts["sources_failed"] = result.count("error")
        self.counts["items"] = len(result.items)
        return result

    def process(self, items: CollectResult, now: datetime) -> PipelineResult:
        self.set_step("pipeline")
        result = pipeline.process(
            items.items,
            conn=self.conn,
            trace=self.trace,
            now=now,
            settings=self.settings,
            embedder=self.deps.embedder_loader(self.trace),
        )
        self.counts["dropped"] = result.dropped
        self.counts["stories_new"] = len(result.created)
        self.counts["stories"] = len(result.ranked)
        return result

    def summarize(self, ctx: RunContext, story_ids: list[int]) -> SummaryOutcome:
        self.set_step("summarize")
        try:
            outcome = self.deps.summarizer(ctx, story_ids)
        except KillSwitchTriggered:
            raise
        except Exception as exc:
            self.trace.emit("summarize", "error", error=type(exc).__name__, message=str(exc))
            reason = summarizer_error(exc)
            outcome = SummaryOutcome(available=True, pending={sid: reason for sid in story_ids})
        self.counts["summarized"] = len(outcome.done)
        self.counts["pending"] = len(outcome.pending) + len(outcome.failed)
        if outcome.not_ai:
            self.counts["not_ai"] = len(outcome.not_ai)
        if self.status_writer is not None and outcome.usage:
            self.status_writer.update(usage=dict(outcome.usage))
        return outcome

    def scholar(self, gateway: HttpGateway) -> None:
        """Look up details of newly collected arXiv papers (Semantic Scholar, Hugging Face)."""
        from agentware.scholar.service import ScholarService

        service = ScholarService(
            gateway, conn=self.conn, clock=self.deps.clock, sleep=self.killswitch.sleep
        )
        result = service.sync()
        self.counts["papers_found"] = result.found
        for problem in result.problems:
            self.trace.emit("scholar", "error", message=problem)
        from agentware.keys import load_keys
        from agentware.summarize.paper_card import PaperCardWriter

        cards = PaperCardWriter(
            self.conn,
            http=gateway,
            trace=self.trace,
            killswitch=self.killswitch,
            settings=self.settings,
            keys=load_keys(),
            now=self.deps.clock(),
        ).run()
        self.counts["paper_cards"] = cards.written
        self.thread_links(gateway)

    def thread_links(self, gateway: HttpGateway) -> None:
        """References and citations of papers in the reader's threads (Semantic Scholar)."""
        from agentware.keys import get_key
        from agentware.scholar.graph import GraphClient
        from agentware.scholar.limiter import RateLimiter
        from agentware.scholar.service import S2_GAP_S, S2_KEY_NAME
        from agentware.threads.service import refresh_links

        graph = GraphClient(
            gateway,
            RateLimiter(S2_GAP_S, sleep=self.killswitch.sleep),
            api_key=get_key(S2_KEY_NAME),
        )
        result = refresh_links(self.conn, graph, self.deps.clock())
        self.counts["thread_papers_linked"] = result.papers
        for problem in result.problems:
            self.trace.emit("scholar", "error", message=problem)

    def maintenance(self, now: datetime) -> None:
        queue.purge(self.conn, now)
        trim_history(self.conn, now)
        pipeline.maintenance(
            self.conn,
            trace=self.trace,
            now=now,
            settings=self.settings,
            backups_dir=self.deps.backups_dir(),
        )

    def digest(self, inp: DigestInput) -> Path | None:
        writer = self.deps.digest_writer
        if writer is None:
            self.trace.emit(
                "digest", "decision", decision="skip", reason="no digest writer configured"
            )
            return None
        path = writer(inp, digest_dir(self.deps.data_dir()))
        self.counts["digest_written"] = 1
        self.trace.emit(
            "digest",
            "decision",
            decision="digest_written",
            file=path.name,
            stories=len(inp.stories),
            papers=len(inp.papers),
            new_terms=len(inp.new_terms),
        )
        return path

    def notify(self, stories: tuple[DigestStory, ...], now: datetime) -> None:
        notifier, sender = self.deps.notifier, self.deps.toast_sender
        if notifier is None or sender is None:
            self.trace.emit("notify", "decision", decision="skip", reason="no notifier configured")
            return
        result = notifier(
            self.conn,
            list(stories),
            settings=self.settings.notify,
            now=now,
            sender=sender,
            trace=self.trace,
        )
        self.counts["notified"] = result.sent
        if repo.get_setting(self.conn, review.REMINDER) == "1" and review.has_due(self.conn, now):
            self.killswitch.check()
            if maybe_review_reminder(self.conn, self.settings.notify, now, sender, self.trace):
                self.counts["notified"] += 1

    def build_digest_input(
        self, ranked: list[Ranked], summary: SummaryOutcome | None, now: datetime
    ) -> DigestInput:
        names = {s.source_id: s.name for s in repo.list_source_statuses(self.conn)}
        # With the papers section on, stories known only from arXiv stay out of the main list.
        separate = self.settings.digest.arxiv_papers > 0
        main = [e for e in ranked if not (separate and e.paper_only)]
        main = main[: self.settings.digest.top_n]
        listed = {e.story_id for e in main}
        rest = [e for e in ranked if e.story_id not in listed]
        stories = self._digest_stories(main, summary, names)
        papers = self._digest_stories(self._paper_entries(rest), summary, names)
        terms = tuple(summary.new_terms) if summary is not None else ()
        return DigestInput(
            run_id=self.run_id,
            generated_at=now,
            stories=tuple(stories),
            new_terms=terms,
            group_by_field=self.settings.digest.group_by_field,
            papers=tuple(papers),
        )

    def _paper_entries(self, rest: list[Ranked]) -> list[Ranked]:
        """arXiv papers not in the main list: summarized ones first, then by rank."""
        limit = self.settings.digest.arxiv_papers
        if not limit:
            return []
        by_id = {entry.story_id: entry for entry in rest}
        ids = repo.stories_with_source_kind(self.conn, list(by_id), kind="arxiv")
        pending = set(repo.story_ids_without_done_summary(self.conn, ids))
        ordered = sorted(ids, key=lambda i: i in pending)  # stable: rank order is kept
        return [by_id[i] for i in ordered[:limit]]

    def _digest_stories(
        self,
        entries: list[Ranked],
        summary: SummaryOutcome | None,
        names: Mapping[str, str],
    ) -> list[DigestStory]:
        out: list[DigestStory] = []
        for entry in entries:
            story = repo.get_story(self.conn, entry.story_id)
            if story is not None:
                out.append(self._digest_story(story, entry, summary, names))
        return out

    def _digest_story(
        self,
        story: Story,
        entry: Ranked,
        summary: SummaryOutcome | None,
        names: Mapping[str, str],
    ) -> DigestStory:
        story_id = entry.story_id
        row = repo.get_summary(self.conn, story_id)
        done = row is not None and row.status is SummaryStatus.DONE
        pending_reason: str | None = None
        if not done:
            if row is not None and row.reason:
                pending_reason = row.reason
            elif summary is not None:
                pending_reason = summary.failed.get(story_id) or summary.pending.get(story_id)
            pending_reason = pending_reason or DEFAULT_PENDING
        seen: set[tuple[str, str]] = set()
        sources: list[DigestSource] = []
        for src in repo.list_story_sources(self.conn, story_id):
            key = (names.get(src.source_id, src.source_id), src.url)
            if key not in seen:
                seen.add(key)
                sources.append(DigestSource(name=key[0], url=key[1]))
        return DigestStory(
            story_id=story_id,
            title=story.title,
            title_en=row.title_en if done and row is not None else None,
            intro=row.intro if done and row is not None else None,
            whats_new=row.whats_new if done and row is not None else None,
            what_for=row.what_for if done and row is not None else None,
            label=entry.label,
            fields=tuple(story.fields),
            sources=tuple(sources),
            pending_reason=pending_reason,
        )


def run_once(
    *,
    trigger: str,
    dry_run: bool = False,
    sources_only: bool = False,
    only: set[str] | None = None,
    deps: RunnerDeps | None = None,
) -> RunOutcome:
    """One full cycle. Never raises for a failing step; the outcome carries the status."""
    deps = deps or RunnerDeps()
    settings, warnings = deps.settings_loader()
    killswitch = deps.killswitch or KillSwitch()
    writer = deps.status_writer or StatusWriter(status_file(deps.data_dir()), clock=deps.clock)
    started = deps.clock()
    run_id = new_run_id(started)
    writer.begin_run(run_id)
    try:
        conn = deps.connect()
    except (StoreLockedError, SchemaTooNewError, sqlite3.Error, OSError) as exc:
        writer.update(last_error=f"store: {type(exc).__name__}: {exc}"[:300])
        writer.end_run()
        return RunOutcome(
            RunStatus.FAILED, run_id, None, {}, error=str(exc), warnings=list(warnings)
        )

    status = RunStatus.RUNNING
    with ExitStack() as outer, ExitStack() as stack:
        outer.enter_context(closing(conn))
        # `agentware stop` from another process cancels this run; the watcher is stopped
        # by the ExitStack even if opening the trace fails.
        killswitch.start_watcher(poll_s=deps.watcher_poll_s)
        outer.callback(killswitch.stop_watcher)
        raw_trace = outer.enter_context(
            RunTrace.open(
                deps.traces_dir(),
                run_id=run_id,
                started_at=started,
                fallback_dir=deps.fallback_traces_dir(),
                clock=deps.clock,
            )
        )
        trace = StatusTrace(raw_trace, writer)
        run = _Run(
            deps=deps,
            conn=conn,
            trace=trace,
            killswitch=killswitch,
            settings=settings,
            run_id=run_id,
            trigger=trigger,
            dry_run=dry_run,
            started=started,
        )
        run.status_writer = writer
        run_recorded = False
        error: str | None = None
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
            # Inside the try: a locked or broken DB fails the run cleanly (trace + run_end).
            repo.start_run(
                conn,
                run_id,
                started_at=started,
                trace_file=str(raw_trace.path) if raw_trace.path else None,
            )
            run_recorded = True
            killswitch.check()
            if dry_run:
                trace.emit(
                    "collect", "decision", decision="skip", reason="dry run: no network calls"
                )
            else:
                gateway = stack.enter_context(
                    deps.gateway_factory(conn, trace, killswitch, settings)
                )
                _cycle(run, gateway, only=only, sources_only=sources_only)
            status = RunStatus.OK
        except KillSwitchTriggered as exc:
            status = RunStatus.KILLED
            trace.emit("run", "error", error="KillSwitchTriggered", message=str(exc))
        except Exception as exc:  # recorded in the trace, never swallowed silently
            status = RunStatus.FAILED
            error = f"{type(exc).__name__}: {exc}"
            trace.emit("run", "error", error=type(exc).__name__, message=str(exc))
        finally:
            stack.close()  # close the run's HTTP client before the run is recorded as over
            killswitch.stop_watcher()
            finished = deps.clock()
            if run_recorded:
                try:
                    repo.finish_run(
                        conn, run_id, status=status, finished_at=finished, counts=run.counts
                    )
                except sqlite3.Error as exc:
                    if status is not RunStatus.KILLED:  # a killed run stays KILLED
                        status = RunStatus.FAILED
                    error = f"{type(exc).__name__}: {exc}"
                    trace.emit("run", "error", error=type(exc).__name__, message=str(exc))
            trace.emit(
                "run",
                "run_end",
                status=status.value,
                counts=run.counts,
                ms=int((finished - started).total_seconds() * 1000),
            )
            writer.end_run("killed" if status is RunStatus.KILLED else "idle")

    return RunOutcome(
        status=status,
        run_id=run_id,
        trace_path=raw_trace.path,
        counts=run.counts,
        digest_path=run.digest_path,
        error=error,
        collected=run.collected,
        processed=run.processed,
        summary=run.summary,
        warnings=list(warnings),
    )


def _cycle(run: _Run, gateway: HttpGateway, *, only: set[str] | None, sources_only: bool) -> None:
    """The steps of a networked run. Collect and pipeline failures propagate (run failed)."""
    run.collected = run.collect(gateway, only)
    if sources_only:
        return
    run.killswitch.check()
    now = run.deps.clock()
    run.processed = run.process(run.collected, now)
    processed = run.processed

    run.killswitch.check()
    ctx = RunContext(
        run_id=run.run_id,
        trigger=run.trigger,
        now=run.started,  # the run's start time (UTC), per the contract
        conn=run.conn,
        trace=run.trace,
        killswitch=run.killswitch,
        http=gateway,
        settings=run.settings,
        data_dir=run.deps.data_dir(),
        dry_run=run.dry_run,
        ambiguous=frozenset(processed.ambiguous_story_ids),
    )
    run.summary = run.summarize(ctx, list(processed.stories_needing_summary))
    if run.summary.done or run.summary.not_ai:
        # Importance from the summaries feeds the ranking; not-AI stories leave it.
        reranked = run.isolated(
            "rank",
            lambda: rank_stories(run.conn, now=run.deps.clock(), weights=run.settings.rank),
        )
        if reranked is not None:
            processed.ranked = reranked
            run.counts["stories"] = len(reranked)

    if not run.dry_run:
        run.killswitch.check()
        run.isolated("scholar", lambda: run.scholar(gateway))

    run.killswitch.check()
    run.isolated("maintenance", lambda: run.maintenance(now))
    if run.deps.refresh_reader_calendar and only is None:
        run.isolated("deadlines", lambda: deadlines.refresh(run.conn, gateway, now))

    run.killswitch.check()
    inp = run.isolated("digest", lambda: run.build_digest_input(processed.ranked, run.summary, now))
    if inp is not None:
        run.digest_path = run.isolated("digest", lambda: run.digest(inp))

    run.killswitch.check()
    stories = inp.stories if inp is not None else ()
    run.isolated("notify", lambda: run.notify(stories, now))
    run.counts.setdefault("digest_written", 0)
    run.counts.setdefault("notified", 0)

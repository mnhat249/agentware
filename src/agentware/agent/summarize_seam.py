"""The summarize step's seam: calls S04's summarizer when it is installed.

S04 ships ``agentware.summarize.Summarizer`` (a class: ``Summarizer(conn, http=, trace=,
killswitch=, settings=, keys=, now=).run(story_ids, ambiguous=)``). The seam builds it from
the run's :class:`RunContext` and the API keys, and maps its ``SummaryResult`` (new glossary
terms are plain strings there) to a :class:`SummaryOutcome`. A module-level
``run(stories, ctx)`` is still accepted (older shape, used by tests).

Without the package, every story stays pending with "summaries unavailable: summarizer not
installed" and the digest is written without summaries. The seam never writes
``summaries`` rows itself (S04 owns the pending queue).
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterable, Mapping
from types import ModuleType
from typing import Any

from agentware.agent.contracts import NewTerm, RunContext, Summarizer, SummaryOutcome
from agentware.keys import load_keys
from agentware.models import Field, Story
from agentware.safety.killswitch import KillSwitchTriggered
from agentware.store import repo

MODULE = "agentware.summarize"
NOT_INSTALLED = "summaries unavailable: summarizer not installed"
DEFAULT_PENDING = "summary pending"
MAX_REASON_CHARS = 200

Importer = Callable[[str], ModuleType]
KeyLoader = Callable[[], Mapping[str, str]]


def summarizer_error(exc: BaseException) -> str:
    return f"summarizer error: {type(exc).__name__}"


def make_summarize_step(
    importer: Importer = importlib.import_module, keys: KeyLoader = load_keys
) -> Summarizer:
    """A :class:`Summarizer` that loads S04's module with ``importer`` and the API keys with
    ``keys`` (both injectable for tests)."""

    def step(ctx: RunContext, story_ids: list[int]) -> SummaryOutcome:
        return _summarize(ctx, story_ids, importer, keys)

    return step


def summarize_step(ctx: RunContext, story_ids: list[int]) -> SummaryOutcome:
    """The default summarizer used by the runner."""
    return _summarize(ctx, story_ids, importlib.import_module, load_keys)


def _summarize(
    ctx: RunContext, story_ids: list[int], importer: Importer, keys: KeyLoader
) -> SummaryOutcome:
    trace = ctx.trace
    try:
        module = importer(MODULE)
    except ModuleNotFoundError as exc:
        if exc.name == MODULE:  # S04 has not landed: expected, not an error
            trace.emit(
                "summarize",
                "decision",
                decision="summarize_unavailable",
                reason=NOT_INSTALLED,
                stories=len(story_ids),
            )
            return SummaryOutcome.unavailable(story_ids, NOT_INSTALLED)
        return _import_failed(ctx, story_ids, exc)
    except ImportError as exc:  # a real bug inside the summarizer package
        return _import_failed(ctx, story_ids, exc)

    s04_class = getattr(module, "Summarizer", None)
    if isinstance(s04_class, type):
        return _run_s04(ctx, story_ids, s04_class, keys)

    run = getattr(module, "run", None)
    if not callable(run):
        missing_run = AttributeError(f"{MODULE} has no callable run()")
        trace.emit("summarize", "error", error="AttributeError", message=str(missing_run))
        return SummaryOutcome.unavailable(story_ids, summarizer_error(missing_run))
    if not story_ids:
        return SummaryOutcome(available=True)

    stories = _load_stories(ctx, story_ids)
    try:
        ctx.killswitch.check()
        result = run(stories, ctx)
    except KillSwitchTriggered:
        raise
    except Exception as exc:  # one failing step never kills the run
        reason = summarizer_error(exc)
        trace.emit("summarize", "error", error=type(exc).__name__, message=str(exc))
        return SummaryOutcome(available=True, pending={sid: reason for sid in story_ids})

    outcome = adapt_result(result, requested=story_ids)
    trace.emit(
        "summarize",
        "decision",
        decision="summarize_result",
        done=len(outcome.done),
        pending=len(outcome.pending),
        failed=len(outcome.failed),
        new_terms=len(outcome.new_terms),
    )
    return outcome


def _run_s04(ctx: RunContext, story_ids: list[int], cls: type, keys: KeyLoader) -> SummaryOutcome:
    """S04's class API. It also retries its own pending queue, so ids beyond
    ``story_ids`` may come back done; they are kept (the digest reads the rows)."""
    try:
        ctx.killswitch.check()
        summarizer = cls(
            ctx.conn,
            http=ctx.http,
            trace=ctx.trace,
            killswitch=ctx.killswitch,
            settings=ctx.settings,
            keys=dict(keys()),
            now=ctx.now,
        )
        result = summarizer.run(list(story_ids), ambiguous=ctx.ambiguous)
        usage_line = _usage_line(summarizer)
    except KillSwitchTriggered:
        raise
    except Exception as exc:  # one failing step never kills the run
        reason = summarizer_error(exc)
        ctx.trace.emit("summarize", "error", error=type(exc).__name__, message=str(exc))
        return SummaryOutcome(available=True, pending={sid: reason for sid in story_ids})

    outcome = adapt_result(result)
    outcome.usage = _usage(getattr(result, "requests", None)) or outcome.usage
    outcome.usage_line = usage_line
    outcome.not_ai = _ids(getattr(result, "not_ai", None))
    if not outcome.new_terms:
        outcome.new_terms = resolve_terms(ctx, getattr(result, "new_terms", None))
    ctx.trace.emit(
        "summarize",
        "decision",
        decision="summarize_result",
        done=len(outcome.done),
        pending=len(outcome.pending),
        failed=len(outcome.failed),
        not_ai=len(outcome.not_ai),
        new_terms=len(outcome.new_terms),
        usage=outcome.usage,
    )
    return outcome


def _usage_line(summarizer: Any) -> str:
    line = getattr(summarizer, "usage_line", None)
    if not callable(line):
        return ""
    try:
        return str(line())[:MAX_REASON_CHARS]
    except Exception:  # a quota read failing must not fail the step
        return ""


def resolve_terms(ctx: RunContext, names: Any) -> list[NewTerm]:
    """S04 reports new glossary terms by name: look each one up for the digest."""
    if not names:
        return []
    from agentware.glossary.store import find_existing  # S04 package; optional at import

    out: list[NewTerm] = []
    for name in _iter(names):
        if not isinstance(name, str) or not name.strip():
            continue
        term = find_existing(ctx.conn, name)
        if term is None or term.first_story_id is None:
            continue
        story = repo.get_story(ctx.conn, term.first_story_id)
        out.append(
            NewTerm(
                term=term.term,
                definition=term.explanation,
                fields=tuple(term.fields),
                story_id=term.first_story_id,
                story_title=story.title if story is not None else "",
            )
        )
    return out


def _import_failed(ctx: RunContext, story_ids: list[int], exc: ImportError) -> SummaryOutcome:
    ctx.trace.emit(
        "summarize",
        "error",
        error=type(exc).__name__,
        message=str(exc),
        module=exc.name,
    )
    return SummaryOutcome.unavailable(story_ids, summarizer_error(exc))


def _load_stories(ctx: RunContext, story_ids: list[int]) -> list[Story]:
    stories: list[Story] = []
    for sid in story_ids:
        story = repo.get_story(ctx.conn, sid)
        if story is not None:
            stories.append(story)
    return stories


# --- duck-typed adapter (S04's SummaryResult shape is not frozen) --------------------


def adapt_result(result: Any, *, requested: Iterable[int] | None = None) -> SummaryOutcome:
    """Turn whatever ``summarize.run`` returned into a :class:`SummaryOutcome`.

    Missing or oddly shaped attributes become empty values instead of errors. With
    ``requested``, story ids that were not asked for are dropped.
    """
    allowed = set(requested) if requested is not None else None

    def keep(sid: int) -> bool:
        return allowed is None or sid in allowed

    pending = _reasons(getattr(result, "pending", None))
    failed = _reasons(getattr(result, "failed", None))
    return SummaryOutcome(
        available=True,
        done=[sid for sid in _ids(getattr(result, "done", None)) if keep(sid)],
        pending={sid: r for sid, r in pending.items() if keep(sid)},
        failed={sid: r for sid, r in failed.items() if keep(sid)},
        usage=_usage(getattr(result, "usage", None)),
        new_terms=_terms(getattr(result, "new_terms", None)),
    )


def _story_id(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        return int(text) if text.isascii() and text.isdigit() else None
    sid = getattr(value, "story_id", None)
    if isinstance(sid, int) and not isinstance(sid, bool):
        return sid
    return None


def _reason(value: Any) -> str:
    return str(value)[:MAX_REASON_CHARS] if value else DEFAULT_PENDING


def _iter(value: Any) -> Iterable[Any]:
    if value is None or isinstance(value, str | bytes):
        return ()
    if isinstance(value, Mapping):
        return list(value.keys())
    try:
        return list(value)
    except TypeError:
        return ()


def _ids(value: Any) -> list[int]:
    out: list[int] = []
    for entry in _iter(value):
        sid = _story_id(entry)
        if sid is not None and sid not in out:
            out.append(sid)
    return out


def _reasons(value: Any) -> dict[int, str]:
    out: dict[int, str] = {}
    if isinstance(value, Mapping):
        for key, reason in value.items():
            sid = _story_id(key)
            if sid is not None:
                out[sid] = _reason(reason)
        return out
    for entry in _iter(value):
        sid = _story_id(entry)
        if sid is not None:
            reason = getattr(entry, "reason", None)
            out[sid] = _reason(reason)
    return out


def _usage(value: Any) -> dict[str, int]:
    if not isinstance(value, Mapping):
        return {}
    out: dict[str, int] = {}
    for key, count in value.items():
        if isinstance(count, int | float) and not isinstance(count, bool):
            out[str(key)] = int(count)
    return out


def _fields(value: Any) -> tuple[Field, ...]:
    out: list[Field] = []
    for entry in _iter(value):
        try:
            field = Field(entry)
        except ValueError:
            continue
        if field not in out:
            out.append(field)
    return tuple(out)


def _terms(value: Any) -> list[NewTerm]:
    out: list[NewTerm] = []
    for entry in _iter(value):
        if isinstance(entry, NewTerm):
            out.append(entry)
            continue
        term = getattr(entry, "term", None)
        definition = getattr(entry, "definition", None) or getattr(entry, "explanation", None)
        sid = getattr(entry, "story_id", None)
        if sid is None:
            sid = getattr(entry, "first_story_id", None)
        if not term or not definition or not isinstance(sid, int):
            continue
        out.append(
            NewTerm(
                term=str(term),
                definition=str(definition),
                fields=_fields(getattr(entry, "fields", None)),
                story_id=sid,
                story_title=str(getattr(entry, "story_title", "") or ""),
            )
        )
    return out

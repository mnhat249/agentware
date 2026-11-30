"""The summarize step's seam: calls S04's ``agentware.summarize.run`` when it is installed.

Before S04 lands, every story stays pending with "summaries unavailable: summarizer not
installed" and the digest is written without summaries. The seam adapts S04's result by
duck typing and never writes ``summaries`` rows (S04 owns the pending queue).
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterable, Mapping
from types import ModuleType
from typing import Any

from agentware.agent.contracts import NewTerm, RunContext, Summarizer, SummaryOutcome
from agentware.models import Field, Story
from agentware.safety.killswitch import KillSwitchTriggered
from agentware.store import repo

MODULE = "agentware.summarize"
NOT_INSTALLED = "summaries unavailable: summarizer not installed"
DEFAULT_PENDING = "summary pending"
MAX_REASON_CHARS = 200

Importer = Callable[[str], ModuleType]


def summarizer_error(exc: BaseException) -> str:
    return f"summarizer error: {type(exc).__name__}"


def make_summarize_step(importer: Importer = importlib.import_module) -> Summarizer:
    """A :class:`Summarizer` that loads S04's module with ``importer`` (injectable for tests)."""

    def step(ctx: RunContext, story_ids: list[int]) -> SummaryOutcome:
        return _summarize(ctx, story_ids, importer)

    return step


def summarize_step(ctx: RunContext, story_ids: list[int]) -> SummaryOutcome:
    """The default summarizer used by the runner."""
    return _summarize(ctx, story_ids, importlib.import_module)


def _summarize(ctx: RunContext, story_ids: list[int], importer: Importer) -> SummaryOutcome:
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

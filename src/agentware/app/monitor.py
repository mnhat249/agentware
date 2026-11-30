"""Live monitoring and audit API (S06 T04), on top of S05's ``status.json`` and the traces.

* :func:`run_status` — the live snapshot (``StatusSnapshot``) as the header and the Run
  monitor show it, with ``stale`` and ``not_running`` made explicit.
* :func:`run_progress` — reads a run's trace JSONL from line ``after`` and turns it into
  per-source rows, drop/merge counts, summary counts and plain-language log lines. Only
  chosen fields are copied, so nothing that could hold a secret reaches the UI.
* :func:`list_runs`, :func:`stop`, :func:`resume` — history and the kill switch.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from agentware import paths
from agentware.agent.contracts import status_file
from agentware.agent.status import read_status
from agentware.safety.killswitch import KillSwitch
from agentware.store import connect, repo
from agentware.timeutil import utcnow

MAX_LOG_LINES = 400


@dataclass(frozen=True)
class RunStatusView:
    state: str  # idle | running | paused | killed | stale | not_running
    run_id: str | None
    step: str | None
    source: str | None
    items: int
    llm_calls: int
    usage: dict[str, int]
    last_error: str | None
    next_run_at: datetime | None
    updated_at: datetime | None
    kill_switch: bool


@dataclass
class SourceRow:
    source_id: str
    state: str = "running"  # running | ok | error | skipped
    items: int = 0
    message: str | None = None
    ms: int | None = None


@dataclass
class RunProgress:
    run_id: str
    finished: bool = False
    status: str | None = None  # run_end status when finished
    sources: dict[str, SourceRow] = field(default_factory=dict)
    dropped: Counter[str] = field(default_factory=Counter)
    merged: int = 0
    new_stories: int = 0
    probation: int = 0
    llm_calls: int = 0
    log: list[str] = field(default_factory=list)
    next_after: int = 0  # pass back as ``after`` to get only new events


@dataclass(frozen=True)
class RunSummary:
    id: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    counts: dict[str, int]
    has_trace: bool


def run_status(
    *,
    data_dir: Path | None = None,
    now: datetime | None = None,
    killswitch: KillSwitch | None = None,
) -> RunStatusView:
    ks = killswitch or KillSwitch()
    snapshot = read_status(status_file(data_dir or paths.data_dir()))
    stopped = ks.is_stopped()
    if snapshot is None:
        return RunStatusView("killed" if stopped else "not_running", None, None, None, 0, 0, {},
                             None, None, None, stopped)  # fmt: skip
    state: str = snapshot.state
    if snapshot.is_stale(now or utcnow()):
        state = "stale"
    elif stopped and state != "running":
        state = "killed"
    return RunStatusView(
        state=state,
        run_id=snapshot.run_id,
        step=snapshot.step,
        source=snapshot.source,
        items=snapshot.items,
        llm_calls=snapshot.llm_calls,
        usage=dict(snapshot.usage),
        last_error=snapshot.last_error,
        next_run_at=snapshot.next_run_at,
        updated_at=snapshot.updated_at,
        kill_switch=stopped,
    )


def list_runs(
    *, limit: int = 20, conn_factory: Callable[[], sqlite3.Connection] = connect
) -> list[RunSummary]:
    with closing(conn_factory()) as conn:
        return [
            RunSummary(
                r.id,
                r.started_at,
                r.finished_at,
                r.status.value,
                dict(r.counts),
                bool(r.trace_file and Path(r.trace_file).is_file()),
            )
            for r in repo.list_runs(conn, limit=limit)
        ]


def stop(killswitch: KillSwitch | None = None) -> None:
    """Kill switch on: the current run stops within seconds, no new run starts."""
    (killswitch or KillSwitch()).stop("stopped from the app")


def resume(killswitch: KillSwitch | None = None) -> bool:
    return (killswitch or KillSwitch()).resume()


def run_progress(
    run_id: str,
    *,
    after: int = 0,
    conn_factory: Callable[[], sqlite3.Connection] = connect,
    progress: RunProgress | None = None,
) -> RunProgress:
    """Events of ``run_id`` from line ``after``. Pass the previous ``progress`` back to keep
    accumulating rows and counts while the run goes on."""
    out = progress or RunProgress(run_id=run_id)
    with closing(conn_factory()) as conn:
        record = repo.get_run(conn, run_id)
        names = {s.source_id: s.name for s in repo.list_source_statuses(conn)}
    if record is None or not record.trace_file:
        return out
    path = Path(record.trace_file)
    if not path.is_file():
        return out
    with path.open(encoding="utf-8", errors="replace") as fh:
        lines = fh.readlines()
    for raw in lines[after:]:
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if isinstance(event, dict):
            _apply(out, event, names)
    out.next_after = len(lines)
    if len(out.log) > MAX_LOG_LINES:
        out.log = out.log[-MAX_LOG_LINES:]
    return out


def _name(names: dict[str, str], source: Any) -> str:
    sid = str(source or "")
    return names.get(sid, sid) or "source"


def _apply(out: RunProgress, e: dict[str, Any], names: dict[str, str]) -> None:
    event, step, decision = e.get("event"), e.get("step"), e.get("decision")
    source = e.get("source")
    line: str | None = None
    if event == "run_start":
        line = f"Run started ({e.get('trigger', 'manual')})"
    elif event == "run_end":
        out.finished, out.status = True, str(e.get("status") or "")
        line = (
            "Run stopped by kill switch · in-flight requests cancelled"
            if out.status == "killed"
            else f"Run finished · {out.status}"
        )
    elif event == "tool_call" and step == "collect" and source:
        row = out.sources.setdefault(str(source), SourceRow(str(source)))
        raw_output = e.get("output")
        output: dict[str, Any] = raw_output if isinstance(raw_output, dict) else {}
        if output.get("not_modified"):
            row.message = "not modified"
    elif event == "decision" and decision == "source_ok" and source:
        row = out.sources.setdefault(str(source), SourceRow(str(source)))
        row.state, row.items, row.ms = "ok", int(e.get("items") or 0), e.get("ms")
        row.message = e.get("note") or row.message
        line = f"Fetched {_name(names, source)} · {row.items} items"
    elif event == "decision" and decision == "skip_source" and source:
        row = out.sources.setdefault(str(source), SourceRow(str(source)))
        row.state, row.message = "skipped", str(e.get("reason") or "")
    elif event == "error" and step == "collect" and source:
        row = out.sources.setdefault(str(source), SourceRow(str(source)))
        row.state, row.message = "error", str(e.get("message") or e.get("error") or "error")
        line = f"{_name(names, source)}: {row.message}"
    elif event == "decision" and decision == "drop":
        reason = str(e.get("reason") or "dropped")
        out.dropped[reason] += 1
        title = str(e.get("title") or "")[:80]
        line = f"Dropped “{title}” · {reason}" if title else None
    elif event == "decision" and decision == "merge":
        out.merged += 1
        title = str(e.get("title") or "")[:80]
        line = f"Merged “{title}” · same {str(e.get('layer') or '').replace('_', ' ')}"
    elif event == "decision" and decision == "new_story":
        out.new_stories += 1
    elif event == "decision" and decision == "probation":
        out.probation += 1
    elif event == "llm_call":
        out.llm_calls += 1
        if e.get("ok"):
            line = (
                f"AI summary call · {e.get('provider')} · {e.get('items', 0)} stories · "
                f"{e.get('total_tokens', 0)} tokens"
            )
        else:
            line = f"AI call failed · {e.get('provider')} · {e.get('message') or e.get('error')}"
    elif event == "error":
        line = f"Error in {step}: {e.get('message') or e.get('error')}"
    elif event == "warning":
        line = f"Warning: {e.get('message')}"
    elif event == "decision" and decision in ("egress_blocked", "suspicious_item"):
        line = f"Guardrail: {decision.replace('_', ' ')}"
    if line:
        out.log.append(line)

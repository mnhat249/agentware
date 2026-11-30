"""Frozen contracts for the agent loop (runner, scheduler, summarize seam, digest, notify).

Wave-1 modules code against these names only. Changing a shape here is a plan change.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict
from pydantic import Field as PydanticField

from agentware import paths
from agentware.config import NotifySettings, Settings
from agentware.models import Field, StoryLabel
from agentware.safety.killswitch import KillSwitch
from agentware.tools.http import HttpGateway
from agentware.trace.writer import TraceSink

# Settings-table keys (cross-process state shared by serve, the app API and notify).
KEY_NEXT_RUN_AT = "agent.next_run_at"
KEY_PAUSED = "agent.paused"
KEY_RUN_NOW = "agent.run_now"
KEY_NOTIFY_SENT_IDS = "notify.sent_story_ids"
KEY_NOTIFY_SENT_LOG = "notify.sent_log"

STATUS_FILE_NAME = "status.json"
DIGEST_DIR_NAME = "digests"


@dataclass(frozen=True)
class RunContext:
    """Everything one run's steps share. One HttpGateway per run.

    ``now`` is the run's start time and is always UTC-aware.
    ``dry_run`` means steps must not write user-visible output (digest files, toasts).
    """

    run_id: str
    trigger: str
    now: datetime
    conn: sqlite3.Connection
    trace: TraceSink
    killswitch: KillSwitch
    http: HttpGateway
    settings: Settings
    data_dir: Path
    dry_run: bool = False
    # Stories the pipeline could not classify as AI; the summarizer decides (S04).
    ambiguous: frozenset[int] = frozenset()


@dataclass(frozen=True)
class NewTerm:
    """A glossary term first seen in this run."""

    term: str
    definition: str
    fields: tuple[Field, ...]
    story_id: int
    story_title: str


@dataclass
class SummaryOutcome:
    """What the summarize step reports back to the runner."""

    available: bool
    done: list[int] = field(default_factory=list)
    pending: dict[int, str] = field(default_factory=dict)
    failed: dict[int, str] = field(default_factory=dict)
    usage: dict[str, int] = field(default_factory=dict)
    new_terms: list[NewTerm] = field(default_factory=list)
    # Human-readable quota line, e.g. "Gemini 23/500 today · Groq 0" (never a key).
    usage_line: str = ""
    # Ambiguous stories the summarizer judged not to be about AI (dropped).
    not_ai: list[int] = field(default_factory=list)

    @classmethod
    def unavailable(cls, story_ids: Iterable[int], reason: str) -> SummaryOutcome:
        """No summarizer: every story stays pending with the same reason."""
        return cls(available=False, pending={sid: reason for sid in story_ids})


@dataclass(frozen=True)
class DigestSource:
    name: str
    url: str


@dataclass(frozen=True)
class DigestStory:
    story_id: int
    title: str
    title_en: str | None
    intro: str | None
    whats_new: str | None
    what_for: str | None
    label: StoryLabel
    fields: tuple[Field, ...]
    sources: tuple[DigestSource, ...]
    pending_reason: str | None


@dataclass(frozen=True)
class DigestInput:
    run_id: str
    generated_at: datetime
    stories: tuple[DigestStory, ...]
    new_terms: tuple[NewTerm, ...]
    group_by_field: bool
    # arXiv papers outside ``stories``, shown in their own section (never notified).
    papers: tuple[DigestStory, ...] = ()


@dataclass(frozen=True)
class NotifyResult:
    sent: int = 0
    suppressed: int = 0
    overflow: int = 0
    reasons: dict[str, int] = field(default_factory=dict)


class Summarizer(Protocol):
    def __call__(self, ctx: RunContext, story_ids: list[int]) -> SummaryOutcome: ...


class DigestWriter(Protocol):
    def __call__(self, inp: DigestInput, out_dir: Path) -> Path: ...


class ToastSender(Protocol):
    def send(self, title: str, body: str) -> None: ...


class Notifier(Protocol):
    """Decides which stories get a toast and sends them.

    Implementations must accept any ``Sequence[DigestStory]`` (a tuple from
    ``DigestInput.stories`` or a list), not only a list.
    """

    def __call__(
        self,
        conn: sqlite3.Connection,
        stories: Sequence[DigestStory],
        *,
        settings: NotifySettings,
        now: datetime,
        sender: ToastSender,
        trace: TraceSink,
    ) -> NotifyResult: ...


StatusState = Literal["idle", "running", "paused", "killed"]


class StatusSnapshot(BaseModel):
    """The content of ``status.json`` (read by ``watch`` and the app API)."""

    model_config = ConfigDict(extra="ignore")

    pid: int
    run_id: str | None = None
    state: StatusState
    step: str | None = None
    source: str | None = None
    items: int = 0
    llm_calls: int = 0
    usage: dict[str, int] = PydanticField(default_factory=dict)
    last_error: str | None = None
    next_run_at: AwareDatetime | None = None
    updated_at: AwareDatetime

    def is_stale(self, now: datetime, max_age_s: float = 120) -> bool:
        """A running status not updated for ``max_age_s`` seconds means the writer died."""
        if self.state != "running":
            return False
        return now - self.updated_at > timedelta(seconds=max_age_s)


def status_file(data_dir: Path | None = None) -> Path:
    """``<data dir>/status.json`` (the file may not exist yet).

    ``data_dir`` defaults to ``paths.data_dir()``.
    """
    return (data_dir or paths.data_dir()) / STATUS_FILE_NAME


def digest_dir(data_dir: Path | None = None) -> Path:
    """``<data dir>/digests``, created on first use.

    ``data_dir`` defaults to ``paths.data_dir()``.
    """
    target = (data_dir or paths.data_dir()) / DIGEST_DIR_NAME
    target.mkdir(parents=True, exist_ok=True)
    return target

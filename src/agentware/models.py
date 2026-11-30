"""Shared contracts (frozen in S01). Every later session codes against these.

Changing a model here is a wave-0 task of its own (PLAN.md section 8).

Note: PLAN.md lists a ``RunTrace`` contract. The run-history record is ``RunRecord`` here so
it does not clash with the trace writer ``agentware.trace.writer.RunTrace``.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator, model_validator
from pydantic import Field as PField

RAW_TEXT_MAX = 2_000
SUMMARY_TITLE_MAX = 90
SUMMARY_PART_MAX = 220
MAX_FIELDS_PER_STORY = 3
GLOSSARY_TERM_MAX = 60
GLOSSARY_DEFINITION_MAX = 200


class Field(StrEnum):
    """The fixed list of AI fields used to filter stories and glossary terms.

    Extending it is a numbered change in this file only.
    """

    ML = "ML"
    DL = "DL"
    CV = "CV"
    NLP = "NLP"
    RL = "RL"
    SPEECH_AUDIO = "Speech/Audio"
    GENERATIVE = "Generative"
    MULTIMODAL = "Multimodal"
    ROBOTICS = "Robotics"
    AGENTS = "Agents"
    MLOPS_INFRA = "MLOps/Infra"
    AI_SAFETY = "AI Safety"


class DropReason(StrEnum):
    AD = "ad"
    SPAM = "spam"
    COURSE = "course"
    GIVEAWAY = "giveaway"
    HIRING = "hiring"
    WEBINAR = "webinar"
    OFF_TOPIC = "off_topic"
    LOW_POPULARITY = "low_popularity"
    DUPLICATE = "duplicate"
    TOMBSTONED = "tombstoned"
    STALE = "stale"


class SourceState(StrEnum):
    OK = "ok"
    PAUSED = "paused"
    ERROR = "error"


class StoryLabel(StrEnum):
    HOT = "hot"
    NOTABLE = "notable"
    NONE = "none"


class FieldsSource(StrEnum):
    SOURCE_TAGS = "source_tags"
    RULES = "rules"
    LLM = "llm"


class SummaryStatus(StrEnum):
    DONE = "done"
    PENDING = "pending"
    FAILED = "failed"


class TermStatus(StrEnum):
    CURATED = "curated"
    AUTO = "auto"
    APPROVED = "approved"
    REJECTED = "rejected"


class RunStatus(StrEnum):
    RUNNING = "running"
    OK = "ok"
    KILLED = "killed"
    FAILED = "failed"


class TraceEventType(StrEnum):
    RUN_START = "run_start"
    TOOL_CALL = "tool_call"
    DECISION = "decision"
    LLM_CALL = "llm_call"
    ERROR = "error"
    WARNING = "warning"
    NOTIFY = "notify"
    RUN_END = "run_end"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            out.append(value)
    return out


class RawItem(_Model):
    """One thing fetched from one source, before dedup and filtering."""

    id: int | None = None
    source_id: str = PField(min_length=1)
    external_id: str = PField(min_length=1)
    url: str = PField(min_length=1)
    canonical_url: str | None = None
    entity_key: str | None = None
    # A second link for the same item, e.g. the HN discussion of a GitHub repo.
    discussion_url: str | None = None
    title: str = PField(min_length=1)
    text: str = ""
    author: str | None = None
    published_at: AwareDatetime | None = None
    # True when the source gave no date and fetch time was used instead.
    date_is_estimated: bool = False
    metric_name: str | None = None
    metric_value: float | None = None
    fetched_at: AwareDatetime
    # Raw labels from the source (arXiv categories, HF pipeline_tag, GitHub topics).
    source_tags: list[str] = PField(default_factory=list)
    drop_reason: DropReason | None = None
    probation_until: AwareDatetime | None = None

    @field_validator("text")
    @classmethod
    def _cap_text(cls, value: str) -> str:
        return value[:RAW_TEXT_MAX]

    @field_validator("source_tags")
    @classmethod
    def _clean_tags(cls, value: list[str]) -> list[str]:
        return _dedupe([tag.strip() for tag in value if tag.strip()])


class Story(_Model):
    """One real-world event, made of one or more clustered raw items."""

    id: int | None = None
    title: str = PField(min_length=1)
    first_seen_at: AwareDatetime
    last_seen_at: AwareDatetime
    score: float = 0.0
    label: StoryLabel = StoryLabel.NONE
    importance: int | None = PField(default=None, ge=1, le=5)
    topics: list[str] = PField(default_factory=list)
    fields: list[Field] = PField(default_factory=list, max_length=MAX_FIELDS_PER_STORY)
    fields_source: FieldsSource | None = None

    @field_validator("fields", mode="before")
    @classmethod
    def _dedupe_fields(cls, value: object) -> object:
        if isinstance(value, list):
            return _dedupe([str(v) for v in value])
        return value


class StorySource(_Model):
    """'Seen in X': one source (and its own link) that reported a story."""

    story_id: int
    source_id: str
    url: str
    first_seen_at: AwareDatetime


class Summary(_Model):
    """English summary of a story, or the reason there is none."""

    story_id: int
    status: SummaryStatus
    reason: str | None = None
    title_en: str | None = PField(default=None, max_length=SUMMARY_TITLE_MAX)
    intro: str | None = PField(default=None, max_length=SUMMARY_PART_MAX)
    whats_new: str | None = PField(default=None, max_length=SUMMARY_PART_MAX)
    what_for: str | None = PField(default=None, max_length=SUMMARY_PART_MAX)
    model: str | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _status_consistency(self) -> Self:
        if self.status is SummaryStatus.DONE:
            missing = [
                name
                for name in ("title_en", "intro", "whats_new", "what_for")
                if not getattr(self, name)
            ]
            if missing:
                raise ValueError(f"done summary is missing: {', '.join(missing)}")
        elif not self.reason:
            raise ValueError(f"{self.status.value} summary needs a reason")
        return self


class UserState(_Model):
    story_id: int
    read_at: AwareDatetime | None = None
    saved_at: AwareDatetime | None = None


class SourceStatus(_Model):
    """Registry entry and health of one source."""

    source_id: str
    kind: str
    name: str
    enabled: bool = True
    interval_min: int = PField(default=60, gt=0)
    state: SourceState = SourceState.OK
    fail_count: int = PField(default=0, ge=0)
    paused_until: AwareDatetime | None = None
    last_ok_at: AwareDatetime | None = None
    last_error: str | None = None
    last_item_count: int = PField(default=0, ge=0)


class RunRecord(_Model):
    """One row of run history (the ``runs`` table)."""

    id: str
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    status: RunStatus
    trace_file: str | None = None
    counts: dict[str, int] = PField(default_factory=dict)


_WS = re.compile(r"\s+")


def normalize_term(term: str) -> str:
    """Case-folded, whitespace-collapsed form used for the glossary's unique key."""
    return _WS.sub(" ", term.strip()).casefold()


class GlossaryTerm(_Model):
    """A specialized term with a plain-English explanation."""

    id: int | None = None
    term: str = PField(min_length=1, max_length=60)
    norm_term: str = ""
    expansion: str | None = None  # only for acronyms
    explanation: str = PField(min_length=1, max_length=600)
    aliases: list[str] = PField(default_factory=list)
    fields: list[Field] = PField(default_factory=list, max_length=MAX_FIELDS_PER_STORY)
    status: TermStatus
    first_story_id: int | None = None
    mention_count: int = PField(default=0, ge=0)
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def _fill_norm(self) -> Self:
        expected = normalize_term(self.term)
        if self.norm_term != expected:
            # validate_assignment re-runs this validator; assign only when it changes.
            object.__setattr__(self, "norm_term", expected)
        return self

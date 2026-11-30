"""Junk rules, AI allowlist, popularity gates and probation (S03 T03).

Order for one item: junk rules (ads, courses, giveaways, hiring, webinars) → AI allowlist
(general sources only) → popularity gate. An item that fails *only* the gate goes on
probation for 72 h; if a later fetch shows it passing while on probation it is promoted.
Rules live in editable text files in ``pipeline/rules/``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from importlib import resources

from agentware.models import DropReason, RawItem

JUNK_FILES: tuple[tuple[str, DropReason], ...] = (
    ("spam.txt", DropReason.SPAM),
    ("ads.txt", DropReason.AD),
    ("giveaways.txt", DropReason.GIVEAWAY),
    ("hiring.txt", DropReason.HIRING),
    ("webinars.txt", DropReason.WEBINAR),
    ("courses.txt", DropReason.COURSE),
)
PROBATION = timedelta(hours=72)
TEXT_PREFIX = 300

# Kinds whose every item is about AI (no allowlist check). RSS feeds are AI-only unless the
# user added them (ids "rss:custom:...").
AI_ONLY_KINDS = frozenset({"arxiv", "hf_papers", "hf_models", "github_search", "github_releases"})

# Research papers are not ads or job posts: titles like "sponsored search auctions" or
# "bias in hiring" are topics, so the junk word rules do not apply to them.
NO_JUNK_KINDS = frozenset({"arxiv"})


class Relevance(StrEnum):
    AI = "ai"
    AMBIGUOUS = "ambiguous"
    OFF_TOPIC = "off_topic"


@dataclass(frozen=True)
class Rule:
    reason: DropReason
    pattern: re.Pattern[str]


def _lines(name: str) -> list[str]:
    text = resources.files("agentware.pipeline").joinpath("rules", name).read_text("utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]


def load_junk_rules() -> list[Rule]:
    return [
        Rule(reason, re.compile(line, re.IGNORECASE))
        for name, reason in JUNK_FILES
        for line in _lines(name)
    ]


def load_allowlist() -> tuple[list[re.Pattern[str]], list[re.Pattern[str]]]:
    strong: list[re.Pattern[str]] = []
    weak: list[re.Pattern[str]] = []
    target = strong
    for line in _lines("ai_allowlist.txt"):
        if line == "[strong]":
            target = strong
        elif line == "[weak]":
            target = weak
        else:
            target.append(re.compile(line, re.IGNORECASE))
    return strong, weak


def is_ai_only(source_id: str, kind: str) -> bool:
    if kind in AI_ONLY_KINDS:
        return True
    return kind == "rss" and not source_id.startswith("rss:custom:")


# --- popularity gates -----------------------------------------------------------------

Velocity = Callable[[RawItem], float | None]  # stars gained in ~24 h, or None if unknown


@dataclass(frozen=True)
class Gates:
    github_stars: float = 50
    github_stars_gained_24h: float = 25
    hn_points: float = 20
    hf_paper_upvotes: float = 5
    hf_model_likes: float = 20
    bluesky_likes_reposts: float = 30


def passes_gate(item: RawItem, kind: str, gates: Gates, velocity: Velocity) -> bool:
    metric = item.metric_value
    if kind == "github_search":
        # The spec's second GitHub gate, "pushed_at within 30 days", is not applied:
        # RawItem has no pushed_at field (the collector only writes "Last push: <date>" into
        # the untrusted free text). Add it once the contract carries the field.
        if metric is not None and metric >= gates.github_stars:
            return True
        gained = velocity(item)
        return gained is not None and gained >= gates.github_stars_gained_24h
    threshold = {
        "hackernews": gates.hn_points,
        "hf_papers": gates.hf_paper_upvotes,
        "hf_models": gates.hf_model_likes,
        "bluesky": gates.bluesky_likes_reposts,
    }.get(kind)
    if threshold is None:  # lab blogs, releases, custom RSS: no gate
        return True
    return metric is not None and metric >= threshold


# --- the filter -------------------------------------------------------------------------


class Verdict(StrEnum):
    KEEP = "keep"
    DROP = "drop"
    PROBATION = "probation"
    PROMOTED = "promoted"


@dataclass(frozen=True)
class FilterResult:
    verdict: Verdict
    reason: DropReason | None = None
    rule: str | None = None  # the pattern that fired, for the trace
    relevance: Relevance = Relevance.AI
    probation_until: datetime | None = None


class JunkFilter:
    def __init__(
        self,
        *,
        rules: list[Rule] | None = None,
        allowlist: tuple[list[re.Pattern[str]], list[re.Pattern[str]]] | None = None,
        gates: Gates | None = None,
    ) -> None:
        self._rules = rules if rules is not None else load_junk_rules()
        self._strong, self._weak = allowlist if allowlist is not None else load_allowlist()
        self._gates = gates or Gates()

    def relevance(self, text: str) -> Relevance:
        if any(p.search(text) for p in self._strong):
            return Relevance.AI
        if any(p.search(text) for p in self._weak):
            return Relevance.AMBIGUOUS
        return Relevance.OFF_TOPIC

    def junk(self, text: str) -> Rule | None:
        for rule in self._rules:
            if rule.pattern.search(text):
                return rule
        return None

    def check(
        self,
        item: RawItem,
        *,
        kind: str,
        now: datetime,
        velocity: Velocity,
        corroborates: bool = False,
    ) -> FilterResult:
        """``corroborates``: the item has the same link or entity as a story we already kept.
        Junk rules still apply, but it skips the allowlist and the popularity gate: it is
        one more source for a known story, which is what "seen in N sources" counts."""
        text = f"{item.title}\n{item.text[:TEXT_PREFIX]}"
        rule = None if kind in NO_JUNK_KINDS else self.junk(text)
        if rule is not None:
            return FilterResult(Verdict.DROP, rule.reason, rule=rule.pattern.pattern)
        if corroborates:
            gated = item.drop_reason is DropReason.LOW_POPULARITY
            return FilterResult(Verdict.PROMOTED if gated else Verdict.KEEP)

        relevance = Relevance.AI
        if not is_ai_only(item.source_id, kind):
            relevance = self.relevance(text)
            if relevance is Relevance.OFF_TOPIC:
                return FilterResult(Verdict.DROP, DropReason.OFF_TOPIC, relevance=relevance)

        was_gated = item.drop_reason is DropReason.LOW_POPULARITY
        if passes_gate(item, kind, self._gates, velocity):
            if not was_gated:
                return FilterResult(Verdict.KEEP, relevance=relevance)
            if item.probation_until is not None and item.probation_until > now:
                return FilterResult(Verdict.PROMOTED, relevance=relevance)
            # Probation is over: it does not come back.
            return FilterResult(
                Verdict.DROP,
                DropReason.LOW_POPULARITY,
                relevance=relevance,
                probation_until=item.probation_until,
            )

        # Failed only the popularity gate.
        until = now + PROBATION if item.probation_until is None else item.probation_until
        if until > now:
            return FilterResult(
                Verdict.PROBATION,
                DropReason.LOW_POPULARITY,
                relevance=relevance,
                probation_until=until,
            )
        return FilterResult(
            Verdict.DROP, DropReason.LOW_POPULARITY, relevance=relevance, probation_until=until
        )

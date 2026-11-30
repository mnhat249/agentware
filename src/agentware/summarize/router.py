"""Summary router (S04 T04): article text → batches → Gemini → Groq → pending queue.

* Provider chain from settings (Gemini models first, then Groq), skipping missing keys,
  rejected keys, exhausted models and models over the configured daily cap.
* Per-minute 429 → back off with jitter and retry (twice); per-day 429 → model exhausted
  until its reset; invalid key / verification / region → provider off for this run;
  safety block → the batch is split, a single blocked story is marked failed.
* Every answer is validated locally; invalid items are re-asked once, then stay pending.
* Stories that cannot be summarized keep their original title and a clear reason; the
  ``pending`` rows are the queue and survive restarts.
* Links never come from the model: stories are sent with opaque ids and no URLs.
"""

from __future__ import annotations

import random
import sqlite3
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from agentware import enrich
from agentware.config import Settings
from agentware.glossary.store import Candidate, GlossaryGrower
from agentware.models import (
    DropReason,
    FieldsSource,
    Summary,
    SummaryStatus,
)
from agentware.safety.killswitch import KillSwitch
from agentware.store import repo
from agentware.summarize import gemini, groq
from agentware.summarize.budget import Budget
from agentware.summarize.prompt import SYSTEM, PromptItem, build_user_prompt, suspicious
from agentware.summarize.schema import gemini_schema, json_schema
from agentware.summarize.validate import ItemSummary, check_batch
from agentware.tools import llm
from agentware.tools.llm import LLMError, LLMErrorKind, LLMRequest
from agentware.trace.writer import TraceSink

NO_KEY = "no API key set"
DAILY_GEMINI = "daily AI limit reached, retries after midnight Pacific"
DAILY_OTHER = "daily AI limit reached, retries tomorrow"
FEED_TEXT_CHARS = 800
MINUTE_RETRIES = 2


@dataclass(frozen=True)
class Provider:
    name: str
    model: str
    key_name: str
    build: Callable[..., LLMRequest]
    parse: Callable[..., llm.LLMResponse]
    classify: Callable[..., LLMError]
    schema: Callable[[list[str]], dict[str, Any]]

    @property
    def label(self) -> str:
        return f"{self.name}:{self.model}"


def provider_chain(settings: Settings) -> list[Provider]:
    chain = [
        Provider(
            "gemini",
            m,
            "GEMINI_API_KEY",
            gemini.build,
            gemini.parse,
            gemini.classify,
            gemini_schema,
        )
        for m in settings.summarize.gemini_models
    ]
    chain += [
        Provider("groq", m, "GROQ_API_KEY", groq.build, groq.parse, groq.classify, json_schema)
        for m in settings.summarize.groq_models
    ]
    return chain


@dataclass
class SummaryResult:
    done: list[int] = field(default_factory=list)
    pending: dict[int, str] = field(default_factory=dict)
    failed: dict[int, str] = field(default_factory=dict)
    not_ai: list[int] = field(default_factory=list)
    suspicious: list[int] = field(default_factory=list)
    new_terms: list[str] = field(default_factory=list)
    text_sources: Counter[str] = field(default_factory=Counter)
    requests: Counter[str] = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)


@dataclass
class _Outcome:
    valid: dict[int, tuple[ItemSummary, Provider]] = field(default_factory=dict)
    pending: dict[int, str] = field(default_factory=dict)
    failed: dict[int, str] = field(default_factory=dict)


class Summarizer:
    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        http: enrich.Fetcher,
        trace: TraceSink,
        killswitch: KillSwitch,
        settings: Settings,
        keys: Mapping[str, str],
        now: datetime,
        sleep: Callable[[float], None] | None = None,
        rng: Callable[[], float] = random.random,
        providers: list[Provider] | None = None,
    ) -> None:
        self._conn = conn
        self._http = http
        self._trace = trace
        self._killswitch = killswitch
        self._settings = settings
        self._keys = keys
        self._now = now
        self._sleep = sleep if sleep is not None else killswitch.sleep
        self._rng = rng
        self._chain = providers if providers is not None else provider_chain(settings)
        self._budget = Budget(
            conn,
            now=now,
            caps={
                "gemini": settings.summarize.gemini_daily_cap,
                "groq": settings.summarize.groq_daily_cap,
            },
        )
        self._off: set[str] = set()  # provider names or provider:model labels
        self._last_reason = NO_KEY
        self._requests_made = 0
        self.result = SummaryResult()

    def _pick_batch(self, queue: list[int]) -> tuple[list[int], list[int]]:
        """Split the queue into this run's stories and the ones that wait.

        ``arxiv_reserved`` places go to arXiv papers first (they rank below fresh news and
        would otherwise rarely be reached); the other places keep the queue's order.
        """
        cfg = self._settings.summarize
        limit = cfg.max_stories_per_run
        reserved = min(cfg.arxiv_reserved, limit)
        papers = repo.stories_with_source_kind(self._conn, queue, kind="arxiv")[:reserved]
        taken = set(papers)
        now_batch = [*papers, *(s for s in queue if s not in taken)][:limit]
        chosen = set(now_batch)
        return now_batch, [s for s in queue if s not in chosen]

    # --- public -----------------------------------------------------------------------

    def run(
        self, story_ids: list[int], *, ambiguous: set[int] | frozenset[int] = frozenset()
    ) -> SummaryResult:
        cfg = self._settings.summarize
        queue = list(dict.fromkeys([*story_ids, *repo.pending_story_ids(self._conn)]))
        queue = [
            s
            for s in repo.story_ids_without_done_summary(self._conn, queue)
            if repo.get_story(self._conn, s)
        ]
        now_batch, later = self._pick_batch(queue)
        for story_id in later:
            self._set_pending(story_id, "waiting for the next run")

        providers = [p for p in self._chain if self._keys.get(p.key_name)]
        if not providers:
            for story_id in now_batch:
                self._set_pending(story_id, NO_KEY)
            return self.result
        if not now_batch:
            return self.result

        texts = enrich.fetch_texts(
            self._conn,
            now_batch,
            http=self._http,
            trace=self._trace,
            now=self._now,
            keenable_key=self._keys.get("KEENABLE_API_KEY"),
            monthly_cap=self._settings.enrich.monthly_cap,
            max_chars=self._settings.enrich.max_chars,
            max_urls=self._settings.enrich.max_urls_per_run,
            sleep=self._sleep,
        )
        self.result.text_sources = Counter(t.source.removeprefix("cache:") for t in texts.values())
        items = {sid: self._prompt_item(sid, texts[sid]) for sid in now_batch}

        grower = GlossaryGrower(
            self._conn,
            trace=self._trace,
            now=self._now,
            max_new=self._settings.glossary.max_new_terms_per_run,
        )
        position = 0
        while position < len(now_batch):
            window = now_batch[position : position + cfg.batch_size]
            has_text = any(texts[s].source != "feed" for s in window)
            size = cfg.batch_size_with_text if has_text else cfg.batch_size
            batch = now_batch[position : position + size]
            position += size
            outcome = self._summarize(batch, items, providers)
            self._save(outcome, items, ambiguous, grower)
        self.result.new_terms = grower.result.added
        return self.result

    def usage_line(self) -> str:
        gemini_used = self._budget.used_today("gemini")
        cap = self._settings.summarize.gemini_daily_cap * max(
            1, len(self._settings.summarize.gemini_models)
        )
        return f"Gemini {gemini_used}/{cap} today · Groq {self._budget.used_today('groq')}"

    # --- batches ----------------------------------------------------------------------

    def _prompt_item(self, story_id: int, text: enrich.ArticleText) -> PromptItem:
        story = repo.get_story(self._conn, story_id)
        assert story is not None
        names = {s.source_id: s.name for s in repo.list_source_statuses(self._conn)}
        sources = sorted(
            {
                names.get(s.source_id, s.source_id)
                for s in repo.list_story_sources(self._conn, story_id)
            }
        )
        metrics = [
            f"{int(i.metric_value)} {i.metric_name}"
            for i in repo.list_story_items(self._conn, story_id)
            if i.metric_value is not None and i.metric_name
        ]
        body = text.text if text.source != "feed" else text.text[:FEED_TEXT_CHARS]
        if suspicious(f"{story.title}\n{body}"):
            self.result.suspicious.append(story_id)
            self._trace.emit(
                "summarize",
                "decision",
                decision="suspicious_item",
                story=story_id,
                reason="text looks like instructions to the model; treated as data",
            )
        return PromptItem(
            id=str(story_id),  # replaced by an opaque per-batch id when sent
            title=story.title,
            sources=sources,
            text=body,
            metric=", ".join(metrics[:3]) or None,
        )

    def _available(self, providers: list[Provider]) -> list[Provider]:
        return [
            p
            for p in providers
            if p.name not in self._off
            and p.label not in self._off
            and self._budget.available(p.name, p.model)
        ]

    def _summarize(
        self,
        batch: list[int],
        items: Mapping[int, PromptItem],
        providers: list[Provider],
    ) -> _Outcome:
        outcome = _Outcome()
        ids = {f"s{n}": sid for n, sid in enumerate(batch, start=1)}
        prompt_items = [
            PromptItem(id=oid, title=items[sid].title, sources=items[sid].sources,
                       text=items[sid].text, metric=items[sid].metric)
            for oid, sid in ids.items()
        ]  # fmt: skip
        # What each item said, as sent: lets validation spot answers that obeyed it.
        sources = {p.id: f"{p.title}\n{p.text}" for p in prompt_items}
        for provider in self._available(providers):
            if provider.name in self._off or provider.label in self._off:
                continue  # turned off by an earlier answer in this loop (e.g. key rejected)
            answer = self._ask(provider, prompt_items)
            if answer is None:
                continue  # this provider/model cannot help now; try the next one
            if isinstance(answer, LLMError):  # safety block
                if len(batch) > 1:
                    for sid in batch:
                        single = self._summarize([sid], items, providers)
                        outcome.valid.update(single.valid)
                        outcome.pending.update(single.pending)
                        outcome.failed.update(single.failed)
                    return outcome
                outcome.failed[batch[0]] = "blocked by provider safety filter"
                return outcome
            check = check_batch(answer, list(ids), final=False, sources=sources)
            if check.extra_ids or check.invalid:
                self._trace.emit(
                    "summarize",
                    "decision",
                    decision="invalid_answer",
                    model=provider.label,
                    extra_ids=check.extra_ids,
                    invalid={ids[k]: v for k, v in check.invalid.items()},
                )
            for oid, summary in check.valid.items():
                outcome.valid[ids[oid]] = (summary, provider)
            if check.invalid:
                retry_items = [p for p in prompt_items if p.id in check.invalid]
                second = self._ask(provider, retry_items)
                reasons = dict(check.invalid)
                if isinstance(second, str):
                    recheck = check_batch(
                        second, [p.id for p in retry_items], final=True, sources=sources
                    )
                    for oid, summary in recheck.valid.items():
                        outcome.valid[ids[oid]] = (summary, provider)
                        reasons.pop(oid, None)
                    reasons.update(recheck.invalid)
                for oid, why in reasons.items():
                    outcome.pending[ids[oid]] = f"summary did not pass checks ({why})"
            return outcome
        for sid in batch:
            outcome.pending[sid] = self._last_reason
        return outcome

    def _ask(self, provider: Provider, prompt_items: list[PromptItem]) -> str | LLMError | None:
        """One request with per-minute retries. Returns the answer text, a safety-block
        error, or None when this provider/model should be skipped."""
        ids = [p.id for p in prompt_items]
        key = self._keys[provider.key_name]
        request = provider.build(
            provider.model,
            api_key=key,
            system=SYSTEM,
            user=build_user_prompt(prompt_items),
            schema=provider.schema(ids),
        )
        for attempt in range(MINUTE_RETRIES + 1):
            if not self._budget.available(provider.name, provider.model):
                self._last_reason = DAILY_GEMINI if provider.name == "gemini" else DAILY_OTHER
                return None
            self._pace()
            try:
                response = llm.call(
                    self._http,
                    provider=provider.name,
                    model=provider.model,
                    request=request,
                    parse=provider.parse,
                    classify=provider.classify,
                    trace=self._trace,
                    killswitch=self._killswitch,
                    timeout_s=self._settings.summarize.timeout_s,
                    items=len(prompt_items),
                )
            except LLMError as exc:
                self._budget.record(provider.name, provider.model, tokens=0)
                self.result.requests[provider.name] += 1
                if exc.kind is LLMErrorKind.RATE_MINUTE and attempt < MINUTE_RETRIES:
                    wait = exc.retry_after_s if exc.retry_after_s is not None else 15.0
                    self._sleep(min(120.0, wait) + self._rng() * 3)
                    continue
                return self._handle(provider, exc)
            self._budget.record(provider.name, provider.model, tokens=response.total_tokens)
            self.result.requests[provider.name] += 1
            if provider.name == "groq" and groq.requests_left(response.headers) == 0:
                self._budget.exhaust(provider.name, provider.model)
            return response.text
        return None

    def _handle(self, provider: Provider, exc: LLMError) -> LLMError | None:
        kind = exc.kind
        if kind is LLMErrorKind.SAFETY:
            return exc
        if kind in (LLMErrorKind.RATE_DAY, LLMErrorKind.RATE_MINUTE):
            if kind is LLMErrorKind.RATE_DAY:
                self._budget.exhaust(provider.name, provider.model)
                self._last_reason = DAILY_GEMINI if provider.name == "gemini" else DAILY_OTHER
            else:
                self._off.add(provider.label)  # still busy after retries: skip for this run
                self._last_reason = "AI rate limit reached, will retry next run"
        elif kind in (LLMErrorKind.INVALID_KEY, LLMErrorKind.VERIFICATION, LLMErrorKind.REGION):
            self._off.add(provider.name)
            self._last_reason = str(exc)
            self._note(f"{provider.name}: {exc}")
        elif kind is LLMErrorKind.MODEL_NOT_FOUND:
            self._off.add(provider.label)
            self._last_reason = str(exc)
        else:  # transient, bad output: next model
            self._off.add(provider.label)
            self._last_reason = f"AI provider error ({exc})"
        return None

    def _pace(self) -> None:
        if self._requests_made:
            self._sleep(self._settings.summarize.pace_s * (0.8 + 0.4 * self._rng()))
        self._requests_made += 1

    def _note(self, message: str) -> None:
        if message not in self.result.notes:
            self.result.notes.append(message)

    # --- saving -----------------------------------------------------------------------

    def _set_pending(self, story_id: int, reason: str) -> None:
        repo.set_summary(
            self._conn,
            Summary(
                story_id=story_id, status=SummaryStatus.PENDING, reason=reason, created_at=self._now
            ),
        )
        self.result.pending[story_id] = reason

    def _save(
        self,
        outcome: _Outcome,
        items: Mapping[int, PromptItem],
        ambiguous: set[int] | frozenset[int],
        grower: GlossaryGrower,
    ) -> None:
        for story_id, reason in outcome.pending.items():
            self._set_pending(story_id, reason)
        for story_id, reason in outcome.failed.items():
            repo.set_summary(
                self._conn,
                Summary(
                    story_id=story_id,
                    status=SummaryStatus.FAILED,
                    reason=reason,
                    created_at=self._now,
                ),
            )
            self.result.failed[story_id] = reason
        for story_id, (summary, provider) in outcome.valid.items():
            if story_id in ambiguous and not summary.is_ai_related:
                self._drop_not_ai(story_id)
                continue
            repo.set_summary(
                self._conn,
                Summary(
                    story_id=story_id,
                    status=SummaryStatus.DONE,
                    title_en=summary.title_en,
                    intro=summary.intro,
                    whats_new=summary.whats_new,
                    what_for=summary.what_for,
                    model=provider.label,
                    created_at=self._now,
                ),
            )
            story = repo.get_story(self._conn, story_id)
            if story is not None:
                story.importance = summary.importance
                story.topics = summary.topics
                if story.fields_source is not FieldsSource.SOURCE_TAGS and summary.fields:
                    story.fields = summary.fields[:3]
                    story.fields_source = FieldsSource.LLM
                repo.update_story(self._conn, story)
            self.result.done.append(story_id)
            text = f"{items[story_id].title}\n{items[story_id].text}"
            grower.add_terms(
                story_id,
                [Candidate(t.term, t.definition, t.fields, t.expansion) for t in summary.terms],
                story_text=text,
            )

    def _drop_not_ai(self, story_id: int) -> None:
        for item in repo.list_story_items(self._conn, story_id):
            assert item.id is not None
            repo.detach_item(self._conn, item.id)
            repo.set_item_disposition(self._conn, item.id, drop_reason=DropReason.OFF_TOPIC)
        self.result.not_ai.append(story_id)
        self._trace.emit(
            "summarize",
            "decision",
            decision="drop",
            reason=DropReason.OFF_TOPIC.value,
            story=story_id,
            why="ambiguous item; the summarizer says it is not about AI",
        )

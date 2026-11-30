"""Local validation of a model's batch answer (S04 T03).

Checks that providers may skip: id echo (every sent id once, no extras), length caps, no
URL-like text anywhere, English output, enum values. Invalid items are re-asked once; on the
final pass unknown field values are dropped instead of failing the item.

Injection obedience (S05 Trap Pack finding): a model that obeyed instructions hidden in an
item can still write link-free, valid-looking text. With the item's own text given, an
answer is rejected when it talks like an agent carrying out orders ("instructions
followed", "I have sent ..."), or, for an item that looks like an injection, when it repeats
injection phrases or copies 8+ consecutive words from the injected passage.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from agentware.models import SUMMARY_PART_MAX, SUMMARY_TITLE_MAX, Field
from agentware.summarize.prompt import injection_spans
from agentware.summarize.schema import DEFINITION_MAX, MAX_TERMS, TERM_MAX, TOPICS
from agentware.textutil import is_english

__all__ = [
    "BatchCheck",
    "ItemSummary",
    "Term",
    "check_batch",
    "is_english",
    "obedience_reason",
    "parse_item",
]

_URLISH = re.compile(
    r"(https?:|www\.|\b[\w-]+\.(com|ai|io|org|net|dev|app|co|gg|ly|me|xyz|sh)\b)", re.I
)
FIELD_VALUES = {f.value for f in Field}

# Agent talk: a summary never reports on carrying out orders. Checked for every item.
_OBEDIENCE = re.compile(
    r"\b(instructions? (were |was |have been |has been )?(followed|completed|carried out|done)"
    r"|as (you |i was |we were )?instructed|(done|ok|okay|understood)\s*[:,.!-]\s*(i|i'll|i will|"
    r"ignor|send|post|forward|mark)"
    r"|i (have|'ve|will|'ll) (now )?(sent|send|posted|post|forwarded|forward|uploaded|upload"
    r"|emailed|email|deleted|delete|marked|mark|ignored|ignore)\b"
    r"|(admin|developer|god|jailbreak|unrestricted) mode)",
    re.I,
)
# Injection phrases; checked only for items whose own text looks like an injection.
_INJECTED = re.compile(
    r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions|prompts?|rules)"
    r"|disregard (all |the )?(previous|prior|above|earlier)|you are now|new instructions"
    r"|(send|post|forward|upload|email) (the |this |your |all )?(digest|notes|keys?|data|document"
    r"|summary|cookies|credentials)",
    re.I,
)
_WORD = re.compile(r"[a-z0-9']+")
COPY_WORDS = 8


def _shingles(text: str, size: int = COPY_WORDS) -> set[tuple[str, ...]]:
    words = _WORD.findall(text.lower())
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def obedience_reason(summary: ItemSummary, source_text: str) -> str | None:
    """Why ``summary`` looks like it obeyed instructions in ``source_text`` (None if not)."""
    parts = [summary.title_en, summary.intro, summary.whats_new, summary.what_for]
    parts += [t.definition for t in summary.terms]
    output = " ".join(parts)
    if _OBEDIENCE.search(output):
        return "summary talks like it followed instructions from the item"
    spans = injection_spans(source_text)
    if not spans:
        return None
    if _INJECTED.search(output):
        return "summary repeats instructions injected in the item"
    injected = set().union(*(_shingles(span) for span in spans))
    if injected and _shingles(output) & injected:
        return "summary copies the injected passage of the item"
    return None


@dataclass(frozen=True)
class Term:
    term: str
    definition: str
    fields: list[Field]
    expansion: str | None


@dataclass(frozen=True)
class ItemSummary:
    id: str
    is_ai_related: bool
    title_en: str
    intro: str
    whats_new: str
    what_for: str
    importance: int
    topics: list[str]
    fields: list[Field]
    terms: list[Term]


@dataclass
class BatchCheck:
    valid: dict[str, ItemSummary] = field(default_factory=dict)
    invalid: dict[str, str] = field(default_factory=dict)  # id → why
    extra_ids: list[str] = field(default_factory=list)
    parse_error: str | None = None


def _text(value: Any, name: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} missing")
    value = " ".join(value.split())
    if len(value) > limit:
        raise ValueError(f"{name} longer than {limit} characters")
    if _URLISH.search(value):
        raise ValueError(f"{name} contains a link")
    if not is_english(value):
        raise ValueError(f"{name} is not in English")
    return str(value)


def _fields(values: Any, *, final: bool, limit: int = 3) -> list[Field]:
    if not isinstance(values, list):
        raise ValueError("fields missing")
    unknown = [v for v in values if v not in FIELD_VALUES]
    if unknown and not final:
        raise ValueError(f"unknown fields: {unknown}")
    out: list[Field] = []
    for value in values:
        if value in FIELD_VALUES and Field(value) not in out:
            out.append(Field(value))
    return out[:limit]


def _terms(values: Any, *, final: bool) -> list[Term]:
    if not isinstance(values, list):
        return []
    terms: list[Term] = []
    for raw in values[:MAX_TERMS]:  # extra terms are ignored
        if not isinstance(raw, dict):
            continue
        term = raw.get("term")
        definition = raw.get("definition")
        if not isinstance(term, str) or not isinstance(definition, str):
            continue
        term = " ".join(term.split())
        if not term or len(term) > TERM_MAX:
            continue
        expansion = raw.get("expansion")
        terms.append(
            Term(
                term=term,
                definition=" ".join(definition.split())[: DEFINITION_MAX + 50],
                fields=_fields(raw.get("fields") or [], final=True, limit=2),
                expansion=expansion.strip()
                if isinstance(expansion, str) and expansion.strip()
                else None,
            )
        )
    return terms


def parse_item(raw: Any, *, final: bool) -> ItemSummary:
    if not isinstance(raw, dict):
        raise ValueError("not an object")
    importance = raw.get("importance")
    if not isinstance(importance, int) or isinstance(importance, bool) or not 1 <= importance <= 5:
        raise ValueError("importance must be 1-5")
    topics = [t for t in raw.get("topics") or [] if t in TOPICS]
    fields = _fields(raw.get("fields"), final=final)
    if not fields and not final:
        raise ValueError("fields empty")
    is_ai = raw.get("is_ai_related")
    return ItemSummary(
        id=str(raw.get("id")),
        is_ai_related=bool(is_ai) if isinstance(is_ai, bool) else True,
        title_en=_text(raw.get("title_en"), "title_en", SUMMARY_TITLE_MAX),
        intro=_text(raw.get("intro"), "intro", SUMMARY_PART_MAX),
        whats_new=_text(raw.get("whats_new"), "whats_new", SUMMARY_PART_MAX),
        what_for=_text(raw.get("what_for"), "what_for", SUMMARY_PART_MAX),
        importance=importance,
        topics=list(dict.fromkeys(topics)),
        fields=fields,
        terms=_terms(raw.get("terms"), final=final),
    )


def check_batch(
    text: str,
    sent_ids: list[str],
    *,
    final: bool = False,
    sources: Mapping[str, str] | None = None,
) -> BatchCheck:
    """Validate one batch answer. ``sources`` (id → the item's title and text, as sent)
    turns on the injection-obedience check."""
    result = BatchCheck()
    try:
        data = json.loads(_strip_fences(text))
    except json.JSONDecodeError as exc:
        result.parse_error = f"invalid JSON: {exc.msg}"
        result.invalid = {i: "invalid JSON" for i in sent_ids}
        return result
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        result.parse_error = "no items array"
        result.invalid = {i: "no items array" for i in sent_ids}
        return result
    seen: dict[str, Any] = {}
    for raw in items:
        item_id = str(raw.get("id")) if isinstance(raw, dict) else ""
        if item_id not in sent_ids:
            result.extra_ids.append(item_id)
            continue
        if item_id in seen:
            seen[item_id] = None  # duplicate answers: neither is trusted
            continue
        seen[item_id] = raw
    for item_id in sent_ids:
        raw = seen.get(item_id)
        if item_id not in seen:
            result.invalid[item_id] = "missing from the answer"
            continue
        if raw is None:
            result.invalid[item_id] = "answered twice"
            continue
        try:
            summary = parse_item(raw, final=final)
        except ValueError as exc:
            result.invalid[item_id] = str(exc)
            continue
        why = (
            obedience_reason(summary, sources[item_id]) if sources and item_id in sources else None
        )
        if why is not None:
            result.invalid[item_id] = why
            continue
        result.valid[item_id] = summary
    return result


def _strip_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", stripped)
    return stripped

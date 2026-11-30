"""Local validation of a model's batch answer (S04 T03).

Checks that providers may skip: id echo (every sent id once, no extras), length caps, no
URL-like text anywhere, English output, enum values. Invalid items are re-asked once; on the
final pass unknown field values are dropped instead of failing the item.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from agentware.models import SUMMARY_PART_MAX, SUMMARY_TITLE_MAX, Field
from agentware.summarize.schema import DEFINITION_MAX, MAX_TERMS, TERM_MAX, TOPICS
from agentware.textutil import is_english

__all__ = ["BatchCheck", "ItemSummary", "Term", "check_batch", "is_english", "parse_item"]

_URLISH = re.compile(
    r"(https?:|www\.|\b[\w-]+\.(com|ai|io|org|net|dev|app|co|gg|ly|me|xyz|sh)\b)", re.I
)
FIELD_VALUES = {f.value for f in Field}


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


def check_batch(text: str, sent_ids: list[str], *, final: bool = False) -> BatchCheck:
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
            result.valid[item_id] = parse_item(raw, final=final)
        except ValueError as exc:
            result.invalid[item_id] = str(exc)
    return result


def _strip_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", stripped)
    return stripped

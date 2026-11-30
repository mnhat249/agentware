"""AI fields per story without an LLM call (S03 T06).

Cheapest signal first: source tags → keyword rules. S04's LLM fields win over rules, never
over source tags. A story's fields are the union over its items, at most 3, most specific
first.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

from agentware.models import MAX_FIELDS_PER_STORY, Field, FieldsSource, RawItem

# Most specific first; ML and DL are the broadest and go last.
SPECIFICITY: tuple[Field, ...] = (
    Field.CV,
    Field.SPEECH_AUDIO,
    Field.ROBOTICS,
    Field.RL,
    Field.MULTIMODAL,
    Field.GENERATIVE,
    Field.AGENTS,
    Field.AI_SAFETY,
    Field.MLOPS_INFRA,
    Field.NLP,
    Field.DL,
    Field.ML,
)
_RANK = {f: i for i, f in enumerate(SPECIFICITY)}


@dataclass(frozen=True)
class FieldsMap:
    tags: dict[str, tuple[Field, ...]]
    keywords: tuple[tuple[Field, re.Pattern[str]], ...]


@lru_cache(maxsize=1)
def load_fields_map() -> FieldsMap:
    text = resources.files("agentware.pipeline").joinpath("fields_map.toml").read_text("utf-8")
    data = tomllib.loads(text)
    tags = {
        str(tag).lower(): tuple(Field(v) for v in values)
        for tag, values in (data.get("source_tags") or {}).items()
    }
    keywords: list[tuple[Field, re.Pattern[str]]] = []
    for field_name, phrases in (data.get("keywords") or {}).items():
        field = Field(field_name)
        alternatives = "|".join(re.escape(p) for p in sorted(phrases, key=len, reverse=True))
        keywords.append(
            (field, re.compile(rf"(?<![\w-])(?:{alternatives})(?![\w-])", re.IGNORECASE))
        )
    return FieldsMap(tags=tags, keywords=tuple(keywords))


def order(fields: set[Field]) -> list[Field]:
    return sorted(fields, key=lambda f: _RANK[f])[:MAX_FIELDS_PER_STORY]


def from_tags(tags: list[str], fmap: FieldsMap | None = None) -> set[Field]:
    fmap = fmap or load_fields_map()
    found: set[Field] = set()
    for tag in tags:
        found.update(fmap.tags.get(tag.lower(), ()))
    return found


def from_keywords(text: str, fmap: FieldsMap | None = None) -> set[Field]:
    fmap = fmap or load_fields_map()
    return {field for field, pattern in fmap.keywords if pattern.search(text)}


def assign(
    items: list[RawItem],
    *,
    current_source: FieldsSource | None = None,
    current_fields: list[Field] | None = None,
    fmap: FieldsMap | None = None,
) -> tuple[list[Field], FieldsSource | None]:
    """Fields for a story made of ``items``; keeps LLM fields when only rules would apply."""
    fmap = fmap or load_fields_map()
    tagged: set[Field] = set()
    for item in items:
        tagged |= from_tags(item.source_tags, fmap)
    if tagged:
        return order(tagged), FieldsSource.SOURCE_TAGS
    if current_source is FieldsSource.LLM and current_fields:
        return list(current_fields), FieldsSource.LLM
    keyword_fields: set[Field] = set()
    for item in items:
        keyword_fields |= from_keywords(f"{item.title}\n{item.text}", fmap)
    if keyword_fields:
        return order(keyword_fields), FieldsSource.RULES
    return [], None

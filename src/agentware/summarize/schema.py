"""Output contract for one summary batch (S04 T03).

The same shape is sent to Gemini (``responseSchema``, OpenAPI subset) and Groq (strict
``json_schema``). Providers drop ``maxLength`` silently, so every limit is re-checked
locally in :mod:`agentware.summarize.validate`.
"""

from __future__ import annotations

from typing import Any

from agentware.models import (
    GLOSSARY_DEFINITION_MAX,
    GLOSSARY_TERM_MAX,
    SUMMARY_PART_MAX,
    SUMMARY_TITLE_MAX,
    Field,
)

TOPICS = ("New models", "Using Claude", "Image/video AI", "Agents", "Research", "Tools", "Other")
FIELDS = tuple(f.value for f in Field)
MAX_TERMS = 3
TERM_MAX = GLOSSARY_TERM_MAX
DEFINITION_MAX = GLOSSARY_DEFINITION_MAX


def _item_properties(ids: list[str], *, nullable: str) -> dict[str, Any]:
    """Properties of one item; ``nullable`` is how this provider marks optional values."""
    text = {"type": "string"}
    return {
        "id": {"type": "string", "enum": ids},
        "is_ai_related": {"type": "boolean"},
        "title_en": {**text, "description": f"<= {SUMMARY_TITLE_MAX} characters"},
        "intro": {**text, "description": f"<= {SUMMARY_PART_MAX} characters"},
        "whats_new": {**text, "description": f"<= {SUMMARY_PART_MAX} characters"},
        "what_for": {**text, "description": f"<= {SUMMARY_PART_MAX} characters"},
        "importance": {"type": "integer", "minimum": 1, "maximum": 5},
        "topics": {"type": "array", "items": {"type": "string", "enum": list(TOPICS)}},
        "fields": {
            "type": "array",
            "items": {"type": "string", "enum": list(FIELDS)},
            "minItems": 1,
            "maxItems": 3,
        },
        "terms": {
            "type": "array",
            "maxItems": MAX_TERMS,
            "items": {
                "type": "object",
                "properties": {
                    "term": {"type": "string"},
                    "definition": {"type": "string"},
                    "fields": {
                        "type": "array",
                        "items": {"type": "string", "enum": list(FIELDS)},
                    },
                    "expansion": _nullable_string(nullable),
                },
                "required": ["term", "definition", "fields", "expansion"],
            },
        },
    }


ITEM_REQUIRED = [
    "id",
    "is_ai_related",
    "title_en",
    "intro",
    "whats_new",
    "what_for",
    "importance",
    "topics",
    "fields",
    "terms",
]


def _nullable_string(style: str) -> dict[str, Any]:
    if style == "openapi":
        return {"type": "string", "nullable": True}
    return {"type": ["string", "null"]}


_STRICT_UNSUPPORTED = frozenset({"minItems", "maxItems", "minimum", "maximum"})


def _strip(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _strip(v) for k, v in node.items() if k not in _STRICT_UNSUPPORTED}
    if isinstance(node, list):
        return [_strip(v) for v in node]
    return node


def json_schema(ids: list[str]) -> dict[str, Any]:
    """Strict JSON Schema (Groq): every property required, no extra properties.

    Numeric and array-size limits are left out (not all strict decoders accept them); they
    are enforced locally like the length caps."""
    props = _strip(_item_properties(ids, nullable="json"))
    props["terms"]["items"]["additionalProperties"] = False
    item = {
        "type": "object",
        "properties": props,
        "required": ITEM_REQUIRED,
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"items": {"type": "array", "items": item}},
        "required": ["items"],
        "additionalProperties": False,
    }


def gemini_schema(ids: list[str]) -> dict[str, Any]:
    """Gemini ``responseSchema`` (OpenAPI subset: upper-case types, ``nullable``)."""

    def convert(node: Any) -> Any:
        if isinstance(node, dict):
            out: dict[str, Any] = {}
            for key, value in node.items():
                if key == "type" and isinstance(value, str):
                    out[key] = value.upper()
                elif key in ("description",):
                    out[key] = value
                else:
                    out[key] = convert(value)
            return out
        if isinstance(node, list):
            return [convert(v) for v in node]
        return node

    item: dict[str, Any] = {
        "type": "object",
        "properties": _item_properties(ids, nullable="openapi"),
        "required": ITEM_REQUIRED,
    }
    converted: dict[str, Any] = convert(
        {
            "type": "object",
            "properties": {"items": {"type": "array", "items": item}},
            "required": ["items"],
        }
    )
    return converted

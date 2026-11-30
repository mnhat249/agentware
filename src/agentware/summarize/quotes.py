"""Check a paper card against its source text (depth plan F7).

Models over-generalise and readers over-trust them, so every AI field of a paper card has to
carry a verbatim quote from the abstract. The check is plain string matching, done in code:
a field whose quote is not in the source is dropped and the UI says "not stated in the
abstract". No link, citation or BibTeX is ever taken from model output.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from agentware.summarize.prompt import suspicious

MIN_QUOTE = 15
MAX_QUOTE = 400
MAX_FIELD = 280
MAX_QUESTIONS = 3
CARD_FIELDS = ("problem", "method", "data", "results", "limitations")

_URL = re.compile(r"(https?://|www\.|\bdoi:|\barxiv:)\S*", re.IGNORECASE)
_MARKUP = re.compile(r"[`*_#\[\]<>]")
_DASHES = re.compile(r"[‐-―−]")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
_NOT_STATED = re.compile(r"^\W*(not stated|n/?a|none|unknown|not mentioned)\b", re.IGNORECASE)


def normalize(text: str) -> str:
    """Case, spacing, dash and quote-mark differences must not hide a real quote."""
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES)
    return " ".join(_DASHES.sub("-", text).casefold().split())


def quote_in_source(quote: str, source: str) -> bool:
    q = normalize(quote).strip(" .…\"'")
    return MIN_QUOTE <= len(q) <= MAX_QUOTE and q in normalize(source)


def _plain(text: object, limit: int) -> str | None:
    """Short plain text: no links, no markup, not an instruction, not a "not stated"."""
    if not isinstance(text, str):
        return None
    out = " ".join(text.split())
    if not out or len(out) > limit or _NOT_STATED.match(out):
        return None
    if _URL.search(out) or _MARKUP.search(out) or suspicious(out):
        return None
    return out


@dataclass(frozen=True)
class CardField:
    text: str
    quote: str


@dataclass(frozen=True)
class Question:
    question: str
    answer: str
    quote: str


@dataclass
class Checked:
    fields: dict[str, CardField | None]
    questions: list[Question]
    dropped: list[str]  # names removed, for the trace

    @property
    def empty(self) -> bool:
        return not any(self.fields.values()) and not self.questions

    def to_json(self) -> dict[str, Any]:
        return {
            "fields": {
                k: ({"text": v.text, "quote": v.quote} if v else None)
                for k, v in self.fields.items()
            },
            "questions": [
                {"question": q.question, "answer": q.answer, "quote": q.quote}
                for q in self.questions
            ],
        }


def check_card(raw: Any, source: str) -> Checked:
    """Keep only what the abstract backs up. ``raw`` is the parsed model answer."""
    data: dict[str, Any] = raw if isinstance(raw, dict) else {}
    fields: dict[str, CardField | None] = {}
    dropped: list[str] = []
    for name in CARD_FIELDS:
        text = _plain(data.get(name), MAX_FIELD)
        quote = data.get(f"{name}_quote")
        if text and isinstance(quote, str) and quote_in_source(quote, source):
            fields[name] = CardField(text, " ".join(quote.split()))
        else:
            fields[name] = None
            if data.get(name):
                dropped.append(name)
    questions: list[Question] = []
    for item in data.get("questions") or []:
        if not isinstance(item, dict) or len(questions) >= MAX_QUESTIONS:
            continue
        q, a = _plain(item.get("question"), 200), _plain(item.get("answer"), MAX_FIELD)
        quote = item.get("quote")
        if q and a and isinstance(quote, str) and quote_in_source(quote, source):
            questions.append(Question(q, a, " ".join(quote.split())))
        else:
            dropped.append("question")
    return Checked(fields, questions, dropped)

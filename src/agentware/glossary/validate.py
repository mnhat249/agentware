"""Which model-proposed terms may enter the glossary (S04 T06).

A term is rejected when it does not appear in the story's own title or text, is a product /
company / person / model name, is too generic, or its definition has a link, is too long,
is not English, or only repeats the term.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

from agentware.models import GLOSSARY_DEFINITION_MAX as DEFINITION_MAX
from agentware.models import GLOSSARY_TERM_MAX as TERM_MAX
from agentware.textutil import is_english

_URL = re.compile(r"(https?:|www\.|\b[\w-]+\.(com|ai|io|org|net|dev)\b)", re.IGNORECASE)


@dataclass(frozen=True)
class Lists:
    names: frozenset[str]
    generic: frozenset[str]


@lru_cache(maxsize=1)
def lists() -> Lists:
    text = resources.files("agentware.glossary").joinpath("blocklist.txt").read_text("utf-8")
    names: set[str] = set()
    generic: set[str] = set()
    target = names
    for raw in text.splitlines():
        line = raw.strip().lower()
        if not line or line.startswith("#"):
            continue
        if line == "[names]":
            target = names
        elif line == "[generic]":
            target = generic
        else:
            target.add(line)
    return Lists(frozenset(names), frozenset(generic))


def norm(term: str) -> str:
    """Case-folded, hyphens and underscores as spaces, single spaces."""
    return re.sub(r"\s+", " ", re.sub(r"[-_/]", " ", term)).strip().casefold()


def singular(text: str) -> str:
    """Crude singular of the last word ("decodings" → "decoding", "losses" → "loss")."""
    words = text.split(" ")
    last = words[-1]
    if len(last) > 4 and last.endswith("ies"):
        last = last[:-3] + "y"
    elif len(last) > 4 and last.endswith(("sses", "xes", "ches", "shes")):
        last = last[:-2]
    elif len(last) > 3 and last.endswith("s") and not last.endswith(("ss", "us", "is")):
        last = last[:-1]
    return " ".join([*words[:-1], last])


def key(term: str) -> str:
    """Comparison key: normalized and singular."""
    return singular(norm(term))


def appears_in(term: str, text: str) -> bool:
    """Whole-word, case-insensitive; hyphen/space variants and a plural 's' are accepted."""
    parts = [re.escape(p) for p in norm(term).split(" ") if p]
    if not parts:
        return False
    pattern = r"(?<![\w])" + r"[\s\-_/]+".join(parts) + r"(?:s|es)?(?![\w])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def is_name(term: str, story_text: str = "") -> bool:
    words = norm(term).split(" ")
    if any(w in lists().names for w in words):
        return True
    raw_words = term.split()
    # A single capitalized word that is not an acronym ("Claude", "Inkling") is a name —
    # unless the story also uses it in lower case ("Distillation" vs "... distillation ...").
    if len(raw_words) == 1 and raw_words[0][:1].isupper() and raw_words[0][1:].islower():
        lower = raw_words[0].lower()
        return re.search(rf"(?<![\w]){re.escape(lower)}(?![\w])", story_text) is None
    return False


def reject_reason(term: str, definition: str, *, story_text: str) -> str | None:
    if not term.strip() or len(term) > TERM_MAX:
        return "term empty or too long"
    if key(term) in {singular(g) for g in lists().generic} or norm(term) in lists().generic:
        return "too generic"
    if is_name(term, story_text):
        return "a name, not a term"
    if not appears_in(term, story_text):
        return "not in the story text"
    if not definition.strip():
        return "no definition"
    if len(definition) > DEFINITION_MAX:
        return "definition too long"
    if _URL.search(definition):
        return "definition contains a link"
    if not is_english(definition):
        return "definition not in English"
    if key(definition) == key(term) or len(definition.split()) < 4:
        return "definition only repeats the term"
    return None

"""Small text checks shared by the summarizer and the glossary."""

from __future__ import annotations

import unicodedata


def is_english(text: str) -> bool:
    """At least 85 % of letters are Latin (ASCII or accented). Short texts pass."""
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 8:
        return True
    latin = sum(1 for c in letters if "LATIN" in unicodedata.name(c, ""))
    return latin / len(letters) >= 0.85

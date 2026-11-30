"""BibTeX for papers (depth plan F20). Never written by a model.

An entry is either Semantic Scholar's own BibTeX (kept as is, with our citation key) or, when
that is missing or unusable, built from the arXiv metadata in ``paper_meta`` (title, authors,
arXiv id). Citation keys are stable and look like Better BibTeX's ``author + year + word``
(``ada2026offline``); a clash gets a letter (``ada2026offlinea``).
"""

from __future__ import annotations

import re
import unicodedata

from agentware.scholar.models import PaperMeta

_STOP_TITLE = frozenset(
    [
        "a",
        "an",
        "the",
        "on",
        "of",
        "for",
        "to",
        "in",
        "and",
        "with",
        "from",
        "by",
        "at",
        "via",
        "towards",
        "toward",
    ]
)
_SPECIAL = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "^": r"\^{}",
    "~": r"\~{}",
}
_ENTRY_HEAD = re.compile(r"^\s*@(?P<kind>[A-Za-z]+)\s*\{\s*[^,\s]*,")


def _ascii(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", folded.lower())


def escape(text: str) -> str:
    """Make free text safe inside a BibTeX field."""
    return "".join(_SPECIAL.get(c, c) for c in " ".join(text.split()))


def year_of(meta: PaperMeta) -> int | None:
    if meta.year:
        return meta.year
    match = re.match(r"(\d\d)(\d\d)\.", meta.arxiv_id)  # 2611.00001 = Nov 2026
    return 2000 + int(match.group(1)) if match else None


def base_key(meta: PaperMeta) -> str:
    """``lastname + year + first meaningful title word`` in ASCII lower case."""
    first = meta.authors[0] if meta.authors else ""
    parts = [p for p in re.split(r"[\s,]+", first) if p]
    # "Ada Lovelace" -> lovelace; "Lovelace, Ada" -> lovelace; "Ada L." -> ada
    last = parts[-1] if parts and len(_ascii(parts[-1])) > 1 else (parts[0] if parts else "")
    if "," in first:
        last = first.split(",")[0]
    word = next(
        (w for w in re.findall(r"[A-Za-z0-9]+", meta.title) if w.lower() not in _STOP_TITLE), ""
    )
    year = year_of(meta)
    key = f"{_ascii(last) or 'anon'}{year or ''}{_ascii(word)}"
    return key or f"arxiv{_ascii(meta.arxiv_id)}"


def assign_keys(metas: list[PaperMeta]) -> dict[str, str]:
    """arXiv id -> unique citation key, the same on every export for the same set."""
    keys: dict[str, str] = {}
    used: dict[str, int] = {}
    for meta in sorted(metas, key=lambda m: m.arxiv_id):
        base = base_key(meta)
        n = used.get(base, 0)
        used[base] = n + 1
        keys[meta.arxiv_id] = base if n == 0 else f"{base}{chr(ord('a') + n - 1)}"
    return keys


def _balanced(text: str) -> bool:
    depth = 0
    for c in text:
        depth += c == "{"
        depth -= c == "}"
        if depth < 0:
            return False
    return depth == 0


def _from_source(meta: PaperMeta, key: str) -> str | None:
    """Semantic Scholar's BibTeX with our key, when it is a single well-formed entry."""
    raw = (meta.bibtex or "").strip()
    head = _ENTRY_HEAD.match(raw)
    if not head or raw.count("@") != 1 or not _balanced(raw) or not raw.endswith("}"):
        return None
    return f"@{head['kind']}{{{key},{raw[head.end() :]}"


def _from_arxiv(meta: PaperMeta, key: str) -> str:
    fields = [("title", f"{{{escape(meta.title)}}}")]
    if meta.authors:
        fields.append(("author", "{" + " and ".join(escape(a) for a in meta.authors) + "}"))
    year = year_of(meta)
    if year:
        fields.append(("year", f"{{{year}}}"))
    fields += [
        ("eprint", f"{{{escape(meta.arxiv_id)}}}"),
        ("archivePrefix", "{arXiv}"),
        ("url", f"{{https://arxiv.org/abs/{meta.arxiv_id}}}"),
    ]
    body = ",\n".join(f"  {name} = {value}" for name, value in fields)
    return f"@misc{{{key},\n{body}\n}}"


def entry(meta: PaperMeta, key: str) -> str:
    return _from_source(meta, key) or _from_arxiv(meta, key)


def export(metas: list[PaperMeta]) -> tuple[str, dict[str, str]]:
    """The .bib text for ``metas`` (papers without a title are left out) and the key of each."""
    usable = [m for m in metas if m.title]
    keys = assign_keys(usable)
    by_id = {m.arxiv_id: m for m in usable}
    text = "\n\n".join(entry(by_id[i], keys[i]) for i in sorted(keys)) + ("\n" if keys else "")
    return text, keys

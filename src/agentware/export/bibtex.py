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
    taken: set[str] = set()
    for meta in sorted(metas, key=lambda m: m.arxiv_id):
        base = key = base_key(meta)
        n = 0
        while key in taken:
            n += 1
            key = base + _suffix(n)
        taken.add(key)
        keys[meta.arxiv_id] = key
    return keys


def _suffix(n: int) -> str:
    """1 -> a, 26 -> z, 27 -> aa."""
    letters = ""
    while n:
        n, rest = divmod(n - 1, 26)
        letters = chr(ord("a") + rest) + letters
    return letters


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


def export(
    metas: list[PaperMeta], keys: dict[str, str] | None = None
) -> tuple[str, dict[str, str]]:
    """The .bib text for ``metas`` (papers without a title are left out) and the key of each.

    Pass ``keys`` (from :func:`assign_keys` over a larger set) to export a subset with the same
    keys as the whole set.
    """
    usable = [m for m in metas if m.title]
    given = keys if keys is not None else assign_keys(usable)
    keys = {m.arxiv_id: given[m.arxiv_id] for m in usable}
    by_id = {m.arxiv_id: m for m in usable}
    text = "\n\n".join(entry(by_id[i], keys[i]) for i in sorted(keys)) + ("\n" if keys else "")
    return text, keys

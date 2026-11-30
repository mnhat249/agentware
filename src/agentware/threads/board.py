"""Related-work board of a thread (depth plan F23).

The reader writes the claims ("Methods that use X") and assigns papers to them. Export is
Markdown with citation keys plus the matching ``.bib``; the keys come from
:mod:`agentware.export.bibtex`, so the text and the bibliography always agree. The app writes
no claim and no sentence about a paper.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from agentware.export import bibtex
from agentware.scholar.models import clamp
from agentware.store import board, threads
from agentware.threads.service import ThreadError, parse_paper_ref

MAX_CLAIMS = 30


def add_claim(conn: sqlite3.Connection, thread_id: int, text: str) -> int:
    if threads.get_thread(conn, thread_id) is None:
        raise ThreadError("That thread no longer exists.")
    claim = clamp(text, 200)
    if not claim:
        raise ThreadError("Write the claim first.")
    if len(board.claims(conn, thread_id)) >= MAX_CLAIMS:
        raise ThreadError("That is a lot of claims - remove one first.")
    return board.add_claim(conn, thread_id, claim)


def assign(conn: sqlite3.Connection, claim_id: int, ref: str, on: bool) -> None:
    thread_id = board.claim_thread(conn, claim_id)
    arxiv_id = parse_paper_ref(ref)
    if thread_id is None or arxiv_id is None:
        raise ThreadError("Pick a claim and a paper from this thread.")
    if arxiv_id not in {p["arxiv_id"] for p in threads.thread_papers(conn, thread_id)}:
        raise ThreadError("That paper is not in this thread.")
    board.set_assigned(conn, claim_id, arxiv_id, on)


def view(conn: sqlite3.Connection, thread_id: int) -> dict[str, Any]:
    """Claims with their papers (title and citation key), and the papers not yet placed."""
    papers = threads.thread_papers(conn, thread_id)
    metas = board.metas(conn, [p["arxiv_id"] for p in papers])
    keys = bibtex.assign_keys(metas)
    titles = {p["arxiv_id"]: p["title"] for p in papers}

    def card(arxiv_id: str) -> dict[str, Any]:
        return {
            "arxiv_id": arxiv_id,
            "title": titles.get(arxiv_id) or arxiv_id,
            "key": keys.get(arxiv_id),
        }

    claims = board.claims(conn, thread_id)
    placed = {i for c in claims for i in c["papers"]}
    return {
        "claims": [{**c, "papers": [card(i) for i in c["papers"]]} for c in claims],
        "unplaced": [card(p["arxiv_id"]) for p in papers if p["arxiv_id"] not in placed],
    }


def export(conn: sqlite3.Connection, thread_id: int) -> tuple[str, str] | None:
    """``(markdown, bibtex)`` of the board, or None when the thread does not exist."""
    thread = threads.get_thread(conn, thread_id)
    if thread is None:
        return None
    claims = board.claims(conn, thread_id)
    placed = {i for c in claims for i in c["papers"]}
    # Keys come from all the thread's papers, so they match the board and the thread's .bib.
    in_thread = board.metas(conn, [p["arxiv_id"] for p in threads.thread_papers(conn, thread_id)])
    metas = [m for m in in_thread if m.arxiv_id in placed]
    bib, keys = bibtex.export(metas, bibtex.assign_keys(in_thread))
    lines = [f"# Related work: {thread.name}", ""]
    for c in claims:
        # A paper whose details are not fetched yet has no entry; name it so it is not lost.
        cites = ", ".join(f"@{keys[i]}" if i in keys else f"arXiv:{i}" for i in c["papers"])
        lines.append(f"- {c['text']}" + (f" [{cites}]" if cites else ""))
    lines += ["", "## References", ""]
    by_id = {m.arxiv_id: m for m in metas}
    for arxiv_id, key in sorted(keys.items(), key=lambda kv: kv[1]):
        m = by_id[arxiv_id]
        who = ", ".join(m.authors[:3]) + (" et al." if len(m.authors) > 3 else "")
        lines.append(f"- @{key}: {who + '. ' if who else ''}{m.title}. arXiv:{arxiv_id}")
    return "\n".join(lines) + "\n", bib

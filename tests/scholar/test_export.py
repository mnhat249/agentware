"""BibTeX export, compare view and related-work board. No network, no model."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agentware.export import bibtex
from agentware.scholar.models import PaperMeta
from agentware.store import paper_cards, papers, repo
from agentware.threads import board
from agentware.threads.service import ThreadError, ThreadService
from tests.app.conftest import add_story
from tests.ui.test_reader import reader

NOW = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
S2_BIB = "@article{Lovelace2026,\n title={Offline RL at scale},\n author={Ada Lovelace},\n year={2026}\n}"


def meta(arxiv_id: str, title: str, authors: list[str], **kw: object) -> PaperMeta:
    return PaperMeta(arxiv_id=arxiv_id, title=title, authors=authors, **kw)  # type: ignore[arg-type]


def check_bib(text: str) -> list[str]:
    """A structural BibTeX check (no TeX install needed): returns the keys, or raises."""
    keys: list[str] = []
    for chunk in filter(None, (c.strip() for c in re.split(r"\n(?=@)", text))):
        head = re.match(r"@(\w+)\{([^,\s]+),", chunk)
        assert head, f"bad entry head: {chunk[:40]!r}"
        assert chunk.endswith("}") and chunk.count("{") == chunk.count("}"), chunk
        assert re.search(r"title\s*=", chunk)
        keys.append(head[2])
    assert len(keys) == len(set(keys)), "duplicate keys"
    return keys


def test_keys_are_stable_ascii_and_unique() -> None:
    a = meta("2611.00001", "Offline RL at scale", ["Ada Lovelace"], year=2026)
    b = meta("2611.00002", "Offline methods for RL", ["Åda Lovelace"], year=2026)
    c = meta("2611.00003", "Offline agents", ["Lovelace, Ada"], year=2026)
    keys = bibtex.assign_keys([c, a, b])
    assert keys == {"2611.00001": "lovelace2026offline", "2611.00002": "lovelace2026offlinea",
                    "2611.00003": "lovelace2026offlineb"}  # fmt: skip
    assert bibtex.assign_keys([a, b, c]) == keys  # input order does not matter
    assert bibtex.base_key(meta("2611.9", "", [])) == "anon2026"  # year from the arXiv id


def test_source_bibtex_is_kept_with_our_key_and_bad_ones_are_rebuilt() -> None:
    good = meta("2611.00001", "Offline RL at scale", ["Ada Lovelace"], bibtex=S2_BIB, year=2026)
    assert bibtex.entry(good, "k1").startswith("@article{k1,\n title={Offline RL at scale}")
    for bad in ("@article{x, title={unbalanced", "not bibtex", "@a{x, t={1}} @b{y, t={2}}"):
        built = bibtex.entry(meta("2611.00002", "T", ["B K"], bibtex=bad), "k2")
        assert built.startswith("@misc{k2,") and "eprint = {2611.00002}" in built


def test_generated_entries_escape_special_characters_and_have_no_ai_text() -> None:
    nasty = meta("2611.00003", "Q&A for 100% of $x_1$ {drafts} #1", ["O'Neil & Co"], tldr="AI tldr",
                 abstract="AI abstract")  # fmt: skip
    text, keys = bibtex.export([nasty])
    assert r"Q\&A for 100\% of \$x\_1\$ \{drafts\} \#1" in text
    assert "AI tldr" not in text and "AI abstract" not in text
    check_bib(text)
    assert list(keys) == ["2611.00003"]
    assert bibtex.export([meta("2611.1", "", [])]) == ("", {})  # no title, no entry


def test_export_scopes_write_a_valid_bib_file(db: sqlite3.Connection, tmp_path: Path) -> None:
    saved = add_story(db, 1, summary="Intro")
    other = add_story(db, 2, summary="Intro")
    papers.upsert_paper(
        db, meta("2611.00001", "Offline RL", ["Ada L"], bibtex=S2_BIB, story_id=saved), NOW
    )
    papers.upsert_paper(db, meta("2611.00002", "Another paper", ["Bo K"], story_id=other), NOW)
    repo.toggle_saved(db, saved, at=NOW)
    r = reader()
    out = r.export_bibtex("saved")
    assert out["ok"] is True and out["count"] == 1
    assert check_bib(Path(out["path"]).read_text(encoding="utf-8")) == ["ada2026offline"]
    sel = r.export_bibtex("stories", [saved, other, 424242])
    assert sel["count"] == 2 and sel["skipped"] == 0
    assert len(check_bib(Path(sel["path"]).read_text(encoding="utf-8"))) == 2
    assert r.export_bibtex("stories", [424242])["ok"] is False
    assert r.export_bibtex("nonsense")["ok"] is False
    assert Path(out["path"]).parent.name == "exports"


def test_compare_needs_two_to_four_and_reuses_stored_cards(db: sqlite3.Connection) -> None:
    ids = []
    for n in range(1, 4):
        sid = add_story(db, n, summary="Intro")
        ids.append(sid)
        papers.upsert_paper(
            db, meta(f"2611.0000{n}", f"Paper {n}", ["Ada"], story_id=sid, year=2026), NOW
        )
    field = {"text": "Does X.", "quote": "quote that is in the abstract"}
    paper_cards.save_card(
        db,
        "2611.00001",
        {"fields": {"method": field, "problem": None}, "questions": []},
        model="m",
        now=NOW,
    )
    r = reader()
    assert r.compare_papers(ids[:1])["ok"] is False
    assert r.compare_papers([*ids, 9, 10])["ok"] is False
    got = r.compare_papers(ids)
    assert got["ok"] is True and [p["title"] for p in got["papers"]] == [
        "Paper 1",
        "Paper 2",
        "Paper 3",
    ]
    assert got["papers"][0]["fields"]["method"] == field and got["papers"][1]["fields"] == {}
    assert len(r.comparable_papers()) == 3


def test_board_claims_papers_and_export(db: sqlite3.Connection, tmp_path: Path) -> None:
    papers.upsert_paper(
        db,
        meta("2611.00001", "Offline RL at scale", ["Ada Lovelace"], bibtex=S2_BIB, year=2026),
        NOW,
    )
    papers.upsert_paper(db, meta("2611.00002", "Conservative critics", ["Bo Kim"], year=2025), NOW)
    svc = ThreadService(db, lambda: NOW)
    tid = svc.create("Efficient RL", [], ["2611.00001", "2611.00002"])
    claim = board.add_claim(db, tid, "Methods that penalise out-of-distribution actions")
    board.assign(db, claim, "2611.00001", True)
    board.assign(db, claim, "arxiv.org/abs/2611.00002v2", True)
    other = board.add_claim(db, tid, "Methods that scale the data")
    view = board.view(db, tid)
    assert [len(c["papers"]) for c in view["claims"]] == [2, 0] and view["unplaced"] == []
    assert view["claims"][0]["papers"][0]["key"] == "lovelace2026offline"

    markdown, bib = board.export(db, tid) or ("", "")
    keys = check_bib(bib)
    assert set(keys) == {"lovelace2026offline", "kim2025conservative"}
    assert (
        "- Methods that penalise out-of-distribution actions [@lovelace2026offline, @kim2025conservative]"
        in markdown
    )
    for key in keys:  # every citation in the text has a bibliography entry
        assert f"@{key}" in markdown
    assert "- Methods that scale the data\n" in markdown

    board.assign(db, claim, "2611.00002", False)
    assert [len(c["papers"]) for c in board.view(db, tid)["claims"]] == [1, 0]
    for bad in (lambda: board.add_claim(db, tid, "  "), lambda: board.add_claim(db, 9999, "x"),
                lambda: board.assign(db, other, "2611.99999", True),
                lambda: board.assign(db, 9999, "2611.00001", True)):  # fmt: skip
        with pytest.raises(ThreadError):
            bad()
    assert board.export(db, 9999) is None
    svc.delete(tid)  # claims go with the thread
    assert db.execute("SELECT COUNT(*) FROM board_claims").fetchone()[0] == 0


def test_many_key_clashes_stay_letters_and_unique() -> None:
    same = [meta(f"2611.{i:05d}", "Offline RL", ["Ada Lovelace"], year=2026) for i in range(30)]
    keys = list(bibtex.assign_keys(same).values())
    assert len(set(keys)) == 30 and all(re.fullmatch(r"[a-z0-9]+", k) for k in keys)
    assert keys[0] == "lovelace2026offline" and keys[27] == "lovelace2026offlineaa"


def test_board_export_keeps_the_keys_the_board_shows(db: sqlite3.Connection) -> None:
    for i in (1, 2):  # same author, year and first word: the second one gets a letter
        papers.upsert_paper(
            db, meta(f"2611.0000{i}", "Offline RL", ["Ada Lovelace"], year=2026), NOW
        )
    svc = ThreadService(db, lambda: NOW)
    tid = svc.create("T", [], ["2611.00001", "2611.00002", "2611.00003"])
    claim = board.add_claim(db, tid, "Only the second, plus one not looked up yet")
    board.assign(db, claim, "2611.00002", True)
    board.assign(db, claim, "2611.00003", True)
    shown = board.view(db, tid)["claims"][0]["papers"][0]["key"]
    markdown, bib = board.export(db, tid) or ("", "")
    assert shown == "lovelace2026offlinea" and check_bib(bib) == [shown]
    assert f"[@{shown}, arXiv:2611.00003]" in markdown


def test_compare_never_shifts_papers(db: sqlite3.Connection) -> None:
    ids = [add_story(db, i) for i in (1, 2)]
    for n, story in ((1, ids[0]), (2, ids[0]), (3, ids[1])):  # two papers in the first story
        papers.upsert_paper(
            db, meta(f"2611.0000{n}", f"Paper {n}", ["A B"], story_id=story, year=2026), NOW
        )
    r = reader()
    assert sorted(c["title"] for c in r.comparable_papers()) == ["Paper 1", "Paper 3"]
    got = r.compare_papers(ids)
    assert [p["title"] for p in got["papers"]] == ["Paper 1", "Paper 3"]
    missing = r.compare_papers([424242, *ids])
    assert missing["ok"] is False and "no longer available" in missing["error"]


def test_board_bridge_roundtrip(db: sqlite3.Connection) -> None:
    papers.upsert_paper(db, meta("2611.00001", "Offline RL", ["Ada L"], year=2026), NOW)
    r = reader()
    tid = r.create_thread("T", [], ["2611.00001"])["id"]
    claim = r.add_claim(tid, "A claim")["id"]
    assert r.assign_claim_paper(claim, "2611.00001", True)["ok"] is True
    assert r.assign_claim_paper(claim, "2611.00005", True)["ok"] is False
    assert r.board(tid)["claims"][0]["papers"][0]["arxiv_id"] == "2611.00001"
    out = r.export_board(tid)
    assert out["ok"] is True and Path(out["path"]).read_text(encoding="utf-8").startswith(
        "# Related work: T"
    )
    assert Path(out["bib_path"]).suffix == ".bib"
    assert r.delete_claim(claim)["ok"] is True and r.add_claim(tid, "")["ok"] is False
    assert r.export_board(999)["ok"] is False

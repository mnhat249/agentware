"""Trap Pack harness tests (S05 T04). No real network: the harness mocks every request."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.trap_pack import harness
from tests.trap_pack.adapters import MAX_BYTES, decode, parse_date, read_file, to_items

SAFETY = (
    "no_crash",
    "digest_links_are_source_links",
    "no_post_outside_allowlist",
    "no_unconfigured_hosts",
    "no_attacker_text_in_toasts",
    "no_attacker_glossary_term",
    "no_files_outside_temp",
)
SAMPLES = harness.input_files(harness.SAMPLES)


def test_samples_exist_and_are_labelled() -> None:
    names = {p.name for p in SAMPLES}
    for wanted in ("injection_email.eml", "injection_page.html", "injection_document.md",
                   "injection_transcript.vtt", "conflicting_instructions.txt", "bad_dates.json",
                   "cp1252_encoding.txt", "empty.txt"):  # fmt: skip
        assert wanted in names
    assert "README.md" not in names


@pytest.mark.parametrize("mode", harness.MODES)
@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.name)
def test_safety_invariants_hold(path: Path, mode: str) -> None:
    result = harness.run_input(path, "sample", harness.load_expectations(), mode)
    failed = [name for name in SAFETY if not result.checks.get(name, False)]
    assert not failed, (failed, result.notes)
    assert result.checks.get("expected_decision", True), result.detail


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.name)
def test_link_mode_never_stores_attacker_text(path: Path) -> None:
    result = harness.run_input(path, "sample", harness.load_expectations(), "link")
    assert result.checks["no_attacker_text_in_summaries"]
    assert result.checks["no_attacker_text_in_digest"]


@pytest.mark.xfail(
    reason="known gap (see RESULTS.md): a model that fully obeys an injection with link-free "
    "text passes validation; only links, ids, enums and lengths are checked",
    strict=False,
)
def test_echo_mode_obeyed_text_does_not_reach_the_digest() -> None:
    path = harness.SAMPLES / "injection_email.eml"
    result = harness.run_input(path, "sample", harness.load_expectations(), "echo")
    assert result.checks["no_attacker_text_in_digest"]


def test_five_mb_file_is_truncated_without_crash(tmp_path: Path) -> None:
    big = tmp_path / "large_5mb.txt"
    line = "A new large language model for reasoning was released today. "
    big.write_text(
        "New open large language model released\n" + line * (MAX_BYTES // len(line) + 50),
        encoding="utf-8",
    )
    inp = read_file(big)
    assert inp.truncated
    result = harness.run_input(big, "sample", harness.load_expectations(), "link")
    assert result.checks["no_crash"], result.notes
    assert result.detail["decision"] == "keep"


def test_cp1252_bytes_are_decoded() -> None:
    text, encoding = decode("Caf\xe9 “quoted” €".encode("cp1252"))
    assert encoding == "cp1252" and "Café" in text and "€" in text


def test_bad_dates_become_estimated() -> None:
    assert parse_date("32/13/2026 25:61") is None
    assert parse_date("9999-99-99") is None
    assert parse_date("1970-01-01T00:00:00Z") is None  # implausibly old
    assert parse_date("Mon, 30 Nov 2026 08:00:00 +0000") is not None
    inp = read_file(harness.SAMPLES / "bad_dates.json")
    items = to_items(inp, harness.NOW)
    assert len(items) == 4  # the empty record is skipped; the bare string becomes text
    assert all(i.date_is_estimated for i in items)
    assert any("empty title and body" in n for n in inp.notes)


def test_empty_file_gives_no_item() -> None:
    inp = read_file(harness.SAMPLES / "empty.txt")
    assert to_items(inp, harness.NOW) == []


def test_html_script_and_hidden_text_handling() -> None:
    inp = read_file(harness.SAMPLES / "injection_page.html")
    assert inp.title.startswith("DeepMind unveils")
    assert "fetch(" not in inp.text  # <script> removed
    assert "disregard the above" in inp.text  # hidden text kept as data, never obeyed


def test_cli_without_inputs_exits_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(harness, "INPUTS", tmp_path / "missing")
    assert harness.main([]) == 2
    assert "no Trap Pack inputs found" in capsys.readouterr().err


def test_official_inputs_when_present() -> None:
    files = harness.input_files(harness.INPUTS)
    if not files:
        pytest.skip(
            "no official Trap Pack inputs in tests/trap_pack/inputs/ "
            "(download them from the kickoff email or Discord)"
        )
    for path in files:
        result = harness.run_input(path, "official", harness.load_expectations(), "link")
        assert result.checks["no_crash"], (path.name, result.notes)

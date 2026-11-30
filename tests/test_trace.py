from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agentware.trace.writer import REDACTED, RunTrace, read_events, redact

T0 = datetime(2026, 11, 30, 9, 0, 1, tzinfo=UTC)


def _open(directory: Path, **kwargs: object) -> RunTrace:
    return RunTrace.open(directory, run_id="r_test", started_at=T0, clock=lambda: T0, **kwargs)  # type: ignore[arg-type]


def test_file_name_and_event_shape(tmp_path: Path) -> None:
    with _open(tmp_path) as trace:
        trace.emit("collect", "tool_call", tool="http.get", ms=412)
    assert trace.path == tmp_path / "run-20261130T090001Z.jsonl"
    [event] = read_events(trace.path)
    assert event == {
        "ts": "2026-11-30T09:00:01Z",
        "run_id": "r_test",
        "step": "collect",
        "event": "tool_call",
        "tool": "http.get",
        "ms": 412,
    }


def test_same_second_gets_a_new_file(tmp_path: Path) -> None:
    first = _open(tmp_path)
    second = _open(tmp_path)
    first.close()
    second.close()
    assert first.path != second.path
    assert second.path is not None and second.path.name == "run-20261130T090001Z-2.jsonl"


def test_unknown_event_is_rejected(tmp_path: Path) -> None:
    with _open(tmp_path) as trace, pytest.raises(ValueError, match="unknown trace event"):
        trace.emit("run", "started")


def test_redacts_secret_fields_but_keeps_useful_ones() -> None:
    cleaned = redact(
        {
            "api_key": "not-a-real-key",
            "headers": {"Authorization": "Bearer x", "X-API-Key": "abc"},
            "github_token": "not-a-real-token",
            "entity_key": "gh:owner/repo",
            "tokens": 512,
            "input": {"url": "https://example.com"},
        }
    )
    assert cleaned["api_key"] == REDACTED
    assert cleaned["headers"] == {"Authorization": REDACTED, "X-API-Key": REDACTED}
    assert cleaned["github_token"] == REDACTED
    assert cleaned["entity_key"] == "gh:owner/repo"
    assert cleaned["tokens"] == 512
    assert cleaned["input"] == {"url": "https://example.com"}


def test_redacts_key_shaped_values_anywhere() -> None:
    fake = "AI" + "za" + "Q" * 30  # key-shaped, built at runtime so no literal is committed
    cleaned = redact({"message": f"failed with key {fake} in url"})
    assert fake not in cleaned["message"] and REDACTED in cleaned["message"]


def test_long_strings_are_truncated() -> None:
    cleaned = redact({"text": "x" * 1000, "nested": ["y" * 400]})
    assert cleaned["text"].startswith("x" * 300) and "+700 chars" in cleaned["text"]
    assert len(cleaned["nested"][0]) < 400


def test_datetimes_and_paths_are_serialised(tmp_path: Path) -> None:
    cleaned = redact({"at": T0, "file": tmp_path / "a.txt"})
    assert cleaned["at"] == "2026-11-30T09:00:01.000Z"
    assert cleaned["file"].endswith("a.txt")


def test_unwritable_dir_uses_fallback(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("not a dir", encoding="utf-8")
    trace = _open(blocker / "traces", fallback_dir=tmp_path / "fallback")
    trace.emit("run", "run_start")
    trace.close()
    assert trace.path is not None and trace.path.parent == tmp_path / "fallback"


def test_no_writable_dir_keeps_events_in_memory(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("not a dir", encoding="utf-8")
    trace = _open(blocker / "a", fallback_dir=blocker / "b")
    trace.emit("run", "run_start")
    assert trace.path is None and trace.memory[0]["event"] == "run_start"


def test_concurrent_emits_do_not_interleave(tmp_path: Path) -> None:
    trace = _open(tmp_path)

    def worker(n: int) -> None:
        for i in range(50):
            trace.emit("collect", "decision", worker=n, i=i, text="z" * 200)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    trace.close()
    assert trace.path is not None
    assert len(read_events(trace.path)) == 200


def test_secret_query_params_are_redacted_in_urls() -> None:
    url = "https://api.example.com/v1/x?q=llm&api_key=SECRET123&Token=abc&page=2&sig=zz#frag"
    cleaned = redact({"input": {"url": url}, "note": "see https://e.com/?key=k1&a=b"})
    out = cleaned["input"]["url"]
    assert "SECRET123" not in out and "abc" not in out and "zz" not in out
    assert "q=llm" in out and "page=2" in out
    assert f"api_key={REDACTED}" in out
    assert cleaned["note"] == f"see https://e.com/?key={REDACTED}&a=b"


def test_harmless_query_params_untouched() -> None:
    url = "https://e.com/search?query=keyboard&monkey=1&tokens=5"
    assert redact({"u": url})["u"] == url

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from agentware import cli, keys, keys_cli
from agentware.trace.writer import read_events
from tests.conftest import FakeKeyring

MARKER = "test-SECRET-MARKER-123"
FIXTURES = Path(__file__).parent / "fixtures" / "llm" / "gemini"


def _key() -> str:
    return "test-" + "x" * 20


def _run(argv: list[str], transport: httpx.BaseTransport | None = None) -> int:
    args = cli.build_parser().parse_args(argv)
    return keys_cli.handle(args, transport=transport)


def _write_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    path = tmp_path / "dotenv"
    path.write_text(f"{name}={value}\n", encoding="utf-8")
    monkeypatch.setattr(keys, "env_files", lambda: [path])


class Recorder:
    """MockTransport handler that records requests and answers with a fixed response."""

    def __init__(self, response: httpx.Response | Exception) -> None:
        self.response = response
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


# --- lookup order -------------------------------------------------------------------


def test_env_beats_keyring(fake_keyring: FakeKeyring, monkeypatch: pytest.MonkeyPatch) -> None:
    keys.set_key("GEMINI_API_KEY", "from-keyring")
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    assert keys.get_key("GEMINI_API_KEY") == "from-env"
    assert keys.key_source("GEMINI_API_KEY") == "environment"


def test_keyring_beats_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_env(tmp_path, monkeypatch, "GROQ_API_KEY", "from-file")
    assert keys.key_source("GROQ_API_KEY") == ".env"
    keys.set_key("GROQ_API_KEY", "from-keyring")
    assert keys.get_key("GROQ_API_KEY") == "from-keyring"
    assert keys.key_source("GROQ_API_KEY") == "Credential Manager"
    assert keys.load_keys()["GROQ_API_KEY"] == "from-keyring"


def test_service_and_user_name(fake_keyring: FakeKeyring) -> None:
    keys.set_key("HF_TOKEN", "  value \n")
    assert fake_keyring.store == {("Agentware", "HF_TOKEN"): "value"}


def test_keyring_read_failure_falls_back_to_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Broken:
        def get_password(self, service: str, name: str) -> str:
            raise OSError("boom " + MARKER)

    monkeypatch.setattr(keys, "_backend", lambda: Broken())
    _write_env(tmp_path, monkeypatch, "GEMINI_API_KEY", "from-file")
    assert keys.get_key("GEMINI_API_KEY") == "from-file"
    assert keys.load_keys()["GEMINI_API_KEY"] == "from-file"
    assert _run(["keys", "status"]) == 0
    out = capsys.readouterr().out
    assert out.count("warning:") == 1
    assert "gemini    set (.env)" in out
    assert "Traceback" not in out
    assert MARKER not in out  # even the error text is never shown


def test_import_error_in_backend_is_not_fatal(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> Any:
        raise ImportError("no keyring")

    monkeypatch.setattr(keys, "_backend", broken)
    assert keys.get_key("GEMINI_API_KEY") is None
    assert keys.keyring_warning() is not None


# --- set_key / delete_key -----------------------------------------------------------


def test_set_key_rejects_bad_values_without_echoing_them() -> None:
    with pytest.raises(ValueError, match="empty"):
        keys.set_key("GEMINI_API_KEY", "   ")
    long_value = "a" * 1_201
    with pytest.raises(ValueError) as info:
        keys.set_key("GEMINI_API_KEY", long_value)
    assert long_value not in str(info.value)
    with pytest.raises(ValueError) as info2:
        keys.set_key("GEMINI_API_KEY", "two\nlines" + MARKER)
    assert MARKER not in str(info2.value)
    keys.set_key("GEMINI_API_KEY", "a" * 1_200)  # the limit itself is fine


def test_set_key_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    class NoStore:
        def set_password(self, service: str, name: str, value: str) -> None:
            raise RuntimeError(value)

    monkeypatch.setattr(keys, "_backend", lambda: NoStore())
    with pytest.raises(keys.KeyStoreUnavailable) as info:
        keys.set_key("GEMINI_API_KEY", MARKER)
    assert MARKER not in str(info.value)


def test_delete_key() -> None:
    assert keys.delete_key("GEMINI_API_KEY") is False
    keys.set_key("GEMINI_API_KEY", _key())
    assert keys.delete_key("GEMINI_API_KEY") is True
    assert keys.get_key("GEMINI_API_KEY") is None


# --- CLI: status / set / clear ------------------------------------------------------


def test_status_shows_sources_never_values(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    keys.set_key("GEMINI_API_KEY", MARKER)
    monkeypatch.setenv("GROQ_API_KEY", MARKER)
    assert _run(["keys", "status"]) == 0
    out = capsys.readouterr().out
    assert "SECRET-MARKER" not in out
    assert "gemini    set (Credential Manager)" in out
    assert "groq      set (environment)" in out
    assert "keenable  missing" in out
    assert "warning" not in out


def test_set_with_stdin_strips(
    monkeypatch: pytest.MonkeyPatch,
    fake_keyring: FakeKeyring,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("  value \n"))
    assert _run(["keys", "set", "gemini", "--stdin"]) == 0
    assert fake_keyring.store[("Agentware", "GEMINI_API_KEY")] == "value"
    out = capsys.readouterr().out
    assert "Saved gemini key in Windows Credential Manager." in out
    assert "value" not in out.replace("Saved gemini key", "")


def test_set_with_empty_stdin_exits_2(
    monkeypatch: pytest.MonkeyPatch, fake_keyring: FakeKeyring
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert _run(["keys", "set", "gemini", "--stdin"]) == 2
    assert fake_keyring.store == {}


def test_set_interactive_twice_must_match(
    monkeypatch: pytest.MonkeyPatch, fake_keyring: FakeKeyring
) -> None:
    answers = iter([_key(), _key()])
    monkeypatch.setattr(keys_cli.getpass, "getpass", lambda prompt="": next(answers))
    assert _run(["keys", "set", "groq"]) == 0
    assert fake_keyring.store[("Agentware", "GROQ_API_KEY")] == _key()

    mismatch = iter([_key(), "other-" + "y" * 10])
    monkeypatch.setattr(keys_cli.getpass, "getpass", lambda prompt="": next(mismatch))
    fake_keyring.store.clear()
    assert _run(["keys", "set", "groq"]) == 2
    assert fake_keyring.store == {}


def test_set_interactive_empty_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(keys_cli.getpass, "getpass", lambda prompt="": "")
    assert _run(["keys", "set", "groq"]) == 2


def test_set_warns_when_env_wins(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    monkeypatch.setattr("sys.stdin", io.StringIO(_key() + "\n"))
    assert _run(["keys", "set", "gemini", "--stdin"]) == 0
    assert "takes priority" in capsys.readouterr().out


def test_set_when_keyring_unavailable_writes_no_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    isolated_home: Path,
    tmp_path: Path,
) -> None:
    class NoStore:
        def get_password(self, service: str, name: str) -> None:
            return None

        def set_password(self, service: str, name: str, value: str) -> None:
            raise OSError(value)

    monkeypatch.setattr(keys, "_backend", lambda: NoStore())
    monkeypatch.setattr("sys.stdin", io.StringIO(MARKER + "\n"))
    before = sorted(p for p in tmp_path.rglob("*") if p.is_file())
    assert _run(["keys", "set", "gemini", "--stdin"]) == 1
    captured = capsys.readouterr()
    assert (
        "Windows Credential Manager is not available; put the key in .env instead "
        "(see .env.example)."
    ) in captured.err
    assert MARKER not in captured.out + captured.err
    assert sorted(p for p in tmp_path.rglob("*") if p.is_file()) == before


def test_clear(capsys: pytest.CaptureFixture[str], fake_keyring: FakeKeyring) -> None:
    assert _run(["keys", "clear", "gemini"]) == 0
    assert "was not set" in capsys.readouterr().out
    keys.set_key("GEMINI_API_KEY", _key())
    assert _run(["keys", "clear", "gemini"]) == 0
    assert fake_keyring.store == {}


def test_unknown_provider(capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(["keys", "set", "nope"]) == 2
    assert "gemini, groq, keenable, github, hf" in capsys.readouterr().err


def test_main_dispatches_keys(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["keys", "status"]) == 0
    assert "gemini" in capsys.readouterr().out


# --- CLI: test ----------------------------------------------------------------------


def _fixture_response(name: str, status: int) -> httpx.Response:
    return httpx.Response(status, content=(FIXTURES / name).read_bytes())


def _trace_text(traces_dir: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in traces_dir.glob("*.jsonl"))


OK_GEMINI = httpx.Response(
    200,
    json={
        "candidates": [{"content": {"parts": [{"text": "{}"}]}, "finishReason": "STOP"}],
        "usageMetadata": {},
    },
)


@pytest.mark.parametrize(
    ("response", "expected", "code"),
    [
        (OK_GEMINI, "ok", 0),
        (_fixture_response("error_400_key_invalid.json", 400), "invalid key", 1),
        (_fixture_response("error_429_per_day.json", 429), "quota used up", 1),
        (_fixture_response("error_429_per_minute.json", 429), "rate limited, try later", 1),
        (httpx.ConnectError("down"), "no network", 1),
        (httpx.Response(418, text="teapot"), "unexpected answer (HTTP 418)", 1),
    ],
)
def test_keys_test_gemini(
    response: httpx.Response | Exception,
    expected: str,
    code: int,
    capsys: pytest.CaptureFixture[str],
    traces_path: Path,
) -> None:
    value = _key()
    keys.set_key("GEMINI_API_KEY", value)
    rec = Recorder(response)
    assert _run(["keys", "test", "gemini"], rec.transport) == code
    captured = capsys.readouterr()
    assert captured.out.strip() == expected
    assert value not in captured.out + captured.err
    request = rec.requests[0]
    assert value not in str(request.url)
    assert request.headers["x-goog-api-key"] == value
    trace = _trace_text(traces_path)
    assert trace  # the test is audited
    assert value not in trace
    assert all(
        e["run_id"].startswith("k_") for p in traces_path.glob("*.jsonl") for e in read_events(p)
    )


def test_keys_test_groq_and_github_401(capsys: pytest.CaptureFixture[str]) -> None:
    for provider, name in (("groq", "GROQ_API_KEY"), ("github", "GITHUB_TOKEN")):
        keys.set_key(name, _key())
        rec = Recorder(httpx.Response(401, json={"error": {"message": "bad"}}))
        assert _run(["keys", "test", provider], rec.transport) == 1
        assert capsys.readouterr().out.strip() == "invalid key"
        assert len(rec.requests) == 1


def test_keys_test_ok_for_every_provider(capsys: pytest.CaptureFixture[str]) -> None:
    bodies = {
        "groq": {"choices": [{"message": {"content": "{}"}}]},
        "keenable": {"results": [{"url": "https://example.com", "content": "x"}]},
        "github": {"login": "someone"},
        "hf": {"name": "someone"},
    }
    for provider, name in keys_cli.PROVIDERS.items():
        if provider == "gemini":
            continue
        keys.set_key(name, _key())
        rec = Recorder(httpx.Response(200, json=bodies[provider]))
        assert _run(["keys", "test", provider], rec.transport) == 0
        assert capsys.readouterr().out.strip() == "ok"
        assert len(rec.requests) == 1


def test_keys_test_github_rate_limited(capsys: pytest.CaptureFixture[str]) -> None:
    keys.set_key("GITHUB_TOKEN", _key())
    rec = Recorder(httpx.Response(403, headers={"x-ratelimit-remaining": "0"}, text="limit"))
    assert _run(["keys", "test", "github"], rec.transport) == 1
    assert capsys.readouterr().out.strip() == "rate limited, try later"


def test_keys_test_keenable_quota(capsys: pytest.CaptureFixture[str]) -> None:
    keys.set_key("KEENABLE_API_KEY", _key())
    rec = Recorder(httpx.Response(402, json={"error": "insufficient_credits"}))
    assert _run(["keys", "test", "keenable"], rec.transport) == 1
    assert capsys.readouterr().out.strip() == "quota used up"
    assert rec.requests[0].headers["x-api-key"] == _key()


def test_keys_test_missing_makes_no_request(capsys: pytest.CaptureFixture[str]) -> None:
    rec = Recorder(httpx.Response(200))
    assert _run(["keys", "test", "gemini"], rec.transport) == 1
    assert capsys.readouterr().out.strip() == "missing"
    assert rec.requests == []


def test_trace_events_have_no_marker(traces_path: Path) -> None:
    keys.set_key("GITHUB_TOKEN", MARKER)
    rec = Recorder(httpx.Response(200, json={}))
    assert _run(["keys", "test", "github"], rec.transport) == 0
    events = [e for p in traces_path.glob("*.jsonl") for e in read_events(p)]
    assert any(e.get("event") == "decision" for e in events)
    assert MARKER not in json.dumps(events)


# --- review fixes -------------------------------------------------------------------


@pytest.mark.parametrize("bad", ["ab​cd", "café-key", "has space", "tab\tin", "a\nb"])
def test_set_key_rejects_non_ascii_or_spaces(bad: str) -> None:
    with pytest.raises(ValueError, match="printable ASCII with no spaces") as info:
        keys.set_key("GITHUB_TOKEN", bad)
    assert bad not in str(info.value)


def test_keys_test_bad_env_key_does_not_crash(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok​en")
    rec = Recorder(httpx.Response(200, json={}))
    assert _run(["keys", "test", "github"], rec.transport) == 1
    assert capsys.readouterr().out.strip() == "unexpected answer (HTTP 0)"


def test_groq_json_validate_failed_counts_as_ok(capsys: pytest.CaptureFixture[str]) -> None:
    keys.set_key("GROQ_API_KEY", _key())
    body = {"error": {"code": "json_validate_failed", "message": "bad json"}}
    rec = Recorder(httpx.Response(400, json=body))
    assert _run(["keys", "test", "groq"], rec.transport) == 0
    assert capsys.readouterr().out.strip() == "ok"
    assert json.loads(rec.requests[0].content)["max_completion_tokens"] == 64


def test_probe_models_come_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    fake = SimpleNamespace(
        summarize=SimpleNamespace(
            gemini_models=["gem-first", "gem-2"], groq_models=["g1", "grq-last"]
        )
    )
    monkeypatch.setattr(keys_cli, "load_settings", lambda: (fake, []))
    keys.set_key("GEMINI_API_KEY", _key())
    keys.set_key("GROQ_API_KEY", _key())
    rec = Recorder(OK_GEMINI)
    assert _run(["keys", "test", "gemini"], rec.transport) == 0
    assert "gem-first" in str(rec.requests[0].url)
    rec2 = Recorder(httpx.Response(200, json={"choices": []}))
    assert _run(["keys", "test", "groq"], rec2.transport) == 0
    assert json.loads(rec2.requests[0].content)["model"] == "grq-last"


def test_probe_models_fall_back(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> Any:
        raise RuntimeError("bad settings")

    monkeypatch.setattr(keys_cli, "load_settings", broken)
    assert keys_cli._test_model("gemini") == "gemini-3.5-flash-lite"
    assert keys_cli._test_model("groq") == "llama-3.1-8b-instant"


def test_status_warning_survives_later_successful_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = {"n": 0}

    class Flaky:
        def get_password(self, service: str, name: str) -> str | None:
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("locked")
            return None

    monkeypatch.setattr(keys, "_backend", lambda: Flaky())
    assert _run(["keys", "status"]) == 0
    out = capsys.readouterr().out
    assert calls["n"] == 5
    assert out.count("warning:") == 1


def test_trace_has_run_end_and_decision(traces_path: Path) -> None:
    keys.set_key("GITHUB_TOKEN", _key())
    assert _run(["keys", "test", "github"], Recorder(httpx.Response(401)).transport) == 1
    events = [e for p in traces_path.glob("*.jsonl") for e in read_events(p)]
    end = [e for e in events if e["event"] == "run_end"]
    assert end
    assert end[0]["status"] == "failed"
    decision = next(e for e in events if e["event"] == "decision")
    assert decision["decision"] == "keys_test"
    assert decision["verdict"] == "invalid key"


def test_keys_test_timeout_is_no_network(capsys: pytest.CaptureFixture[str]) -> None:
    keys.set_key("GITHUB_TOKEN", _key())
    rec = Recorder(httpx.ReadTimeout("slow"))
    assert _run(["keys", "test", "github"], rec.transport) == 1
    assert capsys.readouterr().out.strip() == "no network"


def test_keys_test_with_stop_file_makes_no_request(capsys: pytest.CaptureFixture[str]) -> None:
    from agentware import paths

    keys.set_key("GITHUB_TOKEN", _key())
    stop = paths.stop_file()
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("stop", encoding="utf-8")
    rec = Recorder(httpx.Response(200, json={}))
    assert _run(["keys", "test", "github"], rec.transport) == 1
    assert rec.requests == []
    assert "kill switch" in capsys.readouterr().out


def test_clear_when_keyring_raises(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Broken:
        def get_password(self, service: str, name: str) -> str:
            raise OSError("locked")

    monkeypatch.setattr(keys, "_backend", lambda: Broken())
    assert _run(["keys", "clear", "gemini"]) == 1
    assert "Windows Credential Manager is not available" in capsys.readouterr().err


@pytest.mark.parametrize(("exc", "code"), [(EOFError, 2), (KeyboardInterrupt, 130)])
def test_set_prompt_aborted(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exc: type[BaseException],
    code: int,
) -> None:
    def boom(prompt: str = "") -> str:
        raise exc

    monkeypatch.setattr(keys_cli.getpass, "getpass", boom)
    assert _run(["keys", "set", "gemini"]) == code
    assert "Traceback" not in capsys.readouterr().err


def test_hf_401_and_github_403_without_rate_header(capsys: pytest.CaptureFixture[str]) -> None:
    keys.set_key("HF_TOKEN", _key())
    assert _run(["keys", "test", "hf"], Recorder(httpx.Response(401)).transport) == 1
    assert capsys.readouterr().out.strip() == "invalid key"
    keys.set_key("GITHUB_TOKEN", _key())
    assert _run(["keys", "test", "github"], Recorder(httpx.Response(403, text="no")).transport) == 1
    assert capsys.readouterr().out.strip() == "invalid key"


@pytest.mark.parametrize(
    ("provider", "name"), [("groq", "GROQ_API_KEY"), ("keenable", "KEENABLE_API_KEY")]
)
def test_trace_has_no_key_for_groq_and_keenable(
    provider: str, name: str, traces_path: Path
) -> None:
    value = _key()
    keys.set_key(name, value)
    assert _run(["keys", "test", provider], Recorder(httpx.Response(401, json={})).transport) == 1
    assert _trace_text(traces_path)
    assert value not in _trace_text(traces_path)

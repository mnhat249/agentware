from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from agentware import paths
from agentware.safety import killswitch as ks_module
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered


@pytest.fixture
def ks(tmp_path: Path) -> KillSwitch:
    return KillSwitch(tmp_path / "STOP")


def test_stop_creates_file_and_check_raises(ks: KillSwitch) -> None:
    assert not ks.is_stopped()
    ks.check()
    ks.stop("testing")
    assert ks.stop_file.exists() and "testing" in ks.stop_file.read_text(encoding="utf-8")
    assert ks.is_stopped()
    with pytest.raises(KillSwitchTriggered, match="stopped by kill switch"):
        ks.check()


def test_resume_clears(ks: KillSwitch) -> None:
    ks.stop()
    assert ks.resume() is True
    assert not ks.is_stopped() and not ks.stop_file.exists()
    assert ks.resume() is False  # already clear


def test_file_from_another_process_is_seen(ks: KillSwitch) -> None:
    other = KillSwitch(ks.stop_file)
    other.stop()
    assert ks.is_stopped()


def test_callbacks_run_once(ks: KillSwitch) -> None:
    calls: list[str] = []
    ks.on_stop(lambda: calls.append("a"))
    ks.on_stop(lambda: (_ for _ in ()).throw(RuntimeError("bad callback")))
    ks.on_stop(lambda: calls.append("c"))
    ks.stop()
    with pytest.raises(KillSwitchTriggered):
        ks.check()
    assert calls == ["a", "c"]


def test_sleep_wakes_up_when_stopped(ks: KillSwitch) -> None:
    timer = threading.Timer(0.1, ks.stop)
    timer.start()
    started = time.monotonic()
    with pytest.raises(KillSwitchTriggered):
        ks.sleep(5, slice_s=0.05)
    assert time.monotonic() - started < 2
    timer.join()


def test_sleep_returns_normally(ks: KillSwitch) -> None:
    ks.sleep(0.05, slice_s=0.01)


def test_watcher_sees_external_stop_file(ks: KillSwitch) -> None:
    fired = threading.Event()
    ks.on_stop(fired.set)
    ks.start_watcher(poll_s=0.02)
    try:
        ks.stop_file.write_text("stop", encoding="utf-8")  # e.g. `agentware stop`
        assert fired.wait(2)
    finally:
        ks.stop_watcher()


def test_module_functions_use_data_dir() -> None:
    ks_module.stop("cli")
    assert paths.stop_file().exists() and ks_module.is_stopped()
    with pytest.raises(KillSwitchTriggered):
        ks_module.check()
    assert ks_module.resume() is True
    assert not ks_module.is_stopped()

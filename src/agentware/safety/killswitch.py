"""Kill switch: a STOP flag file plus an in-process event.

``agentware stop`` creates ``<data dir>/STOP``; every tool call runs :meth:`KillSwitch.check`
first and raises :class:`KillSwitchTriggered`. Callbacks registered with
:meth:`KillSwitch.on_stop` (e.g. closing the shared HTTP client, which cancels in-flight
requests) run when the switch trips in this process or when the watcher sees the file.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Callable
from pathlib import Path

from agentware import paths
from agentware.timeutil import to_iso, utcnow


class KillSwitchTriggered(RuntimeError):
    """Raised inside a tool call once the kill switch is active."""


class KillSwitch:
    def __init__(self, stop_file: Path | None = None) -> None:
        self._stop_file = stop_file if stop_file is not None else paths.stop_file()
        self._event = threading.Event()
        self._callbacks: list[Callable[[], None]] = []
        self._lock = threading.Lock()
        self._fired = False
        self._watcher: threading.Thread | None = None
        self._watcher_done = threading.Event()

    @property
    def stop_file(self) -> Path:
        return self._stop_file

    def is_stopped(self) -> bool:
        return self._event.is_set() or self._stop_file.exists()

    def check(self) -> None:
        if self.is_stopped():
            self._fire_callbacks()
            # No path in the message: it ends up in traces, which must hold nothing personal.
            raise KillSwitchTriggered("stopped by kill switch (STOP flag is set)")

    def stop(self, reason: str = "") -> None:
        """Trip the switch: write the STOP file, set the event, run callbacks."""
        self._stop_file.parent.mkdir(parents=True, exist_ok=True)
        note = f"stopped at {to_iso(utcnow())}"
        if reason:
            note += f": {reason}"
        self._stop_file.write_text(note + "\n", encoding="utf-8")
        self._event.set()
        self._fire_callbacks()

    def resume(self) -> bool:
        """Clear the switch. Returns True when a STOP file was removed."""
        self._event.clear()
        with self._lock:
            self._fired = False
        try:
            self._stop_file.unlink()
        except FileNotFoundError:
            return False
        return True

    def on_stop(self, callback: Callable[[], None]) -> None:
        with self._lock:
            self._callbacks.append(callback)

    def remove_on_stop(self, callback: Callable[[], None]) -> None:
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

    def sleep(self, seconds: float, *, slice_s: float = 0.25) -> None:
        """Sleep, but wake up and raise as soon as the switch trips."""
        deadline = time.monotonic() + max(0.0, seconds)
        while True:
            self.check()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            if self._event.wait(min(slice_s, remaining)):
                self.check()

    def start_watcher(self, *, poll_s: float = 0.5) -> None:
        """Watch for a STOP file created by another process (e.g. ``agentware stop``)."""
        if self._watcher is not None and self._watcher.is_alive():
            return
        self._watcher_done.clear()

        def _watch() -> None:
            while not self._watcher_done.wait(poll_s):
                if self._stop_file.exists():
                    self._event.set()
                    self._fire_callbacks()
                    return

        self._watcher = threading.Thread(target=_watch, name="killswitch-watcher", daemon=True)
        self._watcher.start()

    def stop_watcher(self) -> None:
        self._watcher_done.set()
        if self._watcher is not None:
            self._watcher.join(timeout=2)
            self._watcher = None

    def _fire_callbacks(self) -> None:
        with self._lock:
            if self._fired:
                return
            self._fired = True
            callbacks = list(self._callbacks)
        for callback in callbacks:
            # A failing callback must not block the others.
            with contextlib.suppress(Exception):
                callback()


# File-based conveniences for the CLI; they hold no state between calls.


def is_stopped() -> bool:
    return KillSwitch().is_stopped()


def check() -> None:
    KillSwitch().check()


def stop(reason: str = "") -> None:
    KillSwitch().stop(reason)


def resume() -> bool:
    return KillSwitch().resume()

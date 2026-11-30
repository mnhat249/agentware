"""Toast senders. ``windows_toasts`` is imported lazily; without it we only log to the trace."""

from __future__ import annotations

import importlib
from typing import Any

from agentware.models import TraceEventType
from agentware.trace.writer import TraceSink

APP_NAME = "Agentware"


class LogToastSender:
    """Fallback: the toast text goes to the trace only. Never raises."""

    def __init__(self, trace: TraceSink | None = None) -> None:
        self._trace = trace

    def send(self, title: str, body: str) -> None:
        if self._trace is None:
            return
        try:
            self._trace.emit(
                "notify",
                TraceEventType.NOTIFY,
                kind="toast_logged",
                title=title,
                body=body,
            )
        except Exception:  # a log-only sender must never break a run
            return


class WindowsToastSender:
    """Shows a real Windows toast through ``windows_toasts`` (imported on construction)."""

    def __init__(self) -> None:
        self._module: Any = importlib.import_module("windows_toasts")
        self._toaster: Any = None

    def send(self, title: str, body: str) -> None:
        module = self._module
        if self._toaster is None:
            self._toaster = module.WindowsToaster(APP_NAME)
        toast = module.Toast()
        toast.text_fields = [title, body]
        self._toaster.show_toast(toast)


def make_sender(trace: TraceSink | None = None) -> LogToastSender | WindowsToastSender:
    """A Windows toast sender when the library imports, otherwise the log-only sender."""
    try:
        return WindowsToastSender()
    except Exception:  # missing lib, wrong OS, broken install: all mean log-only
        return LogToastSender(trace)

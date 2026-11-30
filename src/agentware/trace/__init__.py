"""Run traces (the audit trail). Write events only through ``RunTrace.emit``."""

from agentware.trace.writer import RunTrace, TraceSink, read_events, redact

__all__ = ["RunTrace", "TraceSink", "read_events", "redact"]

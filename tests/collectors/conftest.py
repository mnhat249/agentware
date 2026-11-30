"""Helpers for collector tests: recorded fixtures served through httpx.MockTransport."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from agentware.collectors.base import CollectContext, SourceConfig
from agentware.safety.killswitch import KillSwitch
from agentware.tools.http import HttpGateway
from tests.conftest import FakeTrace

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
# The fixtures were recorded on 2026-11-30 around 03:45 UTC.
NOW = datetime(2026, 11, 30, 4, 0, tzinfo=UTC)
DEFAULTS: dict[str, Any] = {"max_age_days": 7, "stale_after_days": 30}

Handler = Callable[[httpx.Request], httpx.Response]


def fixture_bytes(rel: str) -> bytes:
    return (FIXTURES / rel).read_bytes()


def fixture_json(rel: str) -> Any:
    return json.loads((FIXTURES / rel).read_text(encoding="utf-8"))


def config(kind: str, sid: str | None = None, **options: Any) -> SourceConfig:
    return SourceConfig(
        id=sid or kind, kind=kind, name=sid or kind, options={**DEFAULTS, **options}
    )


def json_response(data: Any, status: int = 200, **headers: str) -> httpx.Response:
    return httpx.Response(status, json=data, headers=headers)


@dataclass
class Harness:
    tmp_path: Path
    trace: FakeTrace = field(default_factory=FakeTrace)
    requests: list[httpx.Request] = field(default_factory=list)

    def ctx(
        self,
        handler: Handler,
        cfg: SourceConfig,
        *,
        now: datetime = NOW,
        secrets: dict[str, str] | None = None,
    ) -> CollectContext:
        def recording(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return handler(request)

        gateway = HttpGateway(
            killswitch=KillSwitch(self.tmp_path / "STOP"),
            trace=self.trace,
            transport=httpx.MockTransport(recording),
            retries=0,
            sleep=lambda _s: None,
        )
        return CollectContext(
            http=gateway, trace=self.trace, config=cfg, now=now, secrets=secrets or {}
        )

    def skips(self, reason: str | None = None) -> list[dict[str, Any]]:
        return [
            e
            for e in self.trace.events
            if e.get("decision") == "skip" and (reason is None or e.get("reason") == reason)
        ]


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    return Harness(tmp_path)

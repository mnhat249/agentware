"""Collectors: one module per source family; the registry runs them."""

from agentware.collectors.base import CollectContext, Collector, CollectorError, SourceConfig
from agentware.collectors.registry import (
    CollectResult,
    Registry,
    SourceRun,
    default_collectors,
    load_sources,
)

__all__ = [
    "CollectContext",
    "CollectResult",
    "Collector",
    "CollectorError",
    "Registry",
    "SourceConfig",
    "SourceRun",
    "default_collectors",
    "load_sources",
]

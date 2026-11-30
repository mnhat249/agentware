"""Pipeline: canonicalize → tombstones → junk/gates → dedupe → fields → rank (S03)."""

from agentware.pipeline.run import MaintenanceResult, PipelineResult, maintenance, process

__all__ = ["MaintenanceResult", "PipelineResult", "maintenance", "process"]

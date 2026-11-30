"""User settings with defaults.

Overrides live in ``<data dir>/settings.toml``. A missing file means defaults; an unreadable
or invalid file also means defaults, plus a warning the caller writes to the run trace.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

import tomli_w
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agentware import paths

_HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class _Section(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)


class HttpSettings(_Section):
    timeout_s: float = Field(default=20.0, gt=0, le=120)
    retries: int = Field(default=3, ge=0, le=10)
    backoff_base_s: float = Field(default=1.0, ge=0, le=30)
    max_retry_after_s: float = Field(default=30.0, ge=0, le=3600)
    max_body_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    # Off by default: loopback / private / link-local targets are refused (SSRF guard).
    allow_private_hosts: bool = False


class NotifySettings(_Section):
    max_per_hour: int = Field(default=3, ge=0, le=60)
    max_per_day: int = Field(default=15, ge=0, le=500)
    min_sources: int = Field(default=3, ge=1, le=20)
    quiet_hours_start: str = Field(default="23:00", pattern=_HHMM)
    quiet_hours_end: str = Field(default="07:00", pattern=_HHMM)


class RankSettings(_Section):
    hot_top_fraction: float = Field(default=0.05, gt=0, lt=1)
    notable_top_fraction: float = Field(default=0.20, gt=0, lt=1)
    source_boost: float = Field(default=0.25, ge=0)
    hot_weight: float = Field(default=0.7, ge=0, le=1)
    importance_weight: float = Field(default=0.3, ge=0, le=1)
    age_offset_hours: float = Field(default=2.0, gt=0)
    decay_exponent: float = Field(default=1.5, ge=0)
    # "hot" for sources with no metric (lab blogs, releases, custom feeds), on the 0..1 scale.
    no_metric_hot: float = Field(default=0.5, ge=0, le=1)
    default_importance: int = Field(default=3, ge=1, le=5)


class EnrichSettings(_Section):
    max_urls_per_run: int = Field(default=40, ge=0, le=500)
    monthly_cap: int = Field(default=90_000, ge=0, le=100_000)
    max_chars: int = Field(default=4_000, ge=200, le=20_000)


class SummarizeSettings(_Section):
    batch_size: int = Field(default=10, ge=1, le=20)
    batch_size_with_text: int = Field(default=5, ge=1, le=20)
    max_stories_per_run: int = Field(default=40, ge=0, le=500)
    # Of those, how many are kept for arXiv papers (they rank below fresh news).
    arxiv_reserved: int = Field(default=20, ge=0, le=500)
    pace_s: float = Field(default=4.5, ge=0, le=60)  # between requests (~13 per minute)
    gemini_daily_cap: int = Field(default=450, ge=0)  # requests per model per Pacific day
    groq_daily_cap: int = Field(default=900, ge=0)
    timeout_s: float = Field(default=90.0, gt=0, le=300)
    gemini_models: list[str] = Field(
        default_factory=lambda: ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    )
    groq_models: list[str] = Field(
        default_factory=lambda: ["openai/gpt-oss-20b", "llama-3.1-8b-instant"]
    )


class GlossarySettings(_Section):
    max_new_terms_per_run: int = Field(default=10, ge=0, le=100)


class DigestSettings(_Section):
    top_n: int = Field(default=20, ge=1, le=100)
    group_by_field: bool = False
    # Size of the separate "New arXiv papers" section (0 turns it off).
    arxiv_papers: int = Field(default=15, ge=0, le=100)


class Settings(_Section):
    interval_min: int = Field(default=60, ge=5, le=1440)
    retention_days: int = Field(default=30, ge=1, le=3650)
    backup_keep: int = Field(default=6, ge=1, le=100)
    http: HttpSettings = Field(default_factory=HttpSettings)
    notify: NotifySettings = Field(default_factory=NotifySettings)
    rank: RankSettings = Field(default_factory=RankSettings)
    enrich: EnrichSettings = Field(default_factory=EnrichSettings)
    summarize: SummarizeSettings = Field(default_factory=SummarizeSettings)
    glossary: GlossarySettings = Field(default_factory=GlossarySettings)
    digest: DigestSettings = Field(default_factory=DigestSettings)


def load_settings(path: Path | None = None) -> tuple[Settings, list[str]]:
    """Return the settings and a list of human-readable warnings (empty when all is well)."""
    target = path or paths.settings_file()
    if not target.exists():
        return Settings(), []
    try:
        # utf-8-sig: Notepad and PowerShell 5 save UTF-8 with a BOM.
        data = tomllib.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        # OSError text embeds the absolute path (and the OS user name): keep the type only.
        detail = type(exc).__name__ if isinstance(exc, OSError) else f"{type(exc).__name__}: {exc}"
        return Settings(), [f"settings.toml is unreadable ({detail}); using defaults"]
    try:
        return Settings.model_validate(data), []
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
        )
        return Settings(), [f"settings.toml has invalid values ({problems}); using defaults"]


def save_settings(settings: Settings, path: Path | None = None) -> Path:
    """Write settings atomically (temp file, then replace)."""
    target = path or paths.settings_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(tomli_w.dumps(settings.model_dump(mode="json")), encoding="utf-8")
    os.replace(tmp, target)
    return target

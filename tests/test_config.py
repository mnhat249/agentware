from __future__ import annotations

from pathlib import Path

import pytest

from agentware import paths
from agentware.config import Settings, load_settings, save_settings


def test_defaults_when_no_file() -> None:
    settings, warnings = load_settings()
    assert warnings == []
    assert settings.interval_min == 60
    assert settings.notify.max_per_hour == 3 and settings.notify.max_per_day == 15
    assert settings.retention_days == 30


def test_round_trip(tmp_path: Path) -> None:
    target = tmp_path / "settings.toml"
    settings = Settings()
    settings.interval_min = 30
    settings.notify.quiet_hours_start = "22:30"
    save_settings(settings, target)
    loaded, warnings = load_settings(target)
    assert warnings == []
    assert loaded.interval_min == 30
    assert loaded.notify.quiet_hours_start == "22:30"


def test_invalid_value_gives_defaults_with_warning() -> None:
    paths.settings_file().write_text("interval_min = -5\n", encoding="utf-8")
    settings, warnings = load_settings()
    assert settings.interval_min == 60
    assert len(warnings) == 1 and "interval_min" in warnings[0]


def test_unknown_keys_are_ignored() -> None:
    paths.settings_file().write_text("future_option = true\ninterval_min = 15\n", "utf-8")
    settings, warnings = load_settings()
    assert warnings == [] and settings.interval_min == 15


def test_missing_localappdata_falls_back_to_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("AGENTWARE_HOME")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "user")
    assert paths.data_dir() == tmp_path / "user" / ".agentware"


def test_localappdata_used_by_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("AGENTWARE_HOME")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert paths.data_dir() == tmp_path / "Local" / "Agentware"


def test_warnings_do_not_contain_absolute_paths(tmp_path: Path) -> None:
    bad = tmp_path / "settings.toml"
    bad.write_text("interval_min = [", encoding="utf-8")
    _, warnings = load_settings(bad)
    assert warnings and str(tmp_path) not in " ".join(warnings)
    assert "settings.toml" in warnings[0]

    invalid = tmp_path / "other.toml"
    invalid.write_text("interval_min = 1\n", encoding="utf-8")
    _, warnings = load_settings(invalid)
    assert warnings and str(tmp_path) not in " ".join(warnings)

    _, warnings = load_settings(tmp_path)  # a directory: OSError text embeds the path
    assert warnings and str(tmp_path) not in " ".join(warnings)


def test_default_retry_after_cap_is_30() -> None:
    assert Settings().http.max_retry_after_s == 30.0


def test_allow_private_hosts_setting_defaults_off_and_round_trips(tmp_path: Path) -> None:
    assert Settings().http.allow_private_hosts is False
    target = tmp_path / "settings.toml"
    target.write_text("[http]\nallow_private_hosts = true\n", encoding="utf-8")
    loaded, warnings = load_settings(target)
    assert warnings == [] and loaded.http.allow_private_hosts is True

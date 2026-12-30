"""Duration parser + config duration keys."""

from __future__ import annotations

from pathlib import Path

import pytest
import tomllib

from app.app_config import (
    DEFAULT_GIT_AUTO_COMMIT_SECONDS,
    DEFAULT_LOCK_STALE_SECONDS,
    DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS,
    DEFAULT_SESSION_STORE_TTL_SECONDS,
    app_config_path,
    default_config_toml_text,
    load_app_config,
    resolve_app_config,
    save_app_config,
    update_app_config,
)
from app.config import Settings, settings_from_app_config
from app.duration import (
    DurationError,
    MAX_DURATION_SECONDS,
    format_duration,
    parse_duration,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        (1800, 1800),
        ("1800", 1800),
        ("1800s", 1800),
        ("30m", 1800),
        ("12h", 12 * 3600),
        ("30d", 30 * 24 * 3600),
        ("5w", 5 * 7 * 24 * 3600),
        ("1y", MAX_DURATION_SECONDS),
        ("1.5h", int(1.5 * 3600)),
    ],
)
def test_parse_duration(raw, expected):
    assert parse_duration(raw) == expected


def test_parse_duration_rejects_over_max():
    with pytest.raises(DurationError):
        parse_duration("366d")
    with pytest.raises(DurationError):
        parse_duration("2y")


def test_parse_duration_rejects_garbage():
    with pytest.raises(DurationError):
        parse_duration("nope")
    with pytest.raises(DurationError):
        parse_duration(True)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (0, "0s"),
        (45, "45s"),
        (180, "3m"),
        (120, "2m"),
        (3600, "1h"),
        (86400, "1d"),
        (7 * 86400, "1w"),
        (MAX_DURATION_SECONDS, "1y"),
    ],
)
def test_format_duration(seconds, expected):
    assert format_duration(seconds) == expected
    assert parse_duration(expected) == seconds


def test_resolve_defaults_and_legacy_seconds():
    resolved = resolve_app_config({"projects_dir": "/tmp/rq"})
    assert resolved["lock_stale_seconds"] == DEFAULT_LOCK_STALE_SECONDS
    assert resolved["git_auto_commit_interval_seconds"] == DEFAULT_GIT_AUTO_COMMIT_SECONDS
    assert (
        resolved["session_cookie_max_age_seconds"]
        == DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS
    )
    assert resolved["session_store_ttl_seconds"] == DEFAULT_SESSION_STORE_TTL_SECONDS
    assert resolved["wal_max_flush"] == "3m"
    assert resolved["wal_max_flush_seconds"] == 180

    legacy = resolve_app_config(
        {"projects_dir": "/tmp/rq", "lock_stale_seconds": 900}
    )
    assert legacy["lock_stale_seconds"] == 900
    assert legacy["lock_stale"] == "15m"

    legacy_wal = resolve_app_config(
        {"projects_dir": "/tmp/rq", "wal_max_flush_seconds": 180}
    )
    assert legacy_wal["wal_max_flush"] == "3m"
    assert legacy_wal["wal_max_flush_seconds"] == 180


def test_default_toml_comments_out_durations():
    text = default_config_toml_text("/tmp/RubyQuill", "/tmp/RubyQuill/manuscripts")
    projects_line = [
        line for line in text.splitlines() if line.startswith("projects_dir = ")
    ][0]
    assert "RubyQuill" in projects_line
    assert 'projects_dir = ' in text
    assert '# lock_stale = "30m"' in text
    assert '# session_cookie_max_age = "30d"' in text
    assert '# session_store_ttl = "5w"' in text
    assert '# git_auto_commit = "10m"' in text
    assert '# wal_max_flush = "3m"' in text
    assert '# lock_heartbeat_disk = "2m"' in text
    assert "# [cloud_backup]" in text
    assert '# frequency = "6h"' in text
    assert "# keep_print_workdir = false" in text
    assert '# log_level = "info"' in text
    assert '# font_cache_max = "128m"' in text
    live = [
        line
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert live[0].startswith("projects_dir = ")
    assert any(line.startswith("manuscripts_dir = ") for line in live)
    assert "layout_version = 2" in live


def test_duration_round_trip_preserves_suffix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    xdg_config = tmp_path / "config"
    xdg_data = tmp_path / "data"
    xdg_config.mkdir()
    xdg_data.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    monkeypatch.setenv("XDG_DATA_HOME", str(xdg_data))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()

    save_app_config(
        {
            "projects_dir": str(xdg_data / "RubyQuill"),
            "wal_max_flush": "3m",
            "lock_request_timeout": "45s",
        }
    )
    updated = update_app_config({"wal_max_flush": "3m", "wal_idle_flush": "45s"})
    assert updated["wal_max_flush"] == "3m"
    assert updated["wal_max_flush_seconds"] == 180
    assert updated["wal_idle_flush"] == "45s"

    on_disk = tomllib.loads(app_config_path().read_text(encoding="utf-8"))
    assert on_disk["wal_max_flush"] == "3m"
    assert on_disk["wal_idle_flush"] == "45s"
    assert "wal_max_flush_seconds" not in on_disk


def test_settings_include_session_ttls(settings: Settings):
    assert settings.session_cookie_max_age_seconds == 30 * 24 * 3600
    assert settings.session_store_ttl_seconds == 5 * 7 * 24 * 3600
    cfg = load_app_config(create_if_missing=False)
    assert cfg["lock_stale_seconds"] == 1800


def test_log_level_default_and_validation():
    assert resolve_app_config({})["log_level"] == "info"
    assert resolve_app_config({"log_level": " DEBUG "})["log_level"] == "debug"
    for bad in ("verbose", "", 10):
        with pytest.raises(ValueError, match="log_level must be one of"):
            resolve_app_config({"log_level": bad})


def test_log_level_survives_save(settings: Settings):
    def on_disk() -> dict:
        return tomllib.loads(app_config_path().read_text(encoding="utf-8"))

    assert "log_level" not in on_disk()

    path = app_config_path()
    path.write_text(
        'log_level = "debug"\n' + path.read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert update_app_config({"wal_max_flush": "3m"})["log_level"] == "debug"
    assert on_disk()["log_level"] == "debug"
    assert settings_from_app_config().log_level == "debug"


def test_keep_print_workdir_defaults_false_and_survives_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    xdg_config = tmp_path / "config"
    xdg_data = tmp_path / "data"
    xdg_config.mkdir()
    xdg_data.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    monkeypatch.setenv("XDG_DATA_HOME", str(xdg_data))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()

    resolved = resolve_app_config({"projects_dir": str(xdg_data / "RubyQuill")})
    assert resolved["keep_print_workdir"] is False

    save_app_config(
        {
            "projects_dir": str(xdg_data / "RubyQuill"),
            "keep_print_workdir": True,
        }
    )
    on_disk = tomllib.loads(app_config_path().read_text(encoding="utf-8"))
    assert on_disk["keep_print_workdir"] is True

    updated = update_app_config({"wal_max_flush": "3m"})
    assert updated["keep_print_workdir"] is True
    on_disk = tomllib.loads(app_config_path().read_text(encoding="utf-8"))
    assert on_disk["keep_print_workdir"] is True

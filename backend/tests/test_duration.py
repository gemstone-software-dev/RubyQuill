"""Duration parser + config duration keys."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.app_config import (
    DEFAULT_GIT_AUTO_COMMIT_SECONDS,
    DEFAULT_LOCK_STALE_SECONDS,
    DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS,
    DEFAULT_SESSION_STORE_TTL_SECONDS,
    default_config_toml_text,
    load_app_config,
    resolve_app_config,
)
from app.config import Settings
from app.duration import DurationError, MAX_DURATION_SECONDS, parse_duration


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


def test_resolve_defaults_and_legacy_seconds():
    resolved = resolve_app_config({"projects_dir": "/tmp/rq"})
    assert resolved["lock_stale_seconds"] == DEFAULT_LOCK_STALE_SECONDS
    assert resolved["git_auto_commit_interval_seconds"] == DEFAULT_GIT_AUTO_COMMIT_SECONDS
    assert (
        resolved["session_cookie_max_age_seconds"]
        == DEFAULT_SESSION_COOKIE_MAX_AGE_SECONDS
    )
    assert resolved["session_store_ttl_seconds"] == DEFAULT_SESSION_STORE_TTL_SECONDS

    legacy = resolve_app_config(
        {"projects_dir": "/tmp/rq", "lock_stale_seconds": 900}
    )
    assert legacy["lock_stale_seconds"] == 900


def test_default_toml_comments_out_durations():
    text = default_config_toml_text("/tmp/RubyQuill")
    assert 'projects_dir = "/tmp/RubyQuill"' in text
    assert '# lock_stale = "30m"' in text
    assert '# session_cookie_max_age = "30d"' in text
    assert '# session_store_ttl = "5w"' in text
    assert '# git_auto_commit = "10m"' in text
    live = [
        line
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert live == ['projects_dir = "/tmp/RubyQuill"']


def test_settings_include_session_ttls(settings: Settings):
    assert settings.session_cookie_max_age_seconds == 30 * 24 * 3600
    assert settings.session_store_ttl_seconds == 5 * 7 * 24 * 3600
    cfg = load_app_config(create_if_missing=False)
    assert cfg["lock_stale_seconds"] == 1800

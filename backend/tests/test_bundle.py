"""Frozen and source paths for the packaged desktop app."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from app.bundle import frozen_static_dir, icon_path, is_frozen
from app.compile.fonts_export import resolve_core_fonts_root
from app.main import _resolve_help_dir, _resolve_licenses_dir, _resolve_static_dir


def test_source_checkout_is_not_frozen() -> None:
    assert is_frozen() is False
    assert frozen_static_dir() is None


def test_frozen_static_help_and_licenses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    static = tmp_path / "static"
    (static / "help").mkdir(parents=True)
    (static / "licenses").mkdir()
    (static / "index.html").write_text("ui", encoding="utf-8")
    (static / "help" / "index.html").write_text("help", encoding="utf-8")
    (static / "licenses" / "index.html").write_text("licenses", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.delenv("RUBYQUILL_STATIC_DIR", raising=False)
    monkeypatch.delenv("RUBYQUILL_HELP_DIR", raising=False)

    assert frozen_static_dir() == static
    assert _resolve_static_dir() == static
    assert _resolve_help_dir(static) == static / "help"
    assert _resolve_licenses_dir(static) == static / "licenses"


def test_frozen_core_fonts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fonts = tmp_path / "static" / "fonts" / "core"
    fonts.mkdir(parents=True)
    (tmp_path / "static" / "index.html").write_text("ui", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.delenv("RUBYQUILL_CORE_FONTS_DIR", raising=False)
    assert resolve_core_fonts_root() == fonts


def test_icon_path_finds_build_ico(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.bundle.REPO_DIR", tmp_path)
    (tmp_path / "build").mkdir()
    built = tmp_path / "build" / "RubyQuill.ico"
    built.write_bytes(b"ico")
    assert icon_path() == built

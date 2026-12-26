"""Application-scoped derived-font cache."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
import tomllib

from app.app_config import (
    app_config_path,
    default_config_toml_text,
    font_cache_dir,
    load_app_config,
    parse_byte_size,
    resolve_app_config,
    save_app_config,
    update_app_config,
)
from app.compile.emoji_export import subset_colrv1_to_woff2
from app.compile.font_cache import FONT_CACHE_VERSION, get_or_build_cached
from app.compile.fonts_export import resolve_core_fonts_root
from app.compile.print_fonts import prepare_print_fonts, subset_colrv1_to_ttf
from app.config import Settings


def _cache_files() -> list[Path]:
    root = font_cache_dir()
    if not root.is_dir():
        return []
    return [path for path in root.rglob("*") if path.is_file() and not path.name.startswith(".")]


def test_parse_byte_size_accepts_bytes_and_suffixes():
    assert parse_byte_size(0) == 0
    assert parse_byte_size("0") == 0
    assert parse_byte_size(128) == 128
    assert parse_byte_size("128m") == 128 * 1024 * 1024
    assert parse_byte_size("1g") == 1024 * 1024 * 1024
    assert parse_byte_size("512k") == 512 * 1024


def test_font_cache_max_defaults_and_round_trip(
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
    assert resolved["font_cache_max"] == "128m"
    assert resolved["font_cache_max_bytes"] == 128 * 1024 * 1024

    text = default_config_toml_text("/tmp/RubyQuill")
    assert '# font_cache_max = "128m"' in text

    save_app_config(
        {
            "projects_dir": str(xdg_data / "RubyQuill"),
            "font_cache_max": "64m",
        }
    )
    on_disk = tomllib.loads(app_config_path().read_text(encoding="utf-8"))
    assert on_disk["font_cache_max"] == "64m"

    updated = update_app_config({"wal_max_flush": "3m"})
    assert updated["font_cache_max"] == "64m"
    on_disk = tomllib.loads(app_config_path().read_text(encoding="utf-8"))
    assert on_disk["font_cache_max"] == "64m"

    disabled = update_app_config({"font_cache_max": 0})
    assert disabled["font_cache_max_bytes"] == 0
    loaded = load_app_config(create_if_missing=False)
    assert loaded["font_cache_max_bytes"] == 0


def test_print_font_cache_hit_skips_instancing(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = {"n": 0}
    import app.compile.print_fonts as print_fonts

    real = print_fonts.instantiateVariableFont

    def _counting(*args, **kwargs):
        calls["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(print_fonts, "instantiateVariableFont", _counting)
    styles = {"paragraph": {"normal": {"attrs": {"font_family": "Source Serif 4"}}}}
    first = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts-a",
        custom_styles=styles,
    )
    assert calls["n"] > 0
    first_bytes = {
        path.name: path.read_bytes()
        for path in first
        if path.name == "400-normal.ttf" and "Source" in path.parent.name
    }
    assert first_bytes
    assert _cache_files()

    calls["n"] = 0
    second = prepare_print_fonts(
        project_root=tmp_path,
        dest_dir=tmp_path / "fonts-b",
        custom_styles=styles,
    )
    assert calls["n"] == 0
    second_bytes = {
        path.name: path.read_bytes()
        for path in second
        if path.name == "400-normal.ttf" and "Source" in path.parent.name
    }
    assert second_bytes == first_bytes


def test_color_emoji_subset_cache_hit(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    core = resolve_core_fonts_root()
    assert core is not None
    master = core / "NotoColorEmoji" / "NotoColorEmoji.woff2"
    assert master.is_file()

    calls = {"n": 0}
    from fontTools.subset import Subsetter

    real_subset = Subsetter.subset

    def _counting(self, font):
        calls["n"] += 1
        return real_subset(self, font)

    monkeypatch.setattr(Subsetter, "subset", _counting)

    dest_a = tmp_path / "a" / "subset.ttf"
    dest_b = tmp_path / "b" / "subset.ttf"
    subset_colrv1_to_ttf(master_ttf_or_woff2=master, text="😀👋", dest_ttf=dest_a)
    assert calls["n"] == 1
    subset_colrv1_to_ttf(master_ttf_or_woff2=master, text="😀👋", dest_ttf=dest_b)
    assert calls["n"] == 1
    assert dest_a.read_bytes() == dest_b.read_bytes()

    dest_c = tmp_path / "c" / "subset.woff2"
    dest_d = tmp_path / "d" / "subset.woff2"
    subset_colrv1_to_woff2(master_ttf_or_woff2=master, text="😀👋", dest_woff2=dest_c)
    html_calls = calls["n"]
    subset_colrv1_to_woff2(master_ttf_or_woff2=master, text="😀👋", dest_woff2=dest_d)
    assert calls["n"] == html_calls
    assert dest_c.read_bytes() == dest_d.read_bytes()

    dest_e = tmp_path / "e" / "subset.ttf"
    subset_colrv1_to_ttf(master_ttf_or_woff2=master, text="😀🎉", dest_ttf=dest_e)
    assert calls["n"] == html_calls + 1


def test_cache_miss_when_master_or_pipeline_changes(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "master.woff2"
    src.write_bytes(b"master-v1")
    builds = {"n": 0}

    def builder(dest: Path) -> None:
        builds["n"] += 1
        dest.write_bytes(b"ttf-" + src.read_bytes())

    dest1 = tmp_path / "out1.ttf"
    get_or_build_cached(
        kind="instance",
        sources=[src],
        dest=dest1,
        suffix="ttf",
        extra={"weight": 400, "style": "normal"},
        builder=builder,
    )
    assert builds["n"] == 1

    dest2 = tmp_path / "out2.ttf"
    get_or_build_cached(
        kind="instance",
        sources=[src],
        dest=dest2,
        suffix="ttf",
        extra={"weight": 400, "style": "normal"},
        builder=builder,
    )
    assert builds["n"] == 1
    assert dest2.read_bytes() == dest1.read_bytes()

    src.write_bytes(b"master-v2")
    dest3 = tmp_path / "out3.ttf"
    get_or_build_cached(
        kind="instance",
        sources=[src],
        dest=dest3,
        suffix="ttf",
        extra={"weight": 400, "style": "normal"},
        builder=builder,
    )
    assert builds["n"] == 2
    assert dest3.read_bytes() == b"ttf-master-v2"

    monkeypatch.setattr("app.compile.font_cache.FONT_CACHE_VERSION", FONT_CACHE_VERSION + 1)
    dest4 = tmp_path / "out4.ttf"
    get_or_build_cached(
        kind="instance",
        sources=[src],
        dest=dest4,
        suffix="ttf",
        extra={"weight": 400, "style": "normal"},
        builder=builder,
    )
    assert builds["n"] == 3


def test_lru_evicts_oldest_when_over_cap(
    settings: Settings, tmp_path: Path
) -> None:
    update_app_config({"font_cache_max": 40})
    src_a = tmp_path / "a.bin"
    src_b = tmp_path / "b.bin"
    src_a.write_bytes(b"source-a")
    src_b.write_bytes(b"source-b")

    def builder_a(dest: Path) -> None:
        dest.write_bytes(b"A" * 24)

    def builder_b(dest: Path) -> None:
        dest.write_bytes(b"B" * 24)

    get_or_build_cached(
        kind="instance",
        sources=[src_a],
        dest=tmp_path / "a.ttf",
        suffix="ttf",
        extra={"weight": 400, "style": "normal"},
        builder=builder_a,
    )
    time.sleep(0.02)
    get_or_build_cached(
        kind="instance",
        sources=[src_b],
        dest=tmp_path / "b.ttf",
        suffix="ttf",
        extra={"weight": 400, "style": "normal"},
        builder=builder_b,
    )
    remaining = _cache_files()
    assert len(remaining) == 1
    assert remaining[0].read_bytes() == b"B" * 24


def test_zero_cache_max_writes_no_cache_files(
    settings: Settings, tmp_path: Path
) -> None:
    update_app_config({"font_cache_max": 0})
    src = tmp_path / "master.bin"
    src.write_bytes(b"master")

    def builder(dest: Path) -> None:
        dest.write_bytes(b"derived")

    dest = tmp_path / "out.ttf"
    get_or_build_cached(
        kind="instance",
        sources=[src],
        dest=dest,
        suffix="ttf",
        extra={"weight": 400, "style": "normal"},
        builder=builder,
    )
    assert dest.read_bytes() == b"derived"
    assert _cache_files() == []

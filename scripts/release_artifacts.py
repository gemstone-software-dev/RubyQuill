#!/usr/bin/env python3
"""Prepare GitHub Release artifact names, Windows files, and the docs zip."""

from __future__ import annotations

import argparse
import re
import shutil
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DIST = REPO / "dist"
RELEASE = REPO / "release"
HELP = REPO / "docs" / "_build" / "html"
VERSION_FILE = REPO / "backend" / "app" / "__init__.py"
DOCS_CONF = REPO / "docs" / "conf.py"
WINDOWS_ZIP = "RubyQuill-windows.zip"
SETUP = "RubyQuill-Setup.exe"


def tag_version(tag: str) -> str:
    version = tag[1:] if tag.startswith("v") else tag
    if not version:
        raise SystemExit(f"empty version from tag {tag!r}")
    return version


def app_version() -> str:
    text = VERSION_FILE.read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if not match:
        raise SystemExit(f"Could not read __version__ from {VERSION_FILE}")
    return match.group(1)


def docs_release() -> str:
    text = DOCS_CONF.read_text(encoding="utf-8")
    match = re.search(r'^release\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if not match:
        raise SystemExit(f"Could not read release from {DOCS_CONF}")
    return match.group(1)


def check_version(tag: str) -> str:
    version = tag_version(tag)
    app = app_version()
    docs = docs_release()
    if version != app or version != docs:
        raise SystemExit(
            "release version mismatch: "
            f"tag {tag!r} -> {version!r}, "
            f"{VERSION_FILE.name} {app!r}, "
            f"docs/conf.py {docs!r}"
        )
    return version


def published_names(version: str, *, prerelease: bool) -> tuple[str, str, str]:
    docs = f"RubyQuill-{version}-docs.zip"
    if prerelease:
        return (
            f"RubyQuill-{version}-windows.zip",
            f"RubyQuill-{version}-Setup.exe",
            docs,
        )
    return (WINDOWS_ZIP, SETUP, docs)


def stage_windows(version: str, *, prerelease: bool, dist: Path = DIST, dest: Path = RELEASE) -> None:
    zip_name, setup_name, _docs = published_names(version, prerelease=prerelease)
    sources = {
        WINDOWS_ZIP: dist / WINDOWS_ZIP,
        SETUP: dist / SETUP,
    }
    for path in sources.values():
        if not path.is_file():
            raise SystemExit(f"missing {path}")
    dest.mkdir(parents=True, exist_ok=True)
    mapping = {
        sources[WINDOWS_ZIP]: dest / zip_name,
        sources[SETUP]: dest / setup_name,
    }
    for src, target in mapping.items():
        if target.exists():
            target.unlink()
        shutil.copy2(src, target)
        print(f"Staged {target}")


def zip_docs(version: str, *, html: Path = HELP, dest: Path = RELEASE) -> Path:
    index = html / "index.html"
    if not index.is_file():
        raise SystemExit(f"missing {index}; build the Sphinx manual first")
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / f"RubyQuill-{version}-docs.zip"
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(html.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(html).as_posix())
    print(f"Wrote {archive}")
    return archive


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check-version", help="fail unless tag, app, and docs versions match")
    check.add_argument("--tag", required=True)

    names = sub.add_parser("names", help="print published zip, installer, and docs zip names")
    names.add_argument("--tag", required=True)
    names.add_argument("--prerelease", action="store_true")

    stage = sub.add_parser("stage-windows", help="copy Windows zip and installer to release/")
    stage.add_argument("--tag", required=True)
    stage.add_argument("--prerelease", action="store_true")

    docs = sub.add_parser("zip-docs", help="zip docs/_build/html as RubyQuill-<version>-docs.zip")
    docs.add_argument("--tag", required=True)

    args = parser.parse_args(argv)
    version = check_version(args.tag)

    if args.command == "check-version":
        print(version)
        return 0
    if args.command == "names":
        for name in published_names(version, prerelease=args.prerelease):
            print(name)
        return 0
    if args.command == "stage-windows":
        stage_windows(version, prerelease=args.prerelease)
        return 0
    if args.command == "zip-docs":
        zip_docs(version)
        return 0
    raise SystemExit(f"unknown command {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())

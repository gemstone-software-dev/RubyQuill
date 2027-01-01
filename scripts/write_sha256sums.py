#!/usr/bin/env python3
"""Write dist/SHA256SUM.txt for release downloads.

By default this hashes the CI/local Windows zip and installer. Pass the
published filenames to include a docs zip or versioned prerelease names.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DIST = REPO / "dist"
SUMS = DIST / "SHA256SUM.txt"
ARTIFACTS = (
    "RubyQuill-windows.zip",
    "RubyQuill-Setup.exe",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_sums(dist: Path = DIST, names: tuple[str, ...] | list[str] = ARTIFACTS) -> Path:
    if not names:
        raise SystemExit("no artifacts to hash")
    lines: list[str] = []
    for name in names:
        path = dist / name
        if not path.is_file():
            raise SystemExit(f"missing {path}")
        lines.append(f"{sha256_file(path)}  {name}")
    dest = dist / "SHA256SUM.txt"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "names",
        nargs="*",
        help="filenames under --dist (default: Windows zip and installer)",
    )
    parser.add_argument(
        "--dist",
        type=Path,
        default=DIST,
        help="directory that holds the artifacts (default: dist/)",
    )
    args = parser.parse_args(argv)
    names = tuple(args.names) if args.names else ARTIFACTS
    path = write_sums(args.dist, names)
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

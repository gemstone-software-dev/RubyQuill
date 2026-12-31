#!/usr/bin/env python3
"""Write dist/SHA256SUM.txt for the Windows zip and installer."""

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


def write_sums(dist: Path = DIST) -> Path:
    lines: list[str] = []
    for name in ARTIFACTS:
        path = dist / name
        if not path.is_file():
            raise SystemExit(f"missing {path}")
        lines.append(f"{sha256_file(path)}  {name}")
    dest = dist / "SHA256SUM.txt"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    path = write_sums()
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

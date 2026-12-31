#!/usr/bin/env python3
"""Silent-install, smoke-test, and uninstall the Windows installer."""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SETUP = REPO / "dist" / "RubyQuill-Setup.exe"
DEFAULT_SUMS = REPO / "dist" / "SHA256SUM.txt"
SMOKE = REPO / "scripts" / "smoke_packaged.py"


class SmokeError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sums(sums: Path) -> None:
    if not sums.is_file():
        raise SmokeError(f"missing {sums}")
    for raw in sums.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        digest, name = line.split(None, 1)
        path = sums.parent / name
        if not path.is_file():
            raise SmokeError(f"SHA256SUM.txt lists missing file {name}")
        actual = sha256_file(path)
        if actual != digest.lower():
            raise SmokeError(f"{name} does not match SHA256SUM.txt")


def run_checked(command: list[str], *, timeout: float) -> None:
    completed = subprocess.run(command, timeout=timeout)
    if completed.returncode != 0:
        raise SmokeError(f"{command[0]} exited {completed.returncode}")


def find_uninstaller(install_dir: Path) -> Path:
    matches = sorted(install_dir.glob("unins*.exe"))
    if not matches:
        raise SmokeError(f"uninstaller missing under {install_dir}")
    return matches[0]


def run_smoke(setup: Path, sums: Path) -> None:
    if sys.platform != "win32":
        raise SmokeError("installer smoke test requires Windows")
    if not setup.is_file():
        raise SmokeError(f"installer not found: {setup}")
    verify_sums(sums)

    with tempfile.TemporaryDirectory(prefix="rq-installer-") as raw:
        root = Path(raw)
        install_dir = root / "app"
        manuscripts = root / "xdg_data_home" / "RubyQuill" / "manuscripts"
        manuscripts.mkdir(parents=True)
        sentinel = manuscripts / "uninstall-sentinel.txt"
        sentinel.write_text("leave manuscripts alone\n", encoding="utf-8")

        run_checked(
            [
                str(setup),
                "/VERYSILENT",
                "/NORESTART",
                "/SUPPRESSMSGBOXES",
                f"/DIR={install_dir}",
            ],
            timeout=180,
        )
        exe = install_dir / "RubyQuill.exe"
        if not exe.is_file():
            raise SmokeError(f"installed executable missing: {exe}")

        smoke = subprocess.run(
            [sys.executable, str(SMOKE), "--exe", str(exe)],
            timeout=300,
        )
        if smoke.returncode != 0:
            raise SmokeError("packaged smoke test failed for the installed app")

        uninstaller = find_uninstaller(install_dir)
        run_checked(
            [str(uninstaller), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"],
            timeout=120,
        )
        # Inno's uninstaller deletes unins000.exe after the process exits.
        deadline = time.monotonic() + 20
        while install_dir.exists() and time.monotonic() < deadline:
            time.sleep(0.2)
        if install_dir.exists():
            leftover = [path for path in install_dir.rglob("*") if path.is_file()]
            raise SmokeError(f"uninstall left files: {leftover[:5] or [install_dir]}")
        if not sentinel.is_file():
            raise SmokeError("uninstall removed the sentinel manuscript file")
        if sentinel.read_text(encoding="utf-8") != "leave manuscripts alone\n":
            raise SmokeError("uninstall changed the sentinel manuscript file")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", type=Path, default=DEFAULT_SETUP)
    parser.add_argument("--sums", type=Path, default=DEFAULT_SUMS)
    args = parser.parse_args(argv)
    try:
        run_smoke(args.setup.resolve(), args.sums.resolve())
    except SmokeError as exc:
        print(f"installer smoke test failed: {exc}", file=sys.stderr)
        return 1
    print("Installer smoke test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

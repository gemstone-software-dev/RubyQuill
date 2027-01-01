#!/usr/bin/env python3
"""Build the unsigned per-user Windows installer for RubyQuill.

Run from the repo root after ``scripts/build_windows.py``:

  python scripts/build_windows_installer.py
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ONEDIR_EXE = REPO / "dist" / "RubyQuill" / "RubyQuill.exe"
ICON = REPO / "build" / "RubyQuill.ico"
ISS = REPO / "packaging" / "rubyquill.iss"
BOOTSTRAPPER = REPO / "build" / "MicrosoftEdgeWebview2Setup.exe"
SETUP = REPO / "dist" / "RubyQuill-Setup.exe"
VERSION_FILE = REPO / "backend" / "app" / "__init__.py"
BOOTSTRAPPER_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
BOOTSTRAPPER_SHA256 = "63e5bf691a7ef836950a28ab98dca63a0572bdadabe15a69588e61cf7f1812a1"

def _iscc_candidates() -> tuple[Path, ...]:
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs"
    return (
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        local / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
        local / "Inno Setup 7" / "ISCC.exe",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def app_version() -> str:
    text = VERSION_FILE.read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if not match:
        raise SystemExit(f"Could not read __version__ from {VERSION_FILE}")
    return match.group(1)


def version_info(version: str) -> str:
    parts = re.findall(r"\d+", version)
    while len(parts) < 4:
        parts.append("0")
    return ".".join(parts[:4])


def find_iscc() -> Path:
    env = os.environ.get("ISCC")
    if env:
        path = Path(env)
        if path.is_file():
            return path
        raise SystemExit(f"ISCC is set but not a file: {env}")
    which = shutil.which("ISCC") or shutil.which("iscc")
    if which:
        return Path(which)
    for candidate in _iscc_candidates():
        if candidate.is_file():
            return candidate
    raise SystemExit(
        "Inno Setup 6 compiler (ISCC.exe) was not found. "
        "Install Inno Setup 6 and retry."
    )


def microsoft_signed(path: Path) -> None:
    command = [
        "powershell",
        "-NoProfile",
        "-Command",
        (
            'Import-Module "$PSHOME\\Modules\\Microsoft.PowerShell.Security"; '
            "$sig = Get-AuthenticodeSignature -FilePath "
            f"'{path}'; "
            "if ($sig.Status -ne 'Valid') { exit 2 }; "
            "if ($sig.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') { exit 3 }"
        ),
    ]
    # #region agent log
    try:
        import json as _json, time as _time
        _log = Path(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-dabfab.log")
        _log.parent.mkdir(parents=True, exist_ok=True)
        with _log.open("a", encoding="utf-8") as _f:
            _f.write(_json.dumps({"sessionId": "dabfab", "runId": "installer-pre", "hypothesisId": "A,D,E", "location": "build_windows_installer.py:microsoft_signed", "message": "signature check start", "data": {"path": str(path), "exists": path.is_file(), "powershell": shutil.which("powershell"), "pwsh": shutil.which("pwsh"), "PSModulePath": os.environ.get("PSModulePath", ""), " ComSpec": os.environ.get("ComSpec", "")}, "timestamp": int(_time.time() * 1000)}) + "\n")
    except Exception:
        pass
    # #endregion
    # Windows stores this as PSMODULEPATH; GitHub pwsh puts PowerShell 7 modules
    # first, and Windows PowerShell then cannot load Get-AuthenticodeSignature.
    env = {
        key: value
        for key, value in os.environ.items()
        if key.lower() != "psmodulepath"
    }
    completed = subprocess.run(
        command, check=False, capture_output=True, text=True, env=env
    )
    # #region agent log
    try:
        import json as _json, time as _time
        _log = Path(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-dabfab.log")
        with _log.open("a", encoding="utf-8") as _f:
            _f.write(_json.dumps({"sessionId": "dabfab", "runId": "installer-pre", "hypothesisId": "A,B,C,D,E", "location": "build_windows_installer.py:microsoft_signed", "message": "signature check result", "data": {"returncode": completed.returncode, "stdout": (completed.stdout or "")[-1500:], "stderr": (completed.stderr or "")[-1500:]}, "timestamp": int(_time.time() * 1000)}) + "\n")
    except Exception:
        pass
    # #endregion
    if completed.returncode != 0:
        if completed.stdout:
            print(completed.stdout, end="", file=sys.stderr)
        if completed.stderr:
            print(completed.stderr, end="", file=sys.stderr)
        raise SystemExit(
            f"{path.name} is not a valid Microsoft Authenticode signature"
        )


def fetch_bootstrapper() -> None:
    BOOTSTRAPPER.parent.mkdir(parents=True, exist_ok=True)
    if BOOTSTRAPPER.is_file() and sha256_file(BOOTSTRAPPER) == BOOTSTRAPPER_SHA256:
        microsoft_signed(BOOTSTRAPPER)
        return
    print(f"Downloading {BOOTSTRAPPER_URL}", flush=True)
    urllib.request.urlretrieve(BOOTSTRAPPER_URL, BOOTSTRAPPER)
    digest = sha256_file(BOOTSTRAPPER)
    # #region agent log
    try:
        import json as _json, time as _time
        _log = Path(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-dabfab.log")
        _log.parent.mkdir(parents=True, exist_ok=True)
        with _log.open("a", encoding="utf-8") as _f:
            _f.write(_json.dumps({"sessionId": "dabfab", "runId": "installer-pre", "hypothesisId": "B,C", "location": "build_windows_installer.py:fetch_bootstrapper", "message": "bootstrapper hash", "data": {"digest": digest, "expected": BOOTSTRAPPER_SHA256, "match": digest == BOOTSTRAPPER_SHA256, "size": BOOTSTRAPPER.stat().st_size if BOOTSTRAPPER.is_file() else None}, "timestamp": int(_time.time() * 1000)}) + "\n")
    except Exception:
        pass
    # #endregion
    if digest != BOOTSTRAPPER_SHA256:
        BOOTSTRAPPER.unlink(missing_ok=True)
        raise SystemExit(
            "WebView2 bootstrapper SHA-256 mismatch: "
            f"got {digest}, expected {BOOTSTRAPPER_SHA256}"
        )
    microsoft_signed(BOOTSTRAPPER)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)

    if sys.platform != "win32":
        raise SystemExit("This script builds the Windows installer")
    if not ONEDIR_EXE.is_file():
        raise SystemExit(f"missing {ONEDIR_EXE}; run scripts/build_windows.py first")
    if not ICON.is_file():
        raise SystemExit(f"missing {ICON}; run scripts/build_windows.py first")
    if not ISS.is_file():
        raise SystemExit(f"missing {ISS}")

    fetch_bootstrapper()
    version = app_version()
    iscc = find_iscc()
    if SETUP.exists():
        SETUP.unlink()
    command = [
        str(iscc),
        "/Qp",
        f"/DMyAppVersion={version}",
        f"/DMyAppVersionInfo={version_info(version)}",
        str(ISS),
    ]
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=REPO, check=True)
    if not SETUP.is_file():
        raise SystemExit(f"missing {SETUP}")
    print(f"Built {SETUP}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

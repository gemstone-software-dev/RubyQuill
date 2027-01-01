#!/usr/bin/env python3
"""Build the Windows one-folder desktop app with PyInstaller.

Run from the repo root with Python 3.15, after installing
``backend/requirements-packaging.txt``:

  python scripts/build_windows.py
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FRONTEND = REPO / "frontend"
DIST = FRONTEND / "dist"
HELP = REPO / "docs" / "_build" / "html"
LICENSES = REPO / "build" / "licenses"
STAGE = REPO / "build" / "packaging" / "static"
ICON = REPO / "build" / "RubyQuill.ico"
SPEC = REPO / "packaging" / "rubyquill.spec"
OUT = REPO / "dist" / "RubyQuill"
EXE = OUT / "RubyQuill.exe"
ZIP_PATH = REPO / "dist" / "RubyQuill-windows.zip"


def run(command: list[str], *, cwd: Path | None = None) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd or REPO, check=True)


def npm() -> str:
    name = "npm.cmd" if os.name == "nt" else "npm"
    found = shutil.which(name) or shutil.which("npm")
    if not found:
        raise SystemExit("npm was not found on PATH")
    return found


def remove_unused_dictionaries() -> None:
    import spylls

    data = Path(spylls.__file__).resolve().parent / "hunspell" / "data"
    if not (data / "en" / "en_US.dic").is_file():
        raise SystemExit(f"Spylls en_US dictionary missing under {data}")
    for name in ("ru", "sv"):
        folder = data / name
        if folder.exists():
            shutil.rmtree(folder)


def copy_tree(src: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)


def stage_static() -> None:
    if not (DIST / "index.html").is_file():
        raise SystemExit("frontend/dist is missing; run the frontend build first")
    if not (HELP / "index.html").is_file():
        raise SystemExit("docs/_build/html is missing; build the Sphinx manual first")
    if not (LICENSES / "index.html").is_file():
        raise SystemExit("build/licenses is missing; run scripts/collect_licenses.py")
    copy_tree(DIST, STAGE)
    copy_tree(HELP, STAGE / "help")
    copy_tree(LICENSES, STAGE / "licenses")
    fonts = STAGE / "fonts" / "core"
    if not fonts.is_dir():
        raise SystemExit(f"core fonts missing from staged UI: {fonts}")


def _python_runtime_dll(name: str) -> Path | None:
    # #region agent log
    _dbg_folders = (
        Path(sys.base_prefix),
        Path(sys.exec_prefix),
        Path(sys.executable).resolve().parent,
        Path(sys.base_prefix) / "DLLs",
        Path(sys.base_prefix) / "abi3t-compat",
        Path(sys.exec_prefix) / "abi3t-compat",
    )
    _dbg_hits = {str(folder / name): (folder / name).is_file() for folder in _dbg_folders}
    try:
        import json as _json, time as _time
        _log = Path(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-dabfab.log")
        _log.parent.mkdir(parents=True, exist_ok=True)
        with _log.open("a", encoding="utf-8") as _f:
            _f.write(_json.dumps({"sessionId": "dabfab", "runId": "pre-fix", "hypothesisId": "A,B,C,E", "location": "build_windows.py:_python_runtime_dll", "message": "runtime dll search", "data": {"name": name, "base_prefix": sys.base_prefix, "exec_prefix": sys.exec_prefix, "executable": sys.executable, "hits": _dbg_hits}, "timestamp": int(_time.time() * 1000)}) + "\n")
    except Exception:
        pass
    # #endregion
    for folder in (
        Path(sys.base_prefix) / "abi3t-compat",
        Path(sys.exec_prefix) / "abi3t-compat",
        Path(sys.base_prefix),
        Path(sys.exec_prefix),
        Path(sys.executable).resolve().parent,
        Path(sys.base_prefix) / "DLLs",
    ):
        candidate = folder / name
        if candidate.is_file():
            return candidate
    return None


def ensure_abi3t_runtime(internal: Path) -> None:
    """Keep python3t.dll beside ABI3t extensions in the frozen tree."""
    needed = False
    search_roots = [internal, OUT]
    for root in search_roots:
        if not root.is_dir():
            continue
        for pyd in root.rglob("*.pyd"):
            try:
                if b"python3t.dll" in pyd.read_bytes():
                    needed = True
                    break
            except OSError:
                continue
        if needed:
            break
    if not needed:
        return
    dest = internal / "python3t.dll"
    # #region agent log
    try:
        import json as _json, time as _time
        _log = Path(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-dabfab.log")
        _log.parent.mkdir(parents=True, exist_ok=True)
        with _log.open("a", encoding="utf-8") as _f:
            _f.write(_json.dumps({"sessionId": "dabfab", "runId": "pre-fix", "hypothesisId": "C,D", "location": "build_windows.py:ensure_abi3t_runtime", "message": "packaged abi3t runtime check", "data": {"needed": needed, "dest_exists": dest.is_file(), "internal": str(internal), "internal_python3t": (internal / "python3t.dll").is_file(), "out_python3t": (OUT / "python3t.dll").is_file()}, "timestamp": int(_time.time() * 1000)}) + "\n")
    except Exception:
        pass
    # #endregion
    if dest.is_file():
        return
    source = _python_runtime_dll("python3t.dll")
    # #region agent log
    try:
        import json as _json, time as _time
        _log = Path(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-dabfab.log")
        with _log.open("a", encoding="utf-8") as _f:
            _f.write(_json.dumps({"sessionId": "dabfab", "runId": "pre-fix", "hypothesisId": "A,B,C", "location": "build_windows.py:ensure_abi3t_runtime", "message": "copy source lookup", "data": {"source": str(source) if source else None}, "timestamp": int(_time.time() * 1000)}) + "\n")
    except Exception:
        pass
    # #endregion
    if source is None:
        raise SystemExit(
            "ABI3t extension modules need python3t.dll, but it was not found "
            "in the packaged app or the build Python installation"
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)
    print(f"Copied {source} -> {dest}")


def assert_onedir_layout() -> None:
    if not EXE.is_file():
        raise SystemExit(f"missing {EXE}")
    internal = OUT / "_internal"
    ensure_abi3t_runtime(internal)
    search_roots = [internal, OUT]
    pyds: list[Path] = []
    dicts: list[Path] = []
    for root in search_roots:
        if not root.is_dir():
            continue
        pyds.extend(root.rglob("lxml/**/*.pyd"))
        pyds.extend(root.rglob("lxml/**/*.so"))
        dicts.extend(root.rglob("spylls/hunspell/data/*/*.dic"))
        dicts.extend(root.rglob("hunspell/data/*/*.dic"))
    if not pyds:
        raise SystemExit("lxml extension modules were not found as separate files")
    extra = sorted(
        {
            path.parent.name
            for path in dicts
            if path.parent.name not in {"en"}
        }
    )
    if extra:
        raise SystemExit(f"unused spelling dictionaries were packaged: {extra}")
    if not (internal / "static" / "index.html").is_file() and not (
        OUT / "static" / "index.html"
    ).is_file():
        # PyInstaller 6 onedir keeps datas under _internal.
        static_hits = list(OUT.rglob("static/index.html"))
        if not static_hits:
            raise SystemExit("packaged UI static/index.html is missing")
    licenses = list(OUT.rglob("static/licenses/index.html"))
    help_pages = list(OUT.rglob("static/help/index.html"))
    if not licenses:
        raise SystemExit("packaged static/licenses/index.html is missing")
    if not help_pages:
        raise SystemExit("packaged static/help/index.html is missing")
    recovery = list(OUT.rglob("app/recovery/recover_manuscript.py"))
    if not recovery:
        raise SystemExit("packaged recovery kit recover_manuscript.py is missing")


def zip_onedir() -> None:
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in OUT.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(OUT.parent).as_posix())
    print(f"Wrote {ZIP_PATH}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-frontend",
        action="store_true",
        help="use an existing frontend/dist",
    )
    parser.add_argument(
        "--skip-help",
        action="store_true",
        help="use an existing docs/_build/html",
    )
    parser.add_argument("--no-zip", action="store_true")
    args = parser.parse_args(argv)

    if sys.platform != "win32":
        raise SystemExit("This packaging script builds the Windows desktop app")
    if sys.version_info[:2] != (3, 15):
        raise SystemExit(
            f"Packaging requires Python 3.15, not {sys.version.split()[0]}"
        )

    if not args.skip_frontend:
        run([npm(), "ci"], cwd=FRONTEND)
        run([npm(), "run", "build"], cwd=FRONTEND)
    if not args.skip_help:
        run(
            [
                sys.executable,
                "-m",
                "sphinx",
                "-b",
                "html",
                str(REPO / "docs"),
                str(HELP),
            ]
        )

    remove_unused_dictionaries()
    run([sys.executable, str(REPO / "scripts" / "collect_licenses.py"), "--out", str(LICENSES)])
    run([sys.executable, str(REPO / "scripts" / "make_icon.py"), "--out", str(ICON)])
    stage_static()

    work = REPO / "build" / "pyinstaller"
    if work.exists():
        shutil.rmtree(work)
    if OUT.exists():
        shutil.rmtree(OUT)
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(REPO / "dist"),
            "--workpath",
            str(work),
            str(SPEC),
        ]
    )
    assert_onedir_layout()
    if not args.no_zip:
        zip_onedir()
    print(f"Built {EXE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

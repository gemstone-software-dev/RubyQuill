# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-folder build for the Windows desktop app."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

SPECDIR = Path(SPECPATH).resolve()
REPO = SPECDIR.parent
BACKEND = REPO / "backend"
STAGE = REPO / "build" / "packaging" / "static"
ICON = REPO / "build" / "RubyQuill.ico"

datas = [(str(STAGE), "static")]
if ICON.is_file():
    datas.append((str(ICON), "."))

app_root = BACKEND / "app"
for path in app_root.rglob("*"):
    if not path.is_file():
        continue
    # Recovery-kit scripts are shipped as files inside backups, not imported.
    if path.suffix.lower() in {".py", ".pyc", ".pyo"} and path.parent.name != "recovery":
        continue
    dest = path.parent.relative_to(BACKEND).as_posix()
    datas.append((str(path), dest))

binaries = []
hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "webview.platforms.winforms",
    "clr",
    "pythonnet",
    "multipart",
]
hiddenimports += collect_submodules("app")

for package in (
    "webview",
    "pythonnet",
    "clr_loader",
    "lxml",
    "docx",
    "spylls",
    "typst",
    "resvg_py",
    "fontTools",
    "blackrenderer",
    "uharfbuzz",
    "dulwich",
    "PIL",
    "pydantic_core",
    "watchfiles",
    "httptools",
    "websockets",
    "certifi",
):
    collected = collect_all(package)
    datas += collected[0]
    binaries += collected[1]
    hiddenimports += collected[2]

a = Analysis(
    [str(BACKEND / "desktop.py")],
    pathex=[str(BACKEND)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "sphinx", "PyInstaller"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RubyQuill",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon=str(ICON) if ICON.is_file() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="RubyQuill",
)

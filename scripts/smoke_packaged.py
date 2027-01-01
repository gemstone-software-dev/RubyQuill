#!/usr/bin/env python3
"""Smoke-test the frozen Windows desktop app against isolated XDG folders."""

from __future__ import annotations

import argparse
import http.client
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

REPO = Path(__file__).resolve().parents[1]
DEFAULT_EXE = REPO / "dist" / "RubyQuill" / "RubyQuill.exe"
HOST = "127.0.0.1"
WM_CLOSE = 0x0010


class SmokeError(RuntimeError):
    pass


def request(
    port: int,
    method: str,
    path: str,
    *,
    body: dict[str, Any] | None = None,
    timeout: float = 30,
) -> tuple[int, bytes, dict[str, str]]:
    payload = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Host": f"{HOST}:{port}"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
        headers["Content-Length"] = str(len(payload))
    connection = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        data = response.read()
        return response.status, data, {k.lower(): v for k, v in response.getheaders()}
    finally:
        connection.close()


def request_json(
    port: int, method: str, path: str, *, body: dict[str, Any] | None = None, timeout: float = 30
) -> Any:
    status, data, _headers = request(port, method, path, body=body, timeout=timeout)
    if status >= 400:
        raise SmokeError(f"{method} {path} -> {status}: {data[:500]!r}")
    if not data:
        return None
    return json.loads(data.decode("utf-8"))


def wait_health(port: int, timeout: float = 60) -> None:
    deadline = time.monotonic() + timeout
    last = "no response"
    while time.monotonic() < deadline:
        try:
            status, data, _ = request(port, "GET", "/api/health", timeout=2)
            if status == 200 and b'"status"' in data and b"ok" in data:
                return
            last = f"{status} {data[:200]!r}"
        except OSError as exc:
            last = str(exc)
        time.sleep(0.2)
    raise SmokeError(f"packaged app did not become healthy: {last}")


def wait_state(data_dir: Path, timeout: float = 60) -> dict[str, Any]:
    path = data_dir / "desktop.json"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file():
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
            if isinstance(state.get("port"), int):
                return state
        time.sleep(0.1)
    raise SmokeError(f"desktop.json was not written under {data_dir}")


def first_scene_id(tree: dict[str, Any]) -> str:
    def walk(node: Any) -> str | None:
        if isinstance(node, dict):
            if node.get("type") == "scene" and node.get("id"):
                return str(node["id"])
            for value in node.values():
                found = walk(value)
                if found:
                    return found
        elif isinstance(node, list):
            for child in node:
                found = walk(child)
                if found:
                    return found
        return None

    found = walk(tree)
    if not found:
        raise SmokeError("created project has no scene")
    return found


def wait_compile(port: int, slug: str, job_id: str, timeout: float = 180) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    job: dict[str, Any] = {}
    while time.monotonic() < deadline:
        payload = request_json(port, "GET", f"/api/projects/{slug}/compile/{job_id}")
        job = payload["job"]
        if job.get("status") in {"done", "error"}:
            break
        time.sleep(0.3)
    if job.get("status") != "done":
        raise SmokeError(f"compile {job_id} failed: {job}")
    return job


def close_windows_for_pid(pid: int) -> None:
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd: int, _lparam: int) -> bool:
        process = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process))
        if process.value == pid and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    for hwnd in found:
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


def assert_onedir(exe: Path) -> None:
    root = exe.parent
    pyds = list(root.rglob("lxml/**/*.pyd")) + list(root.rglob("lxml/*.pyd"))
    if not pyds:
        raise SmokeError("lxml modules are not separate files in the onedir tree")
    extras = [
        path
        for path in root.rglob("*.dic")
        if path.parent.name in {"ru", "sv"}
    ]
    if extras:
        raise SmokeError(f"unused dictionaries were packaged: {extras}")


def isolated_env(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    for name in (
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
        "XDG_STATE_HOME",
    ):
        folder = root / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        env[name] = str(folder)
    env.pop("RUBYQUILL_STATIC_DIR", None)
    env.pop("RUBYQUILL_HELP_DIR", None)
    env.pop("RUBYQUILL_CORE_FONTS_DIR", None)
    return env


def run_smoke(exe: Path) -> None:
    if not exe.is_file():
        raise SmokeError(f"packaged executable not found: {exe}")
    assert_onedir(exe)

    with tempfile.TemporaryDirectory(prefix="rq-packaged-") as raw:
        root = Path(raw)
        env = isolated_env(root)
        data_dir = Path(env["XDG_DATA_HOME"]) / "RubyQuill"
        log_file = Path(env["XDG_STATE_HOME"]) / "RubyQuill" / "log" / "rubyquill.log"
        proc = subprocess.Popen([str(exe)], env=env, cwd=str(exe.parent))
        try:
            state = wait_state(data_dir)
            port = int(state["port"])
            try:
                wait_health(port)
            except SmokeError:
                log_tail = (
                    log_file.read_text(encoding="utf-8", errors="replace")[-2500:]
                    if log_file.is_file()
                    else ""
                )
                if log_tail:
                    print(log_tail, file=sys.stderr)
                raise

            for path, needle in (
                ("/", b"RubyQuill"),
                ("/licenses/", b"license"),
                ("/help/", b"RubyQuill"),
            ):
                status, body, _ = request(port, "GET", path)
                if status != 200:
                    raise SmokeError(f"GET {path} -> {status}")
                if needle.lower() not in body.lower() and path != "/":
                    # Help and licenses pages should mention the product or licenses.
                    if path == "/licenses/" and b"RubyQuill" not in body and b"license" not in body.lower():
                        raise SmokeError(f"GET {path} did not look like the licenses index")
                    if path == "/help/" and b"html" not in body.lower():
                        raise SmokeError("GET /help/ did not return HTML")

            created = request_json(
                port, "POST", "/api/projects", body={"title": "Packaged Smoke"}
            )
            project = created["project"]
            slug = quote(str(project["slug"]), safe="")
            opened = request_json(
                port,
                "POST",
                f"/api/projects/{slug}/open",
                body={"tab_id": "smoke-tab"},
            )
            tree = opened.get("tree") or request_json(port, "GET", f"/api/projects/{slug}/tree")
            scene_id = first_scene_id(tree)
            html = (
                "<p>Packaged smoke edit with emoji \U0001F600 for EPUB rendering.</p>"
            )
            request_json(
                port,
                "POST",
                f"/api/projects/{slug}/scenes/{scene_id}/checkpoint",
                body={"body_html": html, "git_commit": True, "summary": "smoke edit"},
            )
            request_json(
                port,
                "POST",
                f"/api/projects/{slug}/restore-points",
                body={"reason": "close", "scene_id": scene_id, "body_html": html},
            )
            lock = opened.get("lock") or {}
            session_id = (
                opened.get("caller_session_id")
                or lock.get("session_id")
                or ""
            )
            request_json(
                port,
                "POST",
                f"/api/projects/{slug}/lock/release",
                body={"session_id": session_id, "tab_id": "smoke-tab"},
            )

            status, backup, headers = request(port, "GET", f"/api/projects/{slug}/backup")
            if status != 200 or backup[:2] != b"PK":
                raise SmokeError(f"backup failed: {status} {backup[:300]!r}")
            backup_path = root / "backup.zip"
            backup_path.write_bytes(backup)
            with zipfile.ZipFile(backup_path) as zf:
                names = zf.namelist()
            if not any(name.endswith("rq.project_config.json") for name in names):
                raise SmokeError("backup zip is missing rq.project_config.json")

            artifacts: dict[str, bytes] = {}
            for target in ("html", "epub", "pdf", "docx"):
                started = request_json(
                    port,
                    "POST",
                    f"/api/projects/{slug}/compile",
                    body={"targets": [target]},
                )
                job_id = started["job_id"]
                wait_compile(port, slug, job_id)
                status, blob, _ = request(
                    port,
                    "GET",
                    f"/api/projects/{slug}/compile/{job_id}/download",
                    timeout=60,
                )
                if status != 200 or not blob:
                    raise SmokeError(f"{target} download failed: {status}")
                artifacts[target] = blob
            if artifacts["pdf"][:4] != b"%PDF":
                raise SmokeError("PDF compile did not return a PDF")
            if artifacts["docx"][:2] != b"PK" or artifacts["epub"][:2] != b"PK":
                raise SmokeError("EPUB or DOCX compile did not return a zip package")
            with zipfile.ZipFile(__import__("io").BytesIO(artifacts["epub"])) as zf:
                names = zf.namelist()
            emoji_svg = [name for name in names if "emoji" in name.lower() and name.endswith(".svg")]
            if not emoji_svg:
                raise SmokeError(
                    "EPUB compile did not emit emoji SVG files; a missing renderer may have been swallowed"
                )

            second = subprocess.run(
                [str(exe)], env=env, cwd=str(exe.parent), timeout=30
            )
            if second.returncode != 0:
                raise SmokeError(f"second launch exited {second.returncode}")
            wait_health(port, timeout=10)

            close_windows_for_pid(proc.pid)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired as exc:
                proc.kill()
                raise SmokeError("packaged app did not exit after close") from exc
            if proc.returncode not in (0, None):
                # Windowed apps can return 0; treat non-zero as failure.
                if proc.returncode != 0:
                    raise SmokeError(f"packaged app exited {proc.returncode}")
        finally:
            if proc.poll() is None:
                close_windows_for_pid(proc.pid)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=10)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    args = parser.parse_args(argv)
    try:
        run_smoke(args.exe.resolve())
    except SmokeError as exc:
        print(f"smoke test failed: {exc}", file=sys.stderr)
        return 1
    print("Packaged smoke test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

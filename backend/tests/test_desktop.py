"""Desktop launcher, using a fake pywebview so CI does not need a display."""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import desktop
from app.api import desktop as desktop_api

BACKEND = Path(__file__).resolve().parents[1]


def _wait_for(condition: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


@pytest.fixture(autouse=True)
def no_registered_window() -> Iterator[None]:
    desktop_api.unregister_window()
    yield
    desktop_api.unregister_window()


@pytest.fixture
def errors(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Collect error dialogs instead of showing them."""
    shown: list[str] = []
    monkeypatch.setattr(desktop, "show_error", shown.append)
    return shown


def _api_app() -> FastAPI:
    app = FastAPI()
    app.include_router(desktop_api.router)
    return app


# --- Port and saved state -------------------------------------------------------


def test_saved_port_is_reused() -> None:
    first = desktop.bind_socket(None)
    port = first.getsockname()[1]
    first.close()
    second = desktop.bind_socket(port)
    try:
        assert second.getsockname() == ("127.0.0.1", port)
    finally:
        second.close()


def test_taken_port_falls_back_to_another() -> None:
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        taken = other.getsockname()[1]
        sock = desktop.bind_socket(taken)
        try:
            assert sock.getsockname()[1] != taken
        finally:
            sock.close()


@pytest.mark.parametrize("text", ["", "not json", "[]", '{"port": "80"}', '{"port": 80}'])
def test_bad_state_file_means_no_saved_port(tmp_path: Path, text: str) -> None:
    path = tmp_path / "desktop.json"
    path.write_text(text, encoding="utf-8")
    assert desktop.saved_port(desktop.read_state(path)) is None


# --- Single instance --------------------------------------------------------------


def test_lock_is_exclusive_until_released(tmp_path: Path) -> None:
    first = desktop.InstanceLock(tmp_path / "desktop.lock")
    second = desktop.InstanceLock(tmp_path / "desktop.lock")
    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()


def test_lock_is_exclusive_between_processes(tmp_path: Path) -> None:
    lock = desktop.InstanceLock(tmp_path / "desktop.lock")
    assert lock.acquire()
    script = (
        "import sys, pathlib, desktop;"
        "print(desktop.InstanceLock(pathlib.Path(sys.argv[1])).acquire())"
    )
    try:
        result = subprocess.run(
            [sys.executable, "-c", script, str(tmp_path / "desktop.lock")],
            cwd=BACKEND,
            capture_output=True,
            text=True,
            check=True,
        )
    finally:
        lock.release()
    assert result.stdout.strip() == "False"


def test_second_launch_shows_the_running_window(tmp_path: Path) -> None:
    state_path = tmp_path / "desktop.json"
    held = desktop.InstanceLock(tmp_path / "desktop.lock")
    assert held.acquire()
    sock = desktop.bind_socket(None)
    state_path.write_text(
        json.dumps({"port": sock.getsockname()[1], "token": "secret"}), encoding="utf-8"
    )
    server = desktop.ServerThread(_api_app(), sock)
    server.start()
    shown = threading.Event()
    # The window appears only after the second launch has started asking.
    timer = threading.Timer(0.5, desktop_api.register_window, ("secret", shown.set))
    timer.start()
    try:
        second = desktop.InstanceLock(tmp_path / "desktop.lock")
        assert desktop.acquire_or_hand_off(second, state_path, timeout=10) is False
        assert shown.is_set()
    finally:
        timer.join()
        server.stop()
        sock.close()
        held.release()


def test_second_launch_takes_over_when_the_first_exits(tmp_path: Path) -> None:
    held = desktop.InstanceLock(tmp_path / "desktop.lock")
    assert held.acquire()
    timer = threading.Timer(0.4, held.release)
    timer.start()
    second = desktop.InstanceLock(tmp_path / "desktop.lock")
    try:
        assert desktop.acquire_or_hand_off(second, tmp_path / "none.json", timeout=10)
    finally:
        timer.join()
        second.release()


def test_second_launch_reports_an_app_that_does_not_answer(tmp_path: Path) -> None:
    held = desktop.InstanceLock(tmp_path / "desktop.lock")
    assert held.acquire()
    try:
        with pytest.raises(desktop.StartupError, match="already running"):
            desktop.acquire_or_hand_off(
                desktop.InstanceLock(tmp_path / "desktop.lock"),
                tmp_path / "none.json",
                timeout=0,
            )
    finally:
        held.release()


# --- Focus endpoint -----------------------------------------------------------------


def test_show_endpoint_needs_a_window_and_the_token() -> None:
    client = TestClient(_api_app())
    calls: list[str] = []
    header = desktop_api.TOKEN_HEADER

    assert client.post("/api/desktop/show", headers={header: "t"}).status_code == 404

    desktop_api.register_window("t", lambda: calls.append("show"))
    assert client.post("/api/desktop/show").status_code == 403
    assert client.post("/api/desktop/show", headers={header: "x"}).status_code == 403
    assert calls == []
    assert client.post("/api/desktop/show", headers={header: "t"}).status_code == 204
    assert calls == ["show"]


# --- Closing ------------------------------------------------------------------------


class FakeEvent:
    def __init__(self) -> None:
        self.handlers: list[Callable[[], Any]] = []

    def __iadd__(self, handler: Callable[[], Any]) -> FakeEvent:
        self.handlers.append(handler)
        return self

    def wait(self) -> bool:
        return True


class FakeWindow:
    """Like pywebview: ``destroy`` fires ``closing`` again."""

    def __init__(self, *replies: Any) -> None:
        self.events = SimpleNamespace(closing=FakeEvent(), shown=FakeEvent())
        self.replies = list(replies)
        self.pending: list[Callable[[Any], None]] = []
        self.page_threads: list[threading.Thread] = []
        self.closed = threading.Event()

    def evaluate_js(self, script: str, callback: Callable[[Any], None]) -> None:
        assert "rubyquillPrepareClose" in script
        self.page_threads.append(threading.current_thread())
        if not self.replies:
            self.pending.append(callback)  # still saving
            return
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        callback(reply)

    def click_close(self) -> bool:
        """True when the window really closed."""
        if any(handler() is False for handler in self.events.closing.handlers):
            return False
        self.closed.set()
        return True

    def destroy(self) -> None:
        self.click_close()

    def show(self) -> None:
        pass


class Asker:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.questions: list[str] = []
        self.release = threading.Event()
        self.release.set()

    def __call__(self, window: Any, question: str) -> bool:
        self.questions.append(question)
        self.release.wait(5)
        return self.answer


def _flow(window: FakeWindow, answer: bool = False) -> tuple[desktop.CloseFlow, Asker]:
    ask = Asker(answer)
    flow = desktop.CloseFlow(window, ask)
    window.events.closing += flow.on_closing
    return flow, ask


def test_close_after_a_successful_save() -> None:
    window = FakeWindow({"status": "closed"})
    _, ask = _flow(window)
    assert window.click_close() is False
    assert window.closed.wait(5)
    assert ask.questions == []
    # Calling the page on the GUI thread would deadlock.
    assert window.page_threads[0] is not threading.current_thread()


def test_cancelled_close_stays_open_and_can_be_retried() -> None:
    window = FakeWindow({"status": "cancelled"}, {"status": "closed"})
    flow, ask = _flow(window)
    window.click_close()
    _wait_for(lambda: not flow._saving)
    assert not window.closed.is_set()
    assert ask.questions == []

    window.click_close()
    assert window.closed.wait(5)


@pytest.mark.parametrize("close_anyway", [True, False])
def test_failed_save_asks_first(close_anyway: bool) -> None:
    window = FakeWindow({"status": "failed", "message": "disk full"})
    flow, ask = _flow(window, close_anyway)
    window.click_close()
    _wait_for(lambda: not flow._saving)
    assert len(ask.questions) == 1
    assert "disk full" in ask.questions[0]
    assert window.closed.is_set() is close_anyway


def test_unreachable_page_counts_as_a_failed_save() -> None:
    window = FakeWindow(RuntimeError("no page"))
    flow, ask = _flow(window)
    window.click_close()
    _wait_for(lambda: not flow._saving)
    assert "no page" in ask.questions[0]
    assert not window.closed.is_set()


def test_busy_page_is_asked_again() -> None:
    window = FakeWindow({"status": "busy"}, {"status": "closed"})
    _, ask = _flow(window)
    window.click_close()
    assert window.closed.wait(5)
    assert ask.questions == []


def test_second_click_while_saving_can_close_now() -> None:
    window = FakeWindow()
    _, ask = _flow(window, answer=True)
    window.click_close()
    _wait_for(lambda: len(window.pending) == 1)
    assert ask.questions == []

    assert window.click_close() is False
    assert window.closed.wait(5)
    assert "still saving" in ask.questions[0]


def test_second_click_while_saving_can_keep_waiting() -> None:
    window = FakeWindow()
    flow, ask = _flow(window, answer=False)
    window.click_close()
    _wait_for(lambda: len(window.pending) == 1)
    ask.release.clear()
    window.click_close()
    _wait_for(lambda: len(ask.questions) == 1)
    window.click_close()  # already asking, so no second dialog
    ask.release.set()
    _wait_for(lambda: not flow._asking)
    assert len(ask.questions) == 1
    assert not window.closed.is_set()

    window.pending[0]({"status": "closed"})
    assert window.closed.wait(5)


# --- Startup ------------------------------------------------------------------------


@pytest.fixture
def launch_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Folders, a built UI, and a small app in place of the real one."""
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("ui", encoding="utf-8")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("RUBYQUILL_STATIC_DIR", str(static))
    # run() sets this one; registering it here restores it afterwards.
    monkeypatch.setenv("RUBYQUILL_LOG_FILE", "")
    monkeypatch.setattr(desktop, "configure_logging", lambda level, log_file: None)
    monkeypatch.setattr(desktop, "load_app", _api_app)
    return tmp_path


def _install_webview(
    monkeypatch: pytest.MonkeyPatch, *, during: Callable[[], None], chromium: bool = True
) -> dict[str, Any]:
    """Put a fake pywebview in sys.modules. ``during`` runs while it is "open"."""
    seen: dict[str, Any] = {}
    webview = ModuleType("webview")
    platforms = ModuleType("webview.platforms")
    winforms = ModuleType("webview.platforms.winforms")
    winforms.is_chromium = chromium
    platforms.winforms = winforms
    webview.settings = {"ALLOW_DOWNLOADS": False}

    def create_window(title: str, url: str, **options: Any) -> FakeWindow:
        seen.update(url=url, options=options)
        return FakeWindow({"status": "closed"})

    def start(func: Callable[[], None], **options: Any) -> None:
        seen["start"] = options
        func()
        during()

    webview.create_window = create_window
    webview.start = start
    monkeypatch.setitem(sys.modules, "webview", webview)
    monkeypatch.setitem(sys.modules, "webview.platforms", platforms)
    monkeypatch.setitem(sys.modules, "webview.platforms.winforms", winforms)
    seen["settings"] = webview.settings
    return seen


def test_main_serves_the_window_then_stops(
    launch_env: Path, monkeypatch: pytest.MonkeyPatch, errors: list[str]
) -> None:
    data = launch_env / "data" / "RubyQuill"
    ports: list[int] = []

    def during() -> None:
        state = json.loads((data / "desktop.json").read_text(encoding="utf-8"))
        ports.append(state["port"])
        connection = http.client.HTTPConnection("127.0.0.1", state["port"], timeout=5)
        connection.request("POST", "/api/desktop/show")
        assert connection.getresponse().status == 403  # window registered, no token
        connection.close()

    seen = _install_webview(monkeypatch, during=during)
    assert desktop.main() == 0
    assert desktop.main() == 0

    assert errors == []
    assert ports[0] == ports[1], "the port must be stable between launches"
    assert seen["url"] == f"http://127.0.0.1:{ports[0]}/"
    assert seen["settings"]["ALLOW_DOWNLOADS"] is True
    assert seen["start"]["private_mode"] is False
    assert seen["start"]["storage_path"] == str(data / ".webview")
    assert seen["options"]["text_select"] and seen["options"]["draggable"]
    assert seen["options"]["js_api"] is not None
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", ports[0]), timeout=1).close()


def test_main_reports_a_failed_import(
    launch_env: Path, monkeypatch: pytest.MonkeyPatch, errors: list[str]
) -> None:
    def broken() -> None:
        raise ValueError("log_level must be one of: debug")

    _install_webview(monkeypatch, during=lambda: None)
    monkeypatch.setattr(desktop, "load_app", broken)
    assert desktop.main() == 1
    assert "log_level must be one of" in errors[0]
    assert "rubyquill.log" in errors[0]
    # A failed start must not block the next one.
    lock = desktop.InstanceLock(launch_env / "data" / "RubyQuill" / "desktop.lock")
    assert lock.acquire()
    lock.release()


def test_main_reports_a_missing_ui_build(
    launch_env: Path, monkeypatch: pytest.MonkeyPatch, errors: list[str]
) -> None:
    monkeypatch.setenv("RUBYQUILL_STATIC_DIR", str(launch_env / "missing"))
    assert desktop.main() == 1
    assert "npm run build" in errors[0]


def test_main_refuses_the_internet_explorer_fallback(
    launch_env: Path, monkeypatch: pytest.MonkeyPatch, errors: list[str]
) -> None:
    _install_webview(monkeypatch, during=lambda: None, chromium=False)
    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform="win32"))
    with pytest.raises(desktop.StartupError, match="WebView2"):
        desktop.load_webview()


def test_server_that_fails_to_start_is_reported() -> None:
    app = FastAPI()

    @app.on_event("startup")
    def fail() -> None:
        raise RuntimeError("boom")

    sock = desktop.bind_socket(None)
    try:
        with pytest.raises(desktop.StartupError, match="stopped while starting"):
            desktop.ServerThread(app, sock).start(timeout=10)
    finally:
        sock.close()


def test_launcher_import_does_not_load_the_app() -> None:
    """Settings load, and may migrate the library, when app.main is imported."""
    result = subprocess.run(
        [sys.executable, "-c", "import sys, desktop; print('app.main' in sys.modules)"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "False"


def test_desktop_app_only_answers_to_local_names(tmp_path: Path) -> None:
    # In a subprocess, because load_app changes the shared app object. The
    # folders keep it away from the developer's own library.
    folders = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")
    env = {**os.environ, **{name: str(tmp_path) for name in folders}}
    script = (
        "from fastapi.testclient import TestClient; import desktop;"
        "app = desktop.load_app();"
        "print([TestClient(app, base_url=u).get('/api/health').status_code for u in"
        " ('http://127.0.0.1:24680', 'http://localhost', 'http://evil.example')])"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == "[200, 200, 400]", result.stderr


# --- Save and folder dialogs ----------------------------------------------------


class DialogWindow:
    def __init__(self, chosen: tuple[str, ...] | None) -> None:
        self.chosen = chosen
        self.calls: list[dict[str, Any]] = []

    def create_file_dialog(self, dialog_type: int, **options: Any) -> tuple[str, ...] | None:
        self.calls.append({"type": dialog_type, **options})
        return self.chosen


def _install_file_dialog_enum(monkeypatch: pytest.MonkeyPatch) -> None:
    webview = ModuleType("webview")

    class FileDialog:
        OPEN = 10
        FOLDER = 20
        SAVE = 30

    webview.FileDialog = FileDialog
    monkeypatch.setitem(sys.modules, "webview", webview)


def test_save_writes_only_the_approved_path(tmp_path: Path) -> None:
    client = TestClient(_api_app())
    target = tmp_path / "book.zip"
    other = tmp_path / "other.zip"
    desktop_api.register_window("t", lambda: None)
    desktop_api.approve_save_path(target)

    written = client.post("/api/desktop/save", content=b"backup-bytes")
    assert written.status_code == 200
    assert target.read_bytes() == b"backup-bytes"
    assert not other.exists()

    again = client.post("/api/desktop/save", content=b"nope")
    assert again.status_code == 409
    assert target.read_bytes() == b"backup-bytes"


def test_save_without_a_chosen_path_writes_nothing(tmp_path: Path) -> None:
    client = TestClient(_api_app())
    desktop_api.register_window("t", lambda: None)
    refused = client.post("/api/desktop/save", content=b"backup-bytes")
    assert refused.status_code == 409
    assert not (tmp_path / "book.zip").exists()


def test_save_needs_the_desktop_window(tmp_path: Path) -> None:
    client = TestClient(_api_app())
    desktop_api.approve_save_path(tmp_path / "book.zip")
    refused = client.post("/api/desktop/save", content=b"backup-bytes")
    assert refused.status_code == 404
    assert not (tmp_path / "book.zip").exists()


def test_cancelled_save_dialog_approves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_file_dialog_enum(monkeypatch)
    window = DialogWindow(None)
    dialogs = desktop.DesktopDialogs(tmp_path)
    dialogs.bind(window)
    desktop_api.approve_save_path(tmp_path / "stale.zip")

    assert dialogs.choose_save_path("Spike Novel.zip") is None
    assert window.calls[0]["save_filename"] == "Spike Novel.zip"
    client = TestClient(_api_app())
    desktop_api.register_window("t", lambda: None)
    refused = client.post("/api/desktop/save", content=b"backup-bytes")
    assert refused.status_code == 409
    assert not (tmp_path / "stale.zip").exists()


def test_save_dialog_remembers_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_file_dialog_enum(monkeypatch)
    chosen = tmp_path / "out" / "book.zip"
    chosen.parent.mkdir()
    window = DialogWindow((str(chosen),))
    dialogs = desktop.DesktopDialogs(tmp_path)
    dialogs.bind(window)

    assert dialogs.choose_save_path("book.zip") == str(chosen)
    assert desktop_api.take_save_path() == chosen.resolve()

    window.chosen = None
    dialogs.choose_save_path("later.zip")
    assert window.calls[1]["directory"] == str(chosen.parent)


def test_unused_folder_uses_the_title_then_a_suffix(tmp_path: Path) -> None:
    from app.fs.paths import allocate_unused_dir

    first = allocate_unused_dir(tmp_path, "My Novel")
    assert first == tmp_path / "My Novel"
    first.mkdir()
    second = allocate_unused_dir(tmp_path, "My Novel")
    assert second == tmp_path / "My Novel (2)"
    cleaned = allocate_unused_dir(tmp_path, 'Bad<>:"/\\|?* Name')
    assert cleaned == tmp_path / "Bad Name"

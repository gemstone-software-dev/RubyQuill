"""Desktop launcher: run the RubyQuill server and show its UI in a native window.

From ``backend``: ``python desktop.py`` (needs ``requirements-desktop.txt`` and a
built ``frontend/dist``).
"""

from __future__ import annotations

import http.client
import json
import logging
import os
import random
import secrets
import socket
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.app_config import app_data_dir, app_log_dir
from app.fs.atomic import atomic_write_text
from app.logging_setup import configure_logging

logger = logging.getLogger("app.desktop")

APP_TITLE = "RubyQuill"
HOST = "127.0.0.1"
LOCK_NAME = "desktop.lock"
STATE_NAME = "desktop.json"
# The leading dot keeps the project list and layout migration away from it.
WEBVIEW_DIR_NAME = ".webview"
LOG_NAME = "rubyquill.log"

# Below every OS's ephemeral range, so a saved port is rarely taken later.
PORT_RANGE = range(20000, 32000)
HANDOFF_TIMEOUT_SECONDS = 20.0
SERVER_START_TIMEOUT_SECONDS = 60.0
SERVER_STOP_TIMEOUT_SECONDS = 10.0
GRACEFUL_SHUTDOWN_SECONDS = 5

# IdeShell defines rubyquillPrepareClose only while a project is open.
PREPARE_CLOSE_JS = """
(function () {
  var prepare = window.rubyquillPrepareClose;
  if (typeof prepare !== 'function') return Promise.resolve({ status: 'closed' });
  return Promise.resolve().then(prepare).then(
    function (status) { return { status: status }; },
    function (error) {
      return { status: 'failed', message: String((error && error.message) || error) };
    }
  );
})()
"""


class StartupError(Exception):
    """A startup problem whose message is ready to show to the user."""


# --- Native dialogs -------------------------------------------------------------


def show_error(message: str) -> None:
    if sys.platform == "win32":
        import ctypes

        # OK button, error icon, bring to front.
        ctypes.windll.user32.MessageBoxW(None, message, APP_TITLE, 0x10 | 0x10000)
    elif sys.stderr is not None:
        print(message, file=sys.stderr)


def ask_yes_no(window: Any, message: str) -> bool:
    if sys.platform == "win32":
        import ctypes

        # Yes/No, warning icon, "No" preselected, bring to front.
        flags = 0x4 | 0x30 | 0x100 | 0x10000
        return ctypes.windll.user32.MessageBoxW(None, message, APP_TITLE, flags) == 6
    return bool(window.create_confirmation_dialog(APP_TITLE, message))


# --- Single instance --------------------------------------------------------------


class InstanceLock:
    """An OS file lock, which the OS drops even if the process is killed."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._fd: int | None = None

    def acquire(self) -> bool:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self._path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def release(self) -> None:
        if self._fd is not None:
            # Closing the descriptor releases the lock on every OS.
            os.close(self._fd)
            self._fd = None


def read_state(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def saved_port(state: dict[str, Any]) -> int | None:
    port = state.get("port")
    if isinstance(port, int) and not isinstance(port, bool) and 1024 <= port <= 65535:
        return port
    return None


def request_show(state: dict[str, Any]) -> bool:
    """Ask the running app to show its window. False means try again."""
    from app.api.desktop import TOKEN_HEADER

    port = saved_port(state)
    token = state.get("token")
    if port is None or not isinstance(token, str):
        return False
    if sys.platform == "win32":
        import ctypes

        # Windows lets only the foreground process hand focus to another one.
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    # http.client, unlike urllib, never goes through a configured proxy.
    connection = http.client.HTTPConnection(HOST, port, timeout=5)
    try:
        connection.request("POST", "/api/desktop/show", headers={TOKEN_HEADER: token})
        return connection.getresponse().status == 204
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        connection.close()


def acquire_or_hand_off(
    lock: InstanceLock, state_path: Path, *, timeout: float = HANDOFF_TIMEOUT_SECONDS
) -> bool:
    """True when this process should run the app, False when another one took over.

    Retries both, because the other process may still be starting or closing.
    """
    deadline = time.monotonic() + timeout
    while True:
        if lock.acquire():
            return True
        if request_show(read_state(state_path)):
            return False
        if time.monotonic() >= deadline:
            raise StartupError(
                f"{APP_TITLE} is already running but is not responding. "
                "Close it, or end it in Task Manager, and try again."
            )
        time.sleep(0.25)


# --- Server -----------------------------------------------------------------------


def _try_bind(port: int) -> socket.socket | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform != "win32":
        # Allows a quick relaunch. On Windows it would allow port hijacking.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((HOST, port))
    except OSError:
        sock.close()
        return None
    return sock


def bind_socket(preferred: int | None) -> socket.socket:
    """Bind the saved port, or pick another if it is taken.

    Theme and layout live in ``localStorage``, which is tied to the port.
    """
    if preferred is not None:
        sock = _try_bind(preferred)
        if sock is not None:
            return sock
        logger.warning(
            "Port %s is in use; theme and layout start from defaults", preferred
        )
    for port in random.sample(PORT_RANGE, 20):
        sock = _try_bind(port)
        if sock is not None:
            return sock
    sock = _try_bind(0)
    if sock is None:
        raise StartupError(f"{APP_TITLE} could not open a local network port.")
    return sock


class ServerThread:
    """uvicorn on a background thread, using a socket that is already bound."""

    def __init__(self, app: Any, sock: socket.socket) -> None:
        import uvicorn

        config = uvicorn.Config(
            app,
            log_config=None,
            proxy_headers=False,
            timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
        )
        self._server = uvicorn.Server(config)
        self._sock = sock
        self._thread = threading.Thread(target=self._run, name="server", daemon=True)

    def _run(self) -> None:
        try:
            self._server.run(sockets=[self._sock])
        except BaseException:  # uvicorn exits with SystemExit on some failures
            logger.exception("Server stopped unexpectedly")

    def start(self, timeout: float = SERVER_START_TIMEOUT_SECONDS) -> None:
        self._thread.start()
        deadline = time.monotonic() + timeout
        while not self._server.started:
            if not self._thread.is_alive():
                raise StartupError("The RubyQuill server stopped while starting.")
            if time.monotonic() >= deadline:
                self._server.should_exit = True
                raise StartupError("The RubyQuill server took too long to start.")
            time.sleep(0.05)

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(SERVER_STOP_TIMEOUT_SECONDS)
        if self._thread.is_alive():
            logger.warning("Server did not stop in time")


def configure_environment(log_file: Path) -> None:
    """Set what ``app.main`` reads while it is being imported."""
    from app.bundle import frozen_static_dir

    os.environ["RUBYQUILL_LOG_FILE"] = str(log_file)
    static = os.environ.get("RUBYQUILL_STATIC_DIR")
    if not static:
        frozen = frozen_static_dir()
        if frozen is not None:
            static = str(frozen)
        else:
            backend = Path(__file__).resolve().parent
            static = str(backend / "app" / "static")
            if not (Path(static) / "index.html").is_file():
                static = str(backend.parent / "frontend" / "dist")
        os.environ["RUBYQUILL_STATIC_DIR"] = static
    if not (Path(static).expanduser() / "index.html").is_file():
        hint = (
            "The packaged interface is missing."
            if getattr(sys, "frozen", False)
            else 'Run "npm ci" and "npm run build" in the frontend folder first.'
        )
        raise StartupError(
            f"The RubyQuill interface was not found in {static}.\n\n{hint}"
        )


def load_app() -> Any:
    """Import the server app. This can migrate the library, so it can fail."""
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    from app.main import app

    # Stops a web page from reaching the server through its own domain name.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])
    return app


# --- File and folder dialogs --------------------------------------------------------

DIALOG_PREFS = "desktop-dialogs.json"

_SAVE_FILTERS = {
    ".zip": "Zip files (*.zip)",
    ".pdf": "PDF files (*.pdf)",
    ".epub": "EPUB files (*.epub)",
    ".docx": "Word files (*.docx)",
    ".html": "HTML files (*.html)",
    ".htm": "HTML files (*.htm)",
}


def downloads_dir() -> Path:
    path = Path.home() / "Downloads"
    return path if path.is_dir() else Path.home()


def save_file_types(suggested_name: str) -> tuple[str, ...]:
    suffix = Path(suggested_name).suffix.lower()
    label = _SAVE_FILTERS.get(suffix)
    if label:
        return (label,)
    ext = suffix[1:]
    if ext.isalnum():
        return (f"{ext.upper()} files (*.{ext})",)
    return ()


class DesktopDialogs:
    """Methods the page calls through ``window.pywebview.api``."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._window: Any = None

    def bind(self, window: Any) -> None:
        self._window = window

    def choose_save_path(self, suggested_name: str) -> str | None:
        from webview import FileDialog

        from app.api.desktop import approve_save_path, clear_save_path

        clear_save_path()
        name = Path(str(suggested_name or "download")).name or "download"
        chosen = self._window.create_file_dialog(
            FileDialog.SAVE,
            directory=str(self._last_save_dir()),
            save_filename=name,
            file_types=save_file_types(name),
        )
        if not chosen:
            return None
        path = str(Path(chosen[0]).expanduser())
        approve_save_path(path)
        self._remember_save_dir(Path(path).parent)
        return path

    def choose_folder(self, start_dir: str = "") -> str | None:
        from webview import FileDialog

        start = Path(start_dir).expanduser() if start_dir else None
        if start is not None and start.is_dir():
            directory = str(start)
        elif start is not None and start.parent.is_dir():
            directory = str(start.parent)
        else:
            directory = ""
        chosen = self._window.create_file_dialog(
            FileDialog.FOLDER,
            directory=directory,
        )
        if not chosen:
            return None
        return str(Path(chosen[0]).expanduser())

    def _prefs_path(self) -> Path:
        return self._data_dir / DIALOG_PREFS

    def _last_save_dir(self) -> Path:
        saved = read_state(self._prefs_path()).get("save_dir")
        if isinstance(saved, str):
            path = Path(saved)
            if path.is_dir():
                return path
        return downloads_dir()

    def _remember_save_dir(self, folder: Path) -> None:
        try:
            atomic_write_text(
                self._prefs_path(),
                json.dumps({"save_dir": str(folder)}, indent=2),
            )
        except OSError:
            logger.warning("Could not remember the last save folder")


# --- Window -----------------------------------------------------------------------


def load_webview() -> Any:
    try:
        import webview
    except ImportError as exc:
        raise StartupError(
            "pywebview is not installed. Run "
            '"pip install -r requirements-desktop.txt" in the backend folder.'
        ) from exc
    if sys.platform == "win32":
        from webview.platforms import winforms

        # Without WebView2, pywebview falls back to Internet Explorer's engine.
        if not winforms.is_chromium:
            raise StartupError(
                "RubyQuill needs the Microsoft Edge WebView2 Runtime, which is not "
                "installed.\n\nInstall it from "
                "https://developer.microsoft.com/microsoft-edge/webview2/ "
                "and start RubyQuill again."
            )
    # pywebview adds its own stderr handler; ours already covers it.
    logging.getLogger("pywebview").handlers.clear()
    return webview


def show_window(window: Any) -> None:
    """Bring the window to the front, keeping it maximized if it was."""
    window.show()
    if sys.platform == "win32":
        import ctypes

        user32 = ctypes.windll.user32
        handle = window.native.Handle.ToInt32()
        if user32.IsIconic(handle):
            user32.ShowWindow(handle, 9)  # SW_RESTORE
        user32.SetForegroundWindow(handle)
    else:
        window.restore()


class CloseFlow:
    """Saves and closes the project before the window goes away.

    pywebview runs ``closing`` on the GUI thread, where calling the page would
    deadlock. So the handler cancels the close and a worker finishes it later.
    There is no timeout: the page may be waiting for the user to answer a prompt.
    """

    def __init__(self, window: Any, ask: Callable[[Any, str], bool] = ask_yes_no) -> None:
        self._window = window
        self._ask = ask
        self._guard = threading.Lock()
        self._saving = False
        self._asking = False
        self._allow_close = False

    def on_closing(self) -> bool:
        with self._guard:
            if self._allow_close:
                return True
            if not self._saving:
                self._saving = True
                target = self._save_then_close
            elif not self._asking:
                self._asking = True
                target = self._offer_close_now
            else:
                return False
        threading.Thread(target=target, name="close", daemon=True).start()
        return False

    def _save_then_close(self) -> None:
        try:
            status, message = self._prepare_page()
            while status == "busy":
                # The page is already closing the project from the File menu.
                time.sleep(0.2)
                status, message = self._prepare_page()
            if status == "closed":
                self._destroy()
            elif status != "cancelled":
                logger.error("Could not save before closing: %s", message)
                self._offer_close_after_failure(message)
        finally:
            with self._guard:
                self._saving = False

    def _prepare_page(self) -> tuple[str, str]:
        done = threading.Event()
        results: list[Any] = []

        def finished(result: Any) -> None:
            results.append(result)
            done.set()

        try:
            self._window.evaluate_js(PREPARE_CLOSE_JS, finished)
        except Exception as exc:
            logger.exception("Could not reach the page")
            return "failed", str(exc)
        done.wait()
        result = results[0]
        if not isinstance(result, dict):
            return "failed", f"Unexpected reply: {result!r}"
        return str(result.get("status")), str(result.get("message") or "")

    def _offer_close_after_failure(self, message: str) -> None:
        with self._guard:
            if self._asking:
                return  # The user is already deciding whether to close now.
            self._asking = True
        self._ask_and_close(
            "RubyQuill could not save your latest changes.\n\n"
            f"{message}\n\nClose anyway? Unsaved changes may be lost."
        )

    def _offer_close_now(self) -> None:
        self._ask_and_close(
            "RubyQuill is still saving.\n\n"
            "Close without waiting? Unsaved changes may be lost."
        )

    def _ask_and_close(self, question: str) -> None:
        try:
            if self._ask(self._window, question):
                logger.warning("Closing without a completed save")
                self._destroy()
        finally:
            with self._guard:
                self._asking = False

    def _destroy(self) -> None:
        with self._guard:
            if self._allow_close:
                return
            self._allow_close = True
        self._window.destroy()


def run_window(
    webview: Any, url: str, token: str, storage: Path, data_dir: Path
) -> None:
    """Show the window and block until it is closed."""
    from app.api.desktop import register_window, unregister_window

    webview.settings["ALLOW_DOWNLOADS"] = True
    dialogs = DesktopDialogs(data_dir)
    window = webview.create_window(
        APP_TITLE,
        url,
        width=1280,
        height=860,
        min_size=(800, 560),
        # pywebview turns these off by default, which breaks editing and the Binder.
        text_select=True,
        draggable=True,
        zoomable=True,
        js_api=dialogs,
    )
    dialogs.bind(window)
    window.events.closing += CloseFlow(window).on_closing

    def on_started() -> None:
        window.events.shown.wait()
        register_window(token, lambda: show_window(window))

    start_options: dict[str, Any] = {
        "private_mode": False,
        "storage_path": str(storage),
    }
    from app.bundle import icon_path

    icon = icon_path()
    if icon is not None:
        start_options["icon"] = str(icon)
    try:
        webview.start(on_started, **start_options)
    finally:
        unregister_window()


# --- Entry point --------------------------------------------------------------------


def run(data_dir: Path, log_file: Path) -> None:
    configure_logging("info", log_file)
    configure_environment(log_file)
    webview = load_webview()

    state_path = data_dir / STATE_NAME
    sock = bind_socket(saved_port(read_state(state_path)))
    port = sock.getsockname()[1]
    token = secrets.token_urlsafe(32)
    # Written before the slow import so a second launch can find this process.
    atomic_write_text(state_path, json.dumps({"port": port, "token": token}, indent=2))

    try:
        server = ServerThread(load_app(), sock)
        server.start()
        try:
            run_window(
                webview,
                f"http://{HOST}:{port}/",
                token,
                data_dir / WEBVIEW_DIR_NAME,
                data_dir,
            )
        finally:
            server.stop()
    finally:
        sock.close()


def main() -> int:
    log_file = app_log_dir() / LOG_NAME
    lock: InstanceLock | None = None
    try:
        data_dir = app_data_dir()
        lock = InstanceLock(data_dir / LOCK_NAME)
        if not acquire_or_hand_off(lock, data_dir / STATE_NAME):
            return 0
        run(data_dir, log_file)
        return 0
    except StartupError as exc:
        logger.error("%s", exc)
        show_error(str(exc))
        return 1
    except Exception as exc:
        logger.exception("RubyQuill could not start")
        show_error(f"RubyQuill could not start.\n\n{exc}\n\nDetails: {log_file}")
        return 1
    finally:
        if lock is not None:
            lock.release()


if __name__ == "__main__":
    sys.exit(main())

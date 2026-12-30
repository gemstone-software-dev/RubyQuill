"""Server logging levels and uvicorn routing."""

from __future__ import annotations

import io
import logging
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stderr
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest

from app.logging_setup import configure_logging

_NAMES = (None, "app", "uvicorn", "uvicorn.error", "uvicorn.access")


def _log_output(level: str, *, times: int = 1) -> list[str]:
    """Configure like a server start, log one of each kind, return the messages."""
    loggers = [logging.getLogger(name) for name in _NAMES]
    saved = [(log, log.level, log.handlers[:], log.propagate) for log in loggers]
    stderr = io.StringIO()
    try:
        # A server starts with a bare root logger; pytest adds handlers per test.
        logging.getLogger().handlers.clear()
        with redirect_stderr(stderr):
            # Same shape as uvicorn's default logging config.
            for name in ("uvicorn", "uvicorn.access"):
                log = logging.getLogger(name)
                log.handlers[:] = [logging.StreamHandler()]
                log.propagate = False
                log.setLevel(logging.INFO)
            for _ in range(times):
                configure_logging(level)

            assert logging.getLogger("uvicorn").handlers == []
            assert logging.getLogger("uvicorn.access").handlers == []

            logging.getLogger("app.x").debug("app debug")
            logging.getLogger("app.x").info("app info")
            logging.getLogger("app.x").warning("app warning")
            logging.getLogger("thirdparty").info("library info")
            logging.getLogger("uvicorn.error").info("server started")
            logging.getLogger("uvicorn.error").error("server error")
            logging.getLogger("uvicorn.access").info("GET /api/health")
    finally:
        for log, old_level, handlers, propagate in saved:
            log.setLevel(old_level)
            log.handlers[:] = handlers
            log.propagate = propagate
    return [line.split(": ", 1)[1] for line in stderr.getvalue().splitlines()]


def test_info_hides_requests_and_lifecycle() -> None:
    assert _log_output("info") == ["app info", "app warning", "server error"]


def test_debug_shows_requests_and_app_debug() -> None:
    assert _log_output("debug") == [
        "app debug",
        "app info",
        "app warning",
        "server started",
        "server error",
        "GET /api/health",
    ]


def test_error_hides_app_warnings() -> None:
    assert _log_output("error") == ["server error"]


def test_configure_twice_does_not_duplicate() -> None:
    assert _log_output("info", times=2) == ["app info", "app warning", "server error"]


@contextmanager
def _bare_logging() -> Iterator[None]:
    """Start from a bare root logger, then close and undo whatever a test adds.

    Not a fixture: pytest adds its own handlers after fixtures run.
    """
    loggers = [logging.getLogger(name) for name in _NAMES]
    saved = [(log, log.level, log.handlers[:], log.propagate) for log in loggers]
    logging.getLogger().handlers.clear()
    try:
        yield
    finally:
        for handler in logging.getLogger().handlers:
            if isinstance(handler, RotatingFileHandler):
                handler.close()
        for log, old_level, handlers, propagate in saved:
            log.setLevel(old_level)
            log.handlers[:] = handlers
            log.propagate = propagate


def test_log_file_and_stderr_both_written_once(tmp_path: Path) -> None:
    log_file = tmp_path / "log" / "rubyquill.log"
    stderr = io.StringIO()
    with _bare_logging(), redirect_stderr(stderr):
        # The launcher configures logging before app.main does it again.
        configure_logging("info", log_file)
        configure_logging("info", str(log_file))
        logging.getLogger("app.x").info("caf\u00e9 \u2014 saved")
        logging.getLogger("thirdparty").info("library info")

    text = log_file.read_text(encoding="utf-8")
    assert text.count("INFO app.x: caf\u00e9 \u2014 saved") == 1
    assert "library info" not in text
    assert stderr.getvalue().count("caf\u00e9") == 1


def test_log_file_without_stderr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_file = tmp_path / "rubyquill.log"
    with _bare_logging():
        monkeypatch.setattr("sys.stderr", None)
        configure_logging("info", log_file)
        logging.getLogger("app.x").warning("no console")
        kinds = [type(handler) for handler in logging.getLogger().handlers]

    assert kinds == [RotatingFileHandler]
    assert "WARNING app.x: no console" in log_file.read_text(encoding="utf-8")


def test_log_file_rotates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.logging_setup.LOG_FILE_MAX_BYTES", 200)
    with _bare_logging():
        monkeypatch.setattr("sys.stderr", None)
        configure_logging("info", tmp_path / "rubyquill.log")
        for index in range(30):
            logging.getLogger("app.x").info("line %s", index)

    names = sorted(p.name for p in tmp_path.glob("rubyquill.log*"))
    assert names == ["rubyquill.log", "rubyquill.log.1", "rubyquill.log.2", "rubyquill.log.3"]

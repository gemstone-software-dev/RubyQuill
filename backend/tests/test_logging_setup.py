"""Server logging levels and uvicorn routing."""

from __future__ import annotations

import io
import logging
from contextlib import redirect_stderr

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

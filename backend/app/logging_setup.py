"""Server logging: quiet by default, one timestamped format on stderr or in a file."""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
LOG_FILE_MAX_BYTES = 1024 * 1024
LOG_FILE_BACKUPS = 3


def configure_logging(level: str = "info", log_file: str | Path | None = None) -> None:
    """Apply ``log_level``. Runs at app import, after uvicorn sets up its own logging.

    Only the desktop launcher passes ``log_file``: Windows cannot rotate a file
    that a second process has open.
    """
    # Without a console (a windowed desktop app) sys.stderr is None.
    if sys.stderr is not None:
        # No force=True: leave handlers installed by a host (such as pytest) alone.
        logging.basicConfig(level=logging.WARNING, format=LOG_FORMAT)
    if log_file:
        _add_log_file(Path(log_file))
    logging.getLogger("app").setLevel(level.upper())

    # Route uvicorn through the root handler instead of its own two.
    for name in ("uvicorn", "uvicorn.access"):
        log = logging.getLogger(name)
        log.handlers.clear()
        log.propagate = True

    # uvicorn logs every request at INFO, so INFO is only allowed in debug.
    uvicorn_level = logging.INFO if level == "debug" else logging.WARNING
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).setLevel(uvicorn_level)


def _add_log_file(path: Path) -> None:
    root = logging.getLogger()
    target = os.path.abspath(path)
    for handler in root.handlers:
        if isinstance(handler, RotatingFileHandler) and handler.baseFilename == target:
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        target,
        maxBytes=LOG_FILE_MAX_BYTES,
        backupCount=LOG_FILE_BACKUPS,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root.addHandler(handler)

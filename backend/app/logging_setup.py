"""Server logging: quiet by default, one timestamped format on stderr."""

from __future__ import annotations

import logging

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(level: str = "info") -> None:
    """Apply ``log_level``. Runs at app import, after uvicorn sets up its own logging."""
    # No force=True: leave handlers installed by a host (such as pytest) alone.
    logging.basicConfig(level=logging.WARNING, format=LOG_FORMAT)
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

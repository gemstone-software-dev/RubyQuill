"""RubyQuill FastAPI application entrypoint."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import (
    annotations,
    assets,
    compile_routes,
    config_routes,
    desktop,
    fonts_routes,
    lore,
    preferences,
    projects,
    rights,
    scenes,
    session_routes,
    spellcheck,
    ws,
)
from app.compile.hub import set_event_loop
from app.config import get_settings
from app.logging_setup import configure_logging

logger = logging.getLogger(__name__)


def _resolve_static_dir() -> Path | None:
    raw = os.environ.get("RUBYQUILL_STATIC_DIR")
    path = Path(raw).expanduser() if raw else Path(__file__).resolve().parent / "static"
    if path.is_dir() and (path / "index.html").is_file():
        return path
    return None


def _resolve_help_dir(static_dir: Path | None) -> Path | None:
    """User manual HTML (Sphinx). Env, then SPA static/help, then repo docs/_build."""
    raw = os.environ.get("RUBYQUILL_HELP_DIR")
    if raw:
        path = Path(raw).expanduser()
        if path.is_dir() and (path / "index.html").is_file():
            return path
    if static_dir is not None:
        bundled = static_dir / "help"
        if bundled.is_dir() and (bundled / "index.html").is_file():
            return bundled
    # backend/app/main.py → repo root / docs/_build/html (local Vite + API)
    repo_build = Path(__file__).resolve().parents[2] / "docs" / "_build" / "html"
    if repo_build.is_dir() and (repo_build / "index.html").is_file():
        return repo_build
    return None


settings = get_settings()
configure_logging(settings.log_level, os.environ.get("RUBYQUILL_LOG_FILE"))
logger.info("RubyQuill %s starting (log_level=%s)", __version__, settings.log_level)

app = FastAPI(
    title="RubyQuill",
    description="Local filesystem-first story IDE backend",
    version=__version__,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(config_routes.router)
app.include_router(preferences.router)
app.include_router(session_routes.router)
app.include_router(projects.router)
app.include_router(assets.router)
app.include_router(rights.router)
app.include_router(fonts_routes.router)
app.include_router(scenes.router)
app.include_router(annotations.router)
app.include_router(lore.router)
app.include_router(spellcheck.router)
app.include_router(compile_routes.router)
app.include_router(ws.router)
app.include_router(desktop.router)


@app.on_event("startup")
async def _capture_loop() -> None:
    import asyncio

    set_event_loop(asyncio.get_running_loop())


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/me")
def me() -> dict[str, object]:
    from app.auth import get_current_user

    return {"user": get_current_user()}


# Help before SPA so /help works in API-only and Vite-proxy local dev.
_static_dir = _resolve_static_dir()
_help_dir = _resolve_help_dir(_static_dir)
if _help_dir is not None:
    app.mount(
        "/help",
        StaticFiles(directory=str(_help_dir), html=True),
        name="help",
    )

# Mount SPA last so /api, /ws, and /help keep precedence. Absent in pure-API dev.
if _static_dir is not None:
    app.mount(
        "/",
        StaticFiles(directory=str(_static_dir), html=True),
        name="spa",
    )

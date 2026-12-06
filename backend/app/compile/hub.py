"""In-process compile progress fan-out for WebSocket clients."""

from __future__ import annotations

import asyncio
from typing import Any, Callable

Listener = Callable[[dict[str, Any]], None]

_listeners: dict[str, list[Listener]] = {}
_loop: asyncio.AbstractEventLoop | None = None


def set_event_loop(loop: asyncio.AbstractEventLoop | None) -> None:
    global _loop
    _loop = loop


def subscribe(project_slug: str, listener: Listener) -> None:
    _listeners.setdefault(project_slug, []).append(listener)


def unsubscribe(project_slug: str, listener: Listener) -> None:
    bucket = _listeners.get(project_slug)
    if not bucket:
        return
    try:
        bucket.remove(listener)
    except ValueError:
        pass
    if not bucket:
        _listeners.pop(project_slug, None)


def publish(project_slug: str, payload: dict[str, Any]) -> None:
    """Notify listeners; schedule coroutine-safe callbacks on the app loop when set."""
    listeners = list(_listeners.get(project_slug) or [])
    for listener in listeners:
        try:
            listener(payload)
        except Exception:
            continue


def publish_threadsafe(project_slug: str, payload: dict[str, Any]) -> None:
    loop = _loop
    if loop is not None and loop.is_running():
        loop.call_soon_threadsafe(publish, project_slug, payload)
    else:
        publish(project_slug, payload)

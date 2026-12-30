"""WebSocket connections are limited to pages that RubyQuill served."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.main import app


def _connect(slug: str, headers: dict[str, str]) -> str:
    """Connect, send bad messages, and return the type of the last reply.

    More than one, because the socket used to drop after its first reply.
    """
    client = TestClient(app)
    with client.websocket_connect(f"/ws/projects/{slug}", headers=headers) as ws:
        for _ in range(3):
            ws.send_text("not json")
            reply = ws.receive_json()
        return reply["type"]


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"host": "127.0.0.1:24680", "origin": "http://127.0.0.1:24680"},
        {"host": "Books.Example", "origin": "https://books.example"},
        {"host": "books.example:443", "origin": "https://books.example"},
        # Vite dev server: the page origin is in cors_origins.
        {"host": "127.0.0.1:8000", "origin": "http://localhost:5173"},
        # Reverse proxy that rewrites Host.
        {
            "host": "127.0.0.1:8000",
            "x-forwarded-host": "books.example, inner.proxy",
            "origin": "https://books.example",
        },
    ],
    ids=["no-origin", "same-host", "case", "default-port", "vite", "proxy"],
)
def test_allowed(project: dict, settings: Settings, headers: dict[str, str]) -> None:
    assert _connect(project["slug"], headers) == "error"


@pytest.mark.parametrize(
    "headers",
    [
        {"host": "127.0.0.1:8000", "origin": "https://evil.example"},
        {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:9999"},
        {"host": "127.0.0.1:8000", "origin": "null"},
        {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000.evil.example"},
    ],
    ids=["other-site", "other-port", "opaque", "lookalike"],
)
def test_rejected(project: dict, settings: Settings, headers: dict[str, str]) -> None:
    with pytest.raises(WebSocketDisconnect) as excinfo:
        _connect(project["slug"], headers)
    assert excinfo.value.code == 1008

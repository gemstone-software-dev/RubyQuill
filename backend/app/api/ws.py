"""WebSocket endpoints for lock heartbeats and WAL step streaming."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.auth import get_current_user
from app.compile.hub import subscribe, unsubscribe
from app.config import get_settings
from app.fs.lock import LockService
from app.fs.paths import normalize_api_slug
from app.fs.scenes import SceneService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])


def origin_allowed(websocket: WebSocket) -> bool:
    """Whether the page that opened this socket was served by RubyQuill.

    CORS does not cover WebSockets, so without this check any website open in
    the user's browser could connect. Clients that are not browsers send no Origin.
    """
    origin = websocket.headers.get("origin")
    if origin is None:
        return True
    origin = origin.lower()
    if origin in {allowed.lower() for allowed in get_settings().cors_origins}:
        return True
    parts = urlsplit(origin)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return False
    default_port = ":443" if parts.scheme == "https" else ":80"
    page_host = parts.netloc.removesuffix(default_port)
    # Browsers do not let a page set X-Forwarded-Host, so only a proxy sends it.
    forwarded = websocket.headers.get("x-forwarded-host", "").split(",")[0]
    return any(
        page_host == host.strip().lower().removesuffix(default_port)
        for host in (websocket.headers.get("host", ""), forwarded)
        if host.strip()
    )


@router.websocket("/ws/projects/{slug}")
async def project_socket(websocket: WebSocket, slug: str) -> None:
    """Protocol (JSON messages):

    Client -> Server:
      {"type": "hello", "session_id": "...", "tab_id": "..."}
      {"type": "heartbeat", "session_id": "...", "tab_id": "...", "active": true,
       "lock_id": "..."}
      {"type": "wal_steps", "scene_id": "...", "steps": [...], "parent_checkpoint": "...",
       "lock_id": "..."}
      {"type": "checkpoint", "scene_id": "...", "body_html": "...", "title": "...",
       "lock_id": "..."}

    Server -> Client:
      {"type": "hello_ack", ...}
      {"type": "heartbeat_ack", ...}
      {"type": "wal_ack", ...}
      {"type": "checkpoint_ack", ...}
      {"type": "lock_requested", "request": {...}, "lock": {...}}
      {"type": "compile_progress", ...}
      {"type": "error", "message": "..."}
      {"type": "lock_lost", ...}
    """
    if not origin_allowed(websocket):
        logger.warning(
            "Rejected WebSocket from origin %s", websocket.headers.get("origin")
        )
        await websocket.close(code=1008)
        return
    await websocket.accept()
    user = get_current_user()
    locks = LockService()
    scenes = SceneService()
    caller_tab_id: Optional[str] = None
    caller_lock_id: Optional[str] = None
    last_notified_req: Optional[str] = None

    try:
        project_slug = normalize_api_slug(slug)
    except ValueError as exc:
        await _send(websocket, {"type": "error", "message": str(exc)})
        await websocket.close()
        return

    outbound: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    def _on_compile(payload: dict[str, Any]) -> None:
        outbound.put_nowait(payload)

    subscribe(project_slug, _on_compile)

    async def _poll_lock_side_effects() -> None:
        nonlocal last_notified_req, caller_lock_id
        while True:
            await asyncio.sleep(5)
            try:
                # Fencing check for holder
                if caller_lock_id and locks.is_shared(project_slug):
                    fence = locks.check_fence(project_slug, caller_lock_id)
                    if not fence.ok:
                        locks.quarantine_wal_on_lock_loss(project_slug)
                        await outbound.put(
                            {
                                "type": "lock_lost",
                                "mode": "read_only",
                                "message": fence.message,
                                "lock": fence.lock.to_dict() if fence.lock else None,
                            }
                        )
                        caller_lock_id = None

                # Notify holder of outstanding request
                req = locks.read_request(project_slug)
                lock = locks.read(project_slug)
                if (
                    req
                    and lock
                    and caller_tab_id
                    and lock.tab_id == caller_tab_id
                    and req.req_id != last_notified_req
                ):
                    last_notified_req = req.req_id
                    await outbound.put(
                        {
                            "type": "lock_requested",
                            "request": req.to_dict(),
                            "lock": lock.to_dict(),
                        }
                    )

                # Idle auto-yield deadline
                auto_req = locks.maybe_auto_yield_deadline(project_slug)
                if (
                    auto_req
                    and lock
                    and caller_tab_id
                    and lock.tab_id == caller_tab_id
                ):
                    await outbound.put(
                        {
                            "type": "lock_requested",
                            "request": locks.read_request(project_slug).to_dict()
                            if locks.read_request(project_slug)
                            else {"req_id": auto_req},
                            "lock": lock.to_dict(),
                            "auto_yield_due": True,
                        }
                    )
            except Exception:
                continue

    async def _reader() -> None:
        nonlocal caller_tab_id, caller_lock_id
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await outbound.put({"type": "error", "message": "Invalid JSON"})
                continue
            mtype = msg.get("type")
            try:
                if mtype == "hello":
                    sid = msg.get("session_id")
                    tid = msg.get("tab_id")
                    caller_tab_id = tid
                    existing = locks.read(project_slug)
                    if existing is not None and tid and existing.tab_id == tid:
                        result = locks.open_project(
                            user["id"],
                            project_slug,
                            session_id=sid,
                            tab_id=tid,
                            machine_name=user.get("machine", ""),
                        )
                        caller_lock_id = result.lock.lock_id
                        await outbound.put(
                            {
                                "type": "hello_ack",
                                "mode": result.mode,
                                "owned_by_caller": result.owned_by_caller,
                                "message": result.message,
                                "lock": result.lock.to_dict(),
                                "caller_session_id": result.caller_session_id,
                                "caller_tab_id": result.caller_tab_id,
                            }
                        )
                    else:
                        caller_lock_id = None
                        await outbound.put(
                            {
                                "type": "hello_ack",
                                "mode": "read_only"
                                if existing is not None
                                else "read_write",
                                "owned_by_caller": False,
                                "message": "Hello acknowledged without lock refresh",
                                "lock": existing.to_dict() if existing else None,
                                "caller_session_id": sid,
                                "caller_tab_id": tid,
                            }
                        )
                elif mtype == "heartbeat":
                    try:
                        lock = locks.heartbeat(
                            project_slug,
                            msg["session_id"],
                            tab_id=msg.get("tab_id"),
                            active=bool(msg.get("active", True)),
                        )
                        if msg.get("lock_id"):
                            caller_lock_id = msg.get("lock_id")
                            fence = locks.check_fence(project_slug, caller_lock_id)
                            if not fence.ok:
                                locks.quarantine_wal_on_lock_loss(project_slug)
                                await outbound.put(
                                    {
                                        "type": "lock_lost",
                                        "mode": "read_only",
                                        "message": fence.message,
                                        "lock": fence.lock.to_dict()
                                        if fence.lock
                                        else None,
                                    }
                                )
                                continue
                        await outbound.put(
                            {"type": "heartbeat_ack", "lock": lock.to_dict()}
                        )
                    except PermissionError as exc:
                        holder = locks.read(project_slug)
                        await outbound.put(
                            {
                                "type": "lock_lost",
                                "message": str(exc),
                                "lock": holder.to_dict() if holder else None,
                            }
                        )
                elif mtype == "wal_steps":
                    if not msg.get("scene_id"):
                        raise ValueError("scene_id required")
                    lid = msg.get("lock_id") or caller_lock_id
                    fence = locks.check_fence(project_slug, lid)
                    if not fence.ok:
                        locks.quarantine_wal_on_lock_loss(project_slug)
                        await outbound.put(
                            {
                                "type": "lock_lost",
                                "mode": "read_only",
                                "message": fence.message,
                                "lock": fence.lock.to_dict() if fence.lock else None,
                            }
                        )
                        continue
                    entry = scenes.append_steps(
                        user["id"],
                        project_slug,
                        msg["scene_id"],
                        steps=msg.get("steps") or [],
                        parent_checkpoint=msg.get("parent_checkpoint"),
                    )
                    await outbound.put({"type": "wal_ack", "entry": entry})
                elif mtype == "checkpoint":
                    if not msg.get("scene_id"):
                        raise ValueError("scene_id required")
                    lid = msg.get("lock_id") or caller_lock_id
                    fence = locks.check_fence(project_slug, lid)
                    if not fence.ok:
                        locks.quarantine_wal_on_lock_loss(project_slug)
                        await outbound.put(
                            {
                                "type": "lock_lost",
                                "mode": "read_only",
                                "message": fence.message,
                                "lock": fence.lock.to_dict() if fence.lock else None,
                            }
                        )
                        continue
                    result = scenes.checkpoint(
                        user["id"],
                        project_slug,
                        msg["scene_id"],
                        body_html=msg.get("body_html", ""),
                        title=msg.get("title"),
                        git_commit=bool(msg.get("git_commit", False)),
                        summary=msg.get("summary", "ws checkpoint"),
                    )
                    await outbound.put({"type": "checkpoint_ack", "result": result})
                elif mtype == "chapter_wal_steps":
                    if not msg.get("chapter_id"):
                        raise ValueError("chapter_id required")
                    lid = msg.get("lock_id") or caller_lock_id
                    fence = locks.check_fence(project_slug, lid)
                    if not fence.ok:
                        locks.quarantine_wal_on_lock_loss(project_slug)
                        await outbound.put(
                            {
                                "type": "lock_lost",
                                "mode": "read_only",
                                "message": fence.message,
                                "lock": fence.lock.to_dict() if fence.lock else None,
                            }
                        )
                        continue
                    from app.fs.chapter_edit import append_chapter_steps

                    entry = append_chapter_steps(
                        project_slug,
                        msg["chapter_id"],
                        steps=msg.get("steps") or [],
                    )
                    await outbound.put({"type": "wal_ack", "entry": entry})
                elif mtype == "chapter_checkpoint":
                    if not msg.get("chapter_id"):
                        raise ValueError("chapter_id required")
                    lid = msg.get("lock_id") or caller_lock_id
                    fence = locks.check_fence(project_slug, lid)
                    if not fence.ok:
                        locks.quarantine_wal_on_lock_loss(project_slug)
                        await outbound.put(
                            {
                                "type": "lock_lost",
                                "mode": "read_only",
                                "message": fence.message,
                                "lock": fence.lock.to_dict() if fence.lock else None,
                            }
                        )
                        continue
                    from app.fs.chapter_edit import checkpoint_chapter_edit

                    result = checkpoint_chapter_edit(
                        project_slug,
                        msg["chapter_id"],
                        body_html=msg.get("body_html", ""),
                    )
                    await outbound.put({"type": "checkpoint_ack", "result": result})
                else:
                    await outbound.put(
                        {"type": "error", "message": f"Unknown type: {mtype}"}
                    )
            except (PermissionError, FileNotFoundError, KeyError, ValueError) as exc:
                await outbound.put({"type": "error", "message": str(exc)})

    reader_task = asyncio.create_task(_reader())
    poll_task = asyncio.create_task(_poll_lock_side_effects())
    try:
        while True:
            get_task = asyncio.create_task(outbound.get())
            done, _ = await asyncio.wait(
                {reader_task, get_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            # The reader keeps running: it serves the whole connection.
            if reader_task in done:
                get_task.cancel()
                exc = reader_task.exception()
                if isinstance(exc, WebSocketDisconnect):
                    return
                if exc:
                    raise exc
                return
            payload = get_task.result()
            await _send(websocket, payload)
    except WebSocketDisconnect:
        return
    finally:
        unsubscribe(project_slug, _on_compile)
        poll_task.cancel()
        reader_task.cancel()
        try:
            await reader_task
        except (asyncio.CancelledError, WebSocketDisconnect):
            pass
        try:
            await poll_task
        except asyncio.CancelledError:
            pass


async def _send(websocket: WebSocket, payload: dict[str, Any]) -> None:
    await websocket.send_text(json.dumps(payload))

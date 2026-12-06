"""Project edit lock (`.rq.lock`) — exclusive per browser tab; shared negotiation."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.paths import is_project_shared, resolve_project, wal_dir
from app.uuid7 import uuid7_str


@dataclass
class LockInfo:
    user_id: str
    session_id: str
    tab_id: str
    acquired_at: str
    heartbeat_at: str
    lock_id: str = ""
    machine_name: str = ""
    yielded_to_req_id: Optional[str] = None
    denied_req_id: Optional[str] = None
    yield_git_sha: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        # Omit null optional fields for cleaner JSON
        return {k: v for k, v in data.items() if v is not None or k in (
            "yielded_to_req_id",
            "denied_req_id",
            "yield_git_sha",
        )}


@dataclass
class LockRequestInfo:
    req_id: str
    requester_user: str
    requester_machine: str
    requester_session_id: str
    requester_tab_id: str
    requested_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LockResult:
    mode: Literal["read_write", "read_only"]
    lock: LockInfo
    owned_by_caller: bool
    message: str
    caller_session_id: str
    caller_tab_id: str


@dataclass
class ForceAcquireResult:
    lock: LockInfo
    previous: Optional[LockInfo]


@dataclass
class FenceCheck:
    ok: bool
    lock: Optional[LockInfo] = None
    message: str = ""


class LockService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        # In-memory: last disk heartbeat + activity for shared throttling
        self._last_disk_heartbeat: dict[str, float] = {}
        self._user_active: dict[str, bool] = {}
        self._pending_auto_yield: dict[str, dict[str, Any]] = {}

    def lock_path(self, project_slug: str) -> Path:
        return resolve_project(project_slug, self.settings) / ".rq.lock"

    def request_path(self, project_slug: str) -> Path:
        return resolve_project(project_slug, self.settings) / ".rq.lock.req"

    def is_shared(self, project_slug: str) -> bool:
        return is_project_shared(project_slug, self.settings)

    def read(self, project_slug: str) -> Optional[LockInfo]:
        path = self.lock_path(project_slug)
        if not path.is_file():
            return None
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return LockInfo(
            user_id=data["user_id"],
            session_id=data["session_id"],
            tab_id=data.get("tab_id") or data["session_id"],
            acquired_at=data["acquired_at"],
            heartbeat_at=data["heartbeat_at"],
            lock_id=data.get("lock_id") or "",
            machine_name=data.get("machine_name") or "",
            yielded_to_req_id=data.get("yielded_to_req_id"),
            denied_req_id=data.get("denied_req_id"),
            yield_git_sha=data.get("yield_git_sha"),
        )

    def read_request(self, project_slug: str) -> Optional[LockRequestInfo]:
        path = self.request_path(project_slug)
        if not path.is_file():
            return None
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return LockRequestInfo(
            req_id=data["req_id"],
            requester_user=data["requester_user"],
            requester_machine=data.get("requester_machine") or "",
            requester_session_id=data["requester_session_id"],
            requester_tab_id=data["requester_tab_id"],
            requested_at=data["requested_at"],
        )

    def _new_lock(
        self,
        user_id: str,
        session_id: str,
        tab_id: str,
        *,
        machine_name: str = "",
        now: str | None = None,
    ) -> LockInfo:
        ts = now or _now_iso()
        return LockInfo(
            user_id=user_id,
            session_id=session_id,
            tab_id=tab_id,
            acquired_at=ts,
            heartbeat_at=ts,
            lock_id=uuid7_str(),
            machine_name=machine_name or self.settings.machine_name,
            yielded_to_req_id=None,
            denied_req_id=None,
            yield_git_sha=None,
        )

    def open_project(
        self,
        user_id: str,
        project_slug: str,
        session_id: Optional[str] = None,
        tab_id: Optional[str] = None,
        *,
        machine_name: str = "",
    ) -> LockResult:
        """Acquire lock if free/stale/same tab; otherwise return read-only."""
        existing = self.read(project_slug)
        now = _now_iso()
        sid = session_id or uuid7_str()
        tid = tab_id or uuid7_str()
        machine = machine_name or self.settings.machine_name

        if existing is None or self._is_stale(existing):
            lock = self._new_lock(
                user_id, sid, tid, machine_name=machine, now=now
            )
            self._write(project_slug, lock)
            self._clear_request(project_slug)
            return LockResult(
                mode="read_write",
                lock=lock,
                owned_by_caller=True,
                message="Lock acquired",
                caller_session_id=sid,
                caller_tab_id=tid,
            )

        if existing.tab_id == tid:
            existing.heartbeat_at = now
            existing.session_id = sid
            if not existing.lock_id:
                existing.lock_id = uuid7_str()
            if machine and not existing.machine_name:
                existing.machine_name = machine
            self._write(project_slug, existing)
            return LockResult(
                mode="read_write",
                lock=existing,
                owned_by_caller=True,
                message="Existing tab session resumed",
                caller_session_id=sid,
                caller_tab_id=tid,
            )

        return LockResult(
            mode="read_only",
            lock=existing,
            owned_by_caller=False,
            message="Project locked by another tab",
            caller_session_id=sid,
            caller_tab_id=tid,
        )

    def heartbeat(
        self,
        project_slug: str,
        session_id: str,
        tab_id: Optional[str] = None,
        *,
        active: bool = True,
    ) -> LockInfo:
        existing = self.read(project_slug)
        if existing is None:
            raise PermissionError("Cannot heartbeat: session does not hold the lock")
        if tab_id:
            if existing.tab_id != tab_id:
                raise PermissionError(
                    "Cannot heartbeat: tab does not hold the lock"
                )
        elif existing.session_id != session_id and existing.tab_id != session_id:
            raise PermissionError("Cannot heartbeat: session does not hold the lock")

        # Fencing: if lock_id changed out from under us, treat as lost
        # (caller compares via WS loop)

        self._user_active[project_slug] = bool(active)
        if session_id:
            existing.session_id = session_id

        shared = self.is_shared(project_slug)
        now_ts = datetime.now(timezone.utc).timestamp()
        should_write = True
        if shared:
            if not active:
                should_write = False
            else:
                last = self._last_disk_heartbeat.get(project_slug, 0.0)
                if now_ts - last < self.settings.lock_heartbeat_disk_seconds:
                    should_write = False

        if should_write:
            existing.heartbeat_at = _now_iso()
            self._write(project_slug, existing)
            self._last_disk_heartbeat[project_slug] = now_ts

        return existing

    def check_fence(
        self, project_slug: str, active_lock_id: str | None
    ) -> FenceCheck:
        """Verify on-disk lock_id still matches the writer's active lock_id."""
        if not self.is_shared(project_slug):
            return FenceCheck(ok=True, lock=self.read(project_slug))
        if not active_lock_id:
            return FenceCheck(ok=False, message="Missing lock_id for shared project")
        existing = self.read(project_slug)
        if existing is None:
            return FenceCheck(ok=False, message="Lock missing on disk")
        if existing.lock_id != active_lock_id:
            return FenceCheck(
                ok=False,
                lock=existing,
                message="Lock lost: fencing token mismatch",
            )
        return FenceCheck(ok=True, lock=existing)

    def quarantine_wal_on_lock_loss(
        self, project_slug: str, *, scene_hint: str | None = None
    ) -> list[str]:
        """Move local WAL files into content ``_trash`` recovery HTML stubs.

        Returns paths of quarantine files written.
        """
        from app.fs.paths import project_content_dir

        wal = wal_dir(project_slug, self.settings)
        content = project_content_dir(project_slug, self.settings)
        trash = content / "_trash"
        trash.mkdir(parents=True, exist_ok=True)
        written: list[str] = []
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        if not wal.is_dir():
            return written
        for path in sorted(wal.glob("*.ndjson")):
            if path.name == "ops.ndjson":
                # Abort incomplete ops by clearing ops wal
                path.unlink(missing_ok=True)
                continue
            scene_id = path.stem
            dest = trash / f"unsynced_recovery_{scene_id}_{stamp}.html"
            try:
                raw = path.read_text(encoding="utf-8")
            except OSError:
                continue
            body = (
                f"<!-- rq:unsynced-recovery scene={scene_id} at={stamp} -->\n"
                f"<pre>{_escape_html(raw)}</pre>\n"
            )
            atomic_write_text(dest, body)
            path.unlink(missing_ok=True)
            written.append(str(dest))
        return written

    def force_acquire(
        self,
        user_id: str,
        project_slug: str,
        session_id: Optional[str] = None,
        tab_id: Optional[str] = None,
        *,
        machine_name: str = "",
        confirmed: bool = True,
    ) -> ForceAcquireResult:
        if self.is_shared(project_slug) and not confirmed:
            raise PermissionError(
                "Force acquire on a shared project requires explicit confirmation"
            )
        previous = self.read(project_slug)
        lock = self._new_lock(
            user_id,
            session_id or uuid7_str(),
            tab_id or uuid7_str(),
            machine_name=machine_name or self.settings.machine_name,
        )
        self._write(project_slug, lock)
        self._clear_request(project_slug)
        self._pending_auto_yield.pop(project_slug, None)
        return ForceAcquireResult(lock=lock, previous=previous)

    def release(
        self,
        project_slug: str,
        session_id: str,
        tab_id: Optional[str] = None,
    ) -> bool:
        existing = self.read(project_slug)
        if existing is None:
            return True
        if tab_id:
            if existing.tab_id != tab_id:
                return False
        elif existing.session_id != session_id and existing.tab_id != session_id:
            return False
        path = self.lock_path(project_slug)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        self._clear_request(project_slug)
        self._pending_auto_yield.pop(project_slug, None)
        return True

    # --- Shared negotiation -------------------------------------------------

    def create_request(
        self,
        project_slug: str,
        *,
        requester_user: str,
        requester_machine: str,
        requester_session_id: str,
        requester_tab_id: str,
    ) -> LockRequestInfo:
        if not self.is_shared(project_slug):
            raise ValueError("Lock request requires shared=true and a custom path")
        existing = self.read(project_slug)
        if existing is None or self._is_stale(existing):
            raise ValueError("No active lock to request; acquire directly")
        if existing.tab_id == requester_tab_id:
            raise ValueError("Caller already holds the lock")

        req = LockRequestInfo(
            req_id=uuid7_str(),
            requester_user=requester_user,
            requester_machine=requester_machine,
            requester_session_id=requester_session_id,
            requester_tab_id=requester_tab_id,
            requested_at=_now_iso(),
        )
        # Replace any outstanding request
        atomic_write_text(
            self.request_path(project_slug),
            json.dumps(req.to_dict(), indent=2, ensure_ascii=False) + "\n",
        )
        # Clear prior yield/deny markers so status is pending
        if existing.yielded_to_req_id or existing.denied_req_id:
            existing.yielded_to_req_id = None
            existing.denied_req_id = None
            existing.yield_git_sha = None
            self._write(project_slug, existing)

        self._pending_auto_yield[project_slug] = {
            "req_id": req.req_id,
            "deadline": datetime.now(timezone.utc).timestamp()
            + self.settings.lock_request_timeout_seconds,
        }
        return req

    def request_status(
        self, project_slug: str, req_id: str
    ) -> dict[str, Any]:
        """Return pending | yielded | denied | timed_out (+ lock when yielded)."""
        lock = self.read(project_slug)
        req = self.read_request(project_slug)

        if lock and lock.yielded_to_req_id == req_id:
            return {
                "status": "yielded",
                "req_id": req_id,
                "lock": lock.to_dict(),
                "yield_git_sha": lock.yield_git_sha,
            }
        if lock and lock.denied_req_id == req_id:
            return {"status": "denied", "req_id": req_id, "lock": lock.to_dict()}

        if req is None or req.req_id != req_id:
            # Request gone without yield/deny — likely timed out / cleared
            age_ok = False
            if lock and lock.acquired_at:
                age_ok = True
            return {
                "status": "timed_out" if age_ok else "pending",
                "req_id": req_id,
                "lock": lock.to_dict() if lock else None,
            }

        # Still pending — check sync wait for timed_out suggestion
        requested = datetime.fromisoformat(req.requested_at)
        if requested.tzinfo is None:
            requested = requested.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - requested).total_seconds()
        if age > self.settings.lock_sync_wait_seconds:
            return {
                "status": "timed_out",
                "req_id": req_id,
                "lock": lock.to_dict() if lock else None,
                "request": req.to_dict(),
            }
        return {
            "status": "pending",
            "req_id": req_id,
            "lock": lock.to_dict() if lock else None,
            "request": req.to_dict(),
        }

    def respond(
        self,
        project_slug: str,
        *,
        req_id: str,
        action: Literal["yield", "deny"],
        holder_tab_id: str,
        yield_git_sha: str | None = None,
    ) -> LockInfo:
        existing = self.read(project_slug)
        if existing is None:
            raise PermissionError("No lock to respond with")
        if existing.tab_id != holder_tab_id:
            raise PermissionError("Only the lock holder can respond")
        req = self.read_request(project_slug)
        if req is None or req.req_id != req_id:
            raise ValueError("No matching lock request")

        if action == "deny":
            existing.denied_req_id = req_id
            existing.yielded_to_req_id = None
            existing.yield_git_sha = None
            self._write(project_slug, existing)
            self._pending_auto_yield.pop(project_slug, None)
            return existing

        existing.yielded_to_req_id = req_id
        existing.denied_req_id = None
        existing.yield_git_sha = yield_git_sha
        self._write(project_slug, existing)
        self._pending_auto_yield.pop(project_slug, None)
        return existing

    def complete_yield_acquire(
        self,
        project_slug: str,
        *,
        req_id: str,
        user_id: str,
        session_id: str,
        tab_id: str,
        machine_name: str = "",
        expected_git_sha: str | None = None,
    ) -> LockInfo:
        """Requester takes the lock after observing a yield (+ optional git sha)."""
        lock = self.read(project_slug)
        if lock is None or lock.yielded_to_req_id != req_id:
            raise PermissionError("Lock was not yielded to this request")
        if expected_git_sha and lock.yield_git_sha and lock.yield_git_sha != expected_git_sha:
            raise PermissionError("Yield git sha mismatch; wait for cloud sync")

        new_lock = self._new_lock(
            user_id,
            session_id,
            tab_id,
            machine_name=machine_name or self.settings.machine_name,
        )
        self._write(project_slug, new_lock)
        self._clear_request(project_slug)
        return new_lock

    def maybe_auto_yield_deadline(self, project_slug: str) -> Optional[str]:
        """If idle past deadline, return req_id that should auto-yield; else None."""
        pending = self._pending_auto_yield.get(project_slug)
        if not pending:
            return None
        if self._user_active.get(project_slug):
            # Reset deadline while user is active
            pending["deadline"] = (
                datetime.now(timezone.utc).timestamp()
                + self.settings.lock_request_timeout_seconds
            )
            return None
        if datetime.now(timezone.utc).timestamp() >= pending["deadline"]:
            return str(pending["req_id"])
        return None

    def _is_stale(self, lock: LockInfo) -> bool:
        try:
            hb = datetime.fromisoformat(lock.heartbeat_at)
        except ValueError:
            return True
        if hb.tzinfo is None:
            hb = hb.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - hb).total_seconds()
        return age > self.settings.lock_stale_seconds

    def _write(self, project_slug: str, lock: LockInfo) -> None:
        path = self.lock_path(project_slug)
        atomic_write_text(
            path,
            json.dumps(lock.to_dict(), indent=2, ensure_ascii=False) + "\n",
        )

    def _clear_request(self, project_slug: str) -> None:
        path = self.request_path(project_slug)
        path.unlink(missing_ok=True)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )

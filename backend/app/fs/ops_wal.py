"""Project-level ops WAL: thin intent/confirm journal for structural mutations."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar

from app.auth import get_current_user
from app.config import Settings, get_settings
from app.fs.paths import wal_dir
from app.uuid7 import uuid7_str

T = TypeVar("T")

OPS_WAL_NAME = "ops.ndjson"


def ops_wal_path(project_slug: str, *, settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    return wal_dir(project_slug, settings) / OPS_WAL_NAME


def _append_entry(
    project_slug: str,
    entry: dict[str, Any],
    *,
    settings: Settings | None = None,
) -> None:
    path = ops_wal_path(project_slug, settings=settings)
    line = json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")
        fh.flush()
        try:
            os.fsync(fh.fileno())
        except OSError:
            pass


def append_intent(
    project_slug: str,
    *,
    op_id: str,
    op: str,
    args: dict[str, Any],
    user_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    entry = {
        "ts": int(time.time()),
        "user_id": user_id or get_current_user()["id"],
        "op_id": op_id,
        "type": "intent",
        "op": op,
        "args": args,
    }
    _append_entry(project_slug, entry, settings=settings)
    return entry


def append_confirm(
    project_slug: str,
    *,
    op_id: str,
    user_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    entry = {
        "ts": int(time.time()),
        "user_id": user_id or get_current_user()["id"],
        "op_id": op_id,
        "type": "confirm",
    }
    _append_entry(project_slug, entry, settings=settings)
    return entry


def append_abort(
    project_slug: str,
    *,
    op_id: str,
    reason: str | None = None,
    user_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "ts": int(time.time()),
        "user_id": user_id or get_current_user()["id"],
        "op_id": op_id,
        "type": "abort",
    }
    if reason:
        entry["reason"] = reason
    _append_entry(project_slug, entry, settings=settings)
    return entry


def read_ops_entries(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    path = ops_wal_path(project_slug, settings=settings)
    if not path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def list_incomplete_intents(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Return intent entries whose op_id has no later confirm/abort."""
    entries = read_ops_entries(project_slug, settings=settings)
    closed: set[str] = set()
    intents: dict[str, dict[str, Any]] = {}
    for entry in entries:
        op_id = entry.get("op_id")
        if not op_id:
            continue
        etype = entry.get("type")
        if etype == "intent":
            intents[op_id] = entry
        elif etype in ("confirm", "abort"):
            closed.add(op_id)
    return [intents[oid] for oid in intents if oid not in closed]


def run_ops_tx(
    project_slug: str,
    op: str,
    args: dict[str, Any],
    work: Callable[[], T],
    *,
    user_id: str | None = None,
    settings: Settings | None = None,
    op_id: str | None = None,
) -> T:
    """Append intent, run work, append confirm; on failure append abort and re-raise."""
    uid = user_id or get_current_user()["id"]
    oid = op_id or uuid7_str()
    append_intent(
        project_slug,
        op_id=oid,
        op=op,
        args=args,
        user_id=uid,
        settings=settings,
    )
    try:
        result = work()
        append_confirm(
            project_slug, op_id=oid, user_id=uid, settings=settings
        )
        return result
    except Exception as exc:
        append_abort(
            project_slug,
            op_id=oid,
            reason=str(exc),
            user_id=uid,
            settings=settings,
        )
        raise


def recover_ops(
    project_slug: str,
    *,
    user_id: str | None = None,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Finish or abort incomplete intents. Safe to run repeatedly. Returns actions taken."""
    from app.fs.ops_recover import recover_one_intent

    uid = user_id or get_current_user()["id"]
    results: list[dict[str, Any]] = []
    for intent in list_incomplete_intents(project_slug, settings=settings):
        outcome = recover_one_intent(
            project_slug,
            intent,
            user_id=uid,
            settings=settings,
        )
        results.append(outcome)
    return results

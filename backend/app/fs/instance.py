"""Per-data-dir instance identity used to namespace session cookies."""

from __future__ import annotations

import json
import re
import secrets
import string
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.app_config import APP_NAME, xdg_data_home
from app.fs.atomic import atomic_write_text

INSTANCE_ID_FILENAME = "instance_id.json"
INSTANCE_ID_RE = re.compile(r"^[a-z0-9]{6}$")
_ALNUM = string.ascii_lowercase + string.digits


def instance_id_path() -> Path:
    root = xdg_data_home() / APP_NAME
    root.mkdir(parents=True, exist_ok=True)
    return root / INSTANCE_ID_FILENAME


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _new_instance_id() -> str:
    return "".join(secrets.choice(_ALNUM) for _ in range(6))


def _is_valid_instance_id(value: str) -> bool:
    return bool(INSTANCE_ID_RE.fullmatch(value))


def _write_instance_doc(instance_id: str) -> dict[str, Any]:
    doc: dict[str, Any] = {"instance_id": instance_id, "created_at": _now_iso()}
    atomic_write_text(
        instance_id_path(),
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
    )
    return doc


def _read_instance_doc() -> dict[str, Any] | None:
    path = instance_id_path()
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as fh:
        loaded = json.load(fh)
    return loaded if isinstance(loaded, dict) else None


def get_or_create_instance_id() -> str:
    try:
        doc = _read_instance_doc()
    except (OSError, json.JSONDecodeError):
        doc = None
    current = str((doc or {}).get("instance_id") or "").strip()
    if _is_valid_instance_id(current):
        return current
    return _write_instance_doc(_new_instance_id())["instance_id"]


def regenerate_instance_id() -> tuple[str, str]:
    old = get_or_create_instance_id()
    new = old
    while new == old:
        new = _new_instance_id()
    _write_instance_doc(new)
    return old, new

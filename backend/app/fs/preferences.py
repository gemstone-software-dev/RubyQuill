"""User preference storage (separate from app TOML and project config)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.app_config import APP_NAME, xdg_config_home
from app.fs.atomic import atomic_write_text

PREFERENCES_FILE = "user_prefs.json"

BUILTIN_TYPOGRAPHY_KEYS = {
    "emDash",
    "ellipsis",
    "openDoubleQuote",
    "closeDoubleQuote",
    "openSingleQuote",
    "closeSingleQuote",
    "leftArrow",
    "rightArrow",
    "copyright",
    "trademark",
    "servicemark",
    "registeredTrademark",
    "oneHalf",
    "plusMinus",
    "notEqual",
    "laquo",
    "raquo",
    "multiplication",
    "superscriptTwo",
    "superscriptThree",
    "oneQuarter",
    "threeQuarters",
}


def preferences_path() -> Path:
    return xdg_config_home() / APP_NAME / PREFERENCES_FILE


def _normalize_typography(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"builtin": {}, "custom": []}
    builtins = raw.get("builtin")
    builtin_out: dict[str, bool] = {}
    if isinstance(builtins, dict):
        for key in BUILTIN_TYPOGRAPHY_KEYS:
            value = builtins.get(key)
            if isinstance(value, bool):
                builtin_out[key] = value
    custom_out: list[dict[str, Any]] = []
    custom = raw.get("custom")
    if isinstance(custom, list):
        seen: set[str] = set()
        for item in custom:
            if not isinstance(item, dict):
                continue
            trigger = str(item.get("trigger", "")).strip()
            replacement = str(item.get("replacement", ""))
            enabled = item.get("enabled", True)
            if not trigger or trigger in seen:
                continue
            seen.add(trigger)
            custom_out.append(
                {
                    "trigger": trigger,
                    "replacement": replacement,
                    "enabled": bool(enabled),
                }
            )
    return {"builtin": builtin_out, "custom": custom_out}


def normalize_preferences(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"typography": {"builtin": {}, "custom": []}}
    return {"typography": _normalize_typography(raw.get("typography"))}


def load_preferences(*, create_if_missing: bool = True) -> dict[str, Any]:
    path = preferences_path()
    if not path.is_file():
        prefs = normalize_preferences({})
        if create_if_missing:
            save_preferences(prefs)
        return prefs
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    prefs = normalize_preferences(data)
    if prefs != data:
        save_preferences(prefs)
    return prefs


def save_preferences(prefs: dict[str, Any]) -> dict[str, Any]:
    normalized = normalize_preferences(prefs)
    path = preferences_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(normalized, indent=2, ensure_ascii=False) + "\n")
    return normalized


def patch_preferences(patch: dict[str, Any]) -> dict[str, Any]:
    prefs = load_preferences(create_if_missing=True)
    if "typography" in patch:
        prefs["typography"] = _normalize_typography(patch.get("typography"))
    return save_preferences(prefs)

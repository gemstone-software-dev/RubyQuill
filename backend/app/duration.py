"""Parse human duration strings for app config (max 1y = 365d)."""

from __future__ import annotations

import re
from typing import Union

DurationInput = Union[str, int, float]

MAX_DURATION_SECONDS = 365 * 24 * 60 * 60  # 1y

_UNIT_SECONDS = {
    "s": 1,
    "": 1,
    "m": 60,
    "h": 60 * 60,
    "d": 24 * 60 * 60,
    "w": 7 * 24 * 60 * 60,
    "y": 365 * 24 * 60 * 60,
}

_DURATION_RE = re.compile(
    r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([smhdwy]?)\s*$",
    re.IGNORECASE,
)


class DurationError(ValueError):
    """Invalid or out-of-range duration."""


def parse_duration(value: DurationInput) -> int:
    """Return whole seconds. Accepts int/float seconds or ``30m`` / ``12h`` / ``7d`` / ``2w`` / ``1y``.

    Bare numbers are seconds. Maximum is ``1y`` (365 days).
    """
    if isinstance(value, bool):
        raise DurationError("duration must not be a boolean")
    if isinstance(value, (int, float)):
        seconds = float(value)
        unit = "s"
    else:
        text = str(value).strip()
        if not text:
            raise DurationError("duration must not be empty")
        match = _DURATION_RE.match(text)
        if not match:
            raise DurationError(
                f"invalid duration {value!r}; use seconds or 30m / 12h / 7d / 2w / 1y"
            )
        seconds = float(match.group(1))
        unit = (match.group(2) or "s").lower()

    if seconds < 0:
        raise DurationError("duration must be non-negative")

    total = int(seconds * _UNIT_SECONDS[unit])
    if total > MAX_DURATION_SECONDS:
        raise DurationError("duration exceeds maximum of 1y (365d)")
    return total


def format_duration(seconds: int) -> str:
    """Format whole seconds as a compact unit string (``3m``, ``12h``, …).

    Prefers the largest unit that divides evenly. Bare seconds use a trailing
    ``s`` so TOML round-trips stay unambiguous next to integer fields.
    """
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        raise DurationError("format_duration expects whole seconds (int)")
    if seconds < 0:
        raise DurationError("duration must be non-negative")
    if seconds > MAX_DURATION_SECONDS:
        raise DurationError("duration exceeds maximum of 1y (365d)")
    if seconds == 0:
        return "0s"
    for unit in ("y", "w", "d", "h", "m"):
        size = _UNIT_SECONDS[unit]
        if seconds % size == 0:
            return f"{seconds // size}{unit}"
    return f"{seconds}s"

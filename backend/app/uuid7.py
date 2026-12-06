"""UUIDv7 generator (time-ordered, RFC 9562).

Python 3.9 does not ship uuid.uuid7(); this implementation is self-contained
and suitable for scene / folder / WAL checkpoint identifiers.
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Optional


def uuid7(timestamp_ms: Optional[int] = None) -> uuid.UUID:
    """Generate a UUIDv7.

    Layout (128 bits):
      - 48 bits: Unix timestamp in milliseconds
      - 4 bits: version (0111)
      - 12 bits: random (rand_a)
      - 2 bits: variant (10)
      - 62 bits: random (rand_b)
    """
    if timestamp_ms is None:
        timestamp_ms = time.time_ns() // 1_000_000

    if timestamp_ms < 0 or timestamp_ms >= (1 << 48):
        raise ValueError("timestamp_ms must fit in 48 bits")

    rand_bytes = os.urandom(10)
    rand_a = int.from_bytes(rand_bytes[:2], "big") & 0x0FFF
    rand_b = int.from_bytes(rand_bytes[2:], "big") & ((1 << 62) - 1)

    uuid_int = (timestamp_ms & 0xFFFFFFFFFFFF) << 80
    uuid_int |= 0x7 << 76  # version 7
    uuid_int |= rand_a << 64
    uuid_int |= 0b10 << 62  # RFC 4122 variant
    uuid_int |= rand_b

    return uuid.UUID(int=uuid_int)


def uuid7_str(timestamp_ms: Optional[int] = None) -> str:
    """Return a UUIDv7 as a canonical string."""
    return str(uuid7(timestamp_ms))

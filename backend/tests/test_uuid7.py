"""UUIDv7 generator tests (stdlib uuid.uuid7 is Python 3.13+)."""

from __future__ import annotations

import uuid

from app.uuid7 import uuid7, uuid7_str


def test_uuid7_version_and_variant():
    u = uuid7()
    assert u.version == 7
    assert u.variant == uuid.RFC_4122


def test_uuid7_time_ordered():
    a = uuid7(timestamp_ms=1_700_000_000_000)
    b = uuid7(timestamp_ms=1_700_000_000_001)
    assert a.int < b.int


def test_uuid7_str_format():
    s = uuid7_str()
    parsed = uuid.UUID(s)
    assert parsed.version == 7
    assert str(parsed) == s

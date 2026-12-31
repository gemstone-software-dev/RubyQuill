"""Atomic writes must survive a concurrent reader on Windows."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from app.fs.atomic import atomic_write_text


def test_atomic_write_text_succeeds_while_reader_holds_file(tmp_path: Path) -> None:
    dest = tmp_path / "job.json"
    atomic_write_text(dest, '{"n": 0}')
    started = threading.Event()
    release = threading.Event()
    errors: list[BaseException] = []

    def reader() -> None:
        with open(dest, encoding="utf-8") as fh:
            fh.read()
            started.set()
            release.wait(timeout=2)

    def writer() -> None:
        started.wait(timeout=2)
        try:
            atomic_write_text(dest, '{"n": 1}')
        except BaseException as exc:
            errors.append(exc)

    reader_thread = threading.Thread(target=reader)
    writer_thread = threading.Thread(target=writer)
    reader_thread.start()
    writer_thread.start()
    assert started.wait(timeout=2)
    time.sleep(0.05)
    release.set()
    writer_thread.join(timeout=3)
    reader_thread.join(timeout=3)
    assert errors == []
    assert dest.read_text(encoding="utf-8").startswith('{"n": 1}')

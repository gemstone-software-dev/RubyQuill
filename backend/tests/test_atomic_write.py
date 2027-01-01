"""Atomic writes must survive a concurrent reader on Windows."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import json

from app.fs.atomic import atomic_write_text, path_is_file_retry, path_open, read_text_retry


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


def test_atomic_write_text_succeeds_while_shared_reader_holds_file(tmp_path: Path) -> None:
    dest = tmp_path / "job.json"
    atomic_write_text(dest, '{"n": 0}')
    started = threading.Event()
    release = threading.Event()
    errors: list[BaseException] = []

    def reader() -> None:
        with path_open(dest) as fh:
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
    writer_thread.join(timeout=3)
    release.set()
    reader_thread.join(timeout=3)
    assert errors == []
    assert dest.read_text(encoding="utf-8").startswith('{"n": 1}')


def test_read_text_retry_succeeds_during_atomic_replace(tmp_path: Path) -> None:
    dest = tmp_path / "job.json"
    atomic_write_text(dest, '{"n": 0}')
    stop = threading.Event()
    errors: list[BaseException] = []

    def reader() -> None:
        while not stop.is_set():
            try:
                json.loads(read_text_retry(dest))
            except BaseException as exc:
                errors.append(exc)
                return

    def writer() -> None:
        for n in range(1, 80):
            atomic_write_text(dest, json.dumps({"n": n}))

    reader_thread = threading.Thread(target=reader)
    reader_thread.start()
    try:
        writer()
    finally:
        stop.set()
        reader_thread.join(timeout=3)
    assert errors == []
    assert json.loads(dest.read_text(encoding="utf-8"))["n"] == 79


def test_path_is_file_retry_succeeds_during_atomic_replace(tmp_path: Path) -> None:
    dest = tmp_path / "rq.project_config.json"
    atomic_write_text(dest, '{"n": 0}')
    stop = threading.Event()
    errors: list[BaseException] = []

    def checker() -> None:
        while not stop.is_set():
            try:
                if not path_is_file_retry(dest):
                    raise AssertionError("config file reported missing during replace")
            except BaseException as exc:
                errors.append(exc)
                return

    def writer() -> None:
        for n in range(1, 80):
            atomic_write_text(dest, json.dumps({"n": n}))

    checker_thread = threading.Thread(target=checker)
    checker_thread.start()
    try:
        writer()
    finally:
        stop.set()
        checker_thread.join(timeout=3)
    assert errors == []
    assert dest.is_file()

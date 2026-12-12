from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]


@pytest.fixture(autouse=True)
def _restore_cwd() -> Iterator[None]:
    cwd = Path.cwd()
    yield
    os.chdir(cwd)


def _ancestors(pid: int) -> set[int]:
    seen: set[int] = set()
    while pid > 1 and pid not in seen:
        seen.add(pid)
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
        except OSError:
            break
        pid = int(stat.rsplit(")", 1)[1].split()[1])
    return seen


def _worker_processes() -> list[int]:
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if b"pytest_lockstep.worker" in cmd:
            found.append(int(entry.name))
    return found


def _alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except OSError:
        return False
    return state != "Z"


def _parent(pid: int) -> int:
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    except OSError:
        return 0


@contextlib.contextmanager
def watch_workers() -> Iterator[list[int]]:
    """Fail if a worker started inside the block is still running afterwards.

    Covers workers this process started (reported by `pool.ON_START`), their
    descendants, and workers started by a subprocess (pytester's
    `runpytest_subprocess`): those are reparented to PID 1 when the subprocess exits.
    """
    from pytest_lockstep import pool

    existing = set(_worker_processes())
    started: list[int] = []
    pool.ON_START.append(started.append)
    try:
        yield started
    finally:
        pool.ON_START.remove(started.append)
    alive = [pid for pid in started if _alive(pid)]
    me = os.getpid()
    orphans = [
        p
        for p in _worker_processes()
        if p not in existing and _alive(p) and (me in _ancestors(p) or _parent(p) == 1)
    ]
    assert not alive, f"workers still running: {alive}"
    assert not orphans, f"worker processes left behind: {orphans}"


@pytest.fixture
def no_orphans() -> Iterator[list[int]]:
    """Fail if a worker started during the test is still running afterwards."""
    with watch_workers() as started:
        yield started

from __future__ import annotations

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


@pytest.fixture
def no_orphans() -> Iterator[list[int]]:
    """Fail if a worker started during the test is still running afterwards."""
    from pytest_lockstep import pool

    started: list[int] = []
    pool.ON_START.append(started.append)
    yield started
    pool.ON_START.remove(started.append)
    alive = [pid for pid in started if _alive(pid)]
    me = os.getpid()
    orphans = [p for p in _worker_processes() if _alive(p) and me in _ancestors(p)]
    assert not alive, f"workers still running: {alive}"
    assert not orphans, f"worker processes left behind: {orphans}"

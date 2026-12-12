"""The parent side of the workers: start, deadlines, kill, restart, close (SPEC §6.4).

No other module (except gitx) starts processes.
"""

from __future__ import annotations

import contextlib
import os
import selectors
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

import pytest_lockstep
from pytest_lockstep import protocol, sandbox

LOAD_TIMEOUT = 60.0
GRACE = 2.0
CLOSE_WAIT = 5.0

# Tests register a callback here to see every worker PID that starts.
ON_START: list[Callable[[int], None]] = []


class WorkerDied(Exception):
    def __init__(self, returncode: int | None) -> None:
        super().__init__(f"worker exited with {returncode}")
        self.returncode = returncode


class Deadline(Exception):
    pass


def _package_parent() -> str:
    return str(Path(pytest_lockstep.__file__).resolve().parent.parent)


@dataclass
class _Proc:
    side: str
    number: int
    proc: subprocess.Popen[bytes]
    log: IO[bytes]
    decoder: protocol.FrameDecoder = field(default_factory=protocol.FrameDecoder)
    pending: list[Any] = field(default_factory=list)

    @property
    def pid(self) -> int:
        return self.proc.pid


class Pool:
    """One long-lived worker per side, keyed by ``base`` and ``head``."""

    def __init__(
        self,
        tmp: Path,
        roots: dict[str, Path],
        env_names: tuple[str, ...] = (),
        python: str | None = None,
    ) -> None:
        self.tmp = tmp
        self.roots = roots
        self.env_names = env_names
        self.python = python or sys.executable
        self.workers: dict[str, _Proc] = {}
        self.loads: dict[str, list[dict[str, Any]]] = {side: [] for side in roots}
        self._count = 0
        (tmp / "logs").mkdir(parents=True, exist_ok=True)

    # -- lifecycle -------------------------------------------------------

    def start(self, side: str) -> _Proc:
        self._count += 1
        number = self._count
        wdir = self.tmp / f"w-{side}-{number}"
        wdir.mkdir(parents=True)
        log = (self.tmp / "logs" / f"{side}-{number}.log").open("wb")
        env = sandbox.worker_env(os.environ, str(wdir), self.env_names, _package_parent())
        proc = subprocess.Popen(
            [self.python, "-m", "pytest_lockstep.worker", "--root", str(self.roots[side])],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
            cwd=wdir,
            env=env,
            start_new_session=True,
        )
        worker = _Proc(side, number, proc, log)
        self.workers[side] = worker
        for hook in ON_START:
            hook(proc.pid)
        return worker

    def worker(self, side: str) -> _Proc:
        w = self.workers.get(side)
        if w is None or w.proc.poll() is not None:
            w = self.start(side)
        return w

    def _kill(self, w: _Proc) -> int | None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(w.pid, signal.SIGKILL)
        for stream in (w.proc.stdin, w.proc.stdout):
            with contextlib.suppress(OSError):
                if stream is not None:
                    stream.close()
        try:
            code = w.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            code = None
        w.log.close()
        if self.workers.get(w.side) is w:
            del self.workers[w.side]
        return code

    def restart(self, side: str) -> None:
        w = self.workers.get(side)
        if w is not None:
            self._kill(w)
        self.start(side)
        for req in list(self.loads[side]):
            with contextlib.suppress(WorkerDied, Deadline):
                self._request(side, req, LOAD_TIMEOUT)

    def close(self) -> None:
        """Close stdin, wait up to 5 seconds, then kill the process group (AC2.8)."""
        for w in list(self.workers.values()):
            with contextlib.suppress(OSError):
                if w.proc.stdin is not None:
                    w.proc.stdin.close()
        deadline = time.monotonic() + CLOSE_WAIT
        for w in list(self.workers.values()):
            with contextlib.suppress(subprocess.TimeoutExpired):
                w.proc.wait(timeout=max(0.0, deadline - time.monotonic()))
            self._kill(w)
        self.workers.clear()

    def __enter__(self) -> Pool:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- requests --------------------------------------------------------

    def _request(self, side: str, req: dict[str, Any], seconds: float) -> dict[str, Any]:
        w = self.worker(side)
        stdin, stdout = w.proc.stdin, w.proc.stdout
        if stdin is None or stdout is None:
            raise WorkerDied(self._kill(w))
        try:
            stdin.write(protocol.encode(req))
            stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise WorkerDied(self._kill(w)) from exc
        deadline = time.monotonic() + seconds
        fd = stdout.fileno()
        with selectors.DefaultSelector() as sel:
            sel.register(fd, selectors.EVENT_READ)
            while not w.pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._kill(w)
                    raise Deadline
                if not sel.select(remaining):
                    continue
                chunk = os.read(fd, 1 << 20)
                if not chunk:
                    raise WorkerDied(self._kill(w))
                try:
                    w.pending.extend(w.decoder.feed(chunk))
                except protocol.FrameTooLarge as exc:
                    self._kill(w)
                    raise WorkerDied(None) from exc
        reply: dict[str, Any] = w.pending.pop(0)
        return reply

    def hello(self, side: str) -> dict[str, Any]:
        return self._request(side, {"op": "hello"}, LOAD_TIMEOUT)

    def load(
        self, side: str, key: str, module: str, qualname: str, top: list[str]
    ) -> dict[str, Any]:
        req = {"op": "load", "key": key, "module": module, "qualname": qualname, "top": top}
        try:
            reply = self._request(side, req, LOAD_TIMEOUT)
        except Deadline:
            self.restart(side)
            return {"ok": False, "kind": "import", "error": "the import timed out"}
        except WorkerDied as exc:
            self.restart(side)
            return {
                "ok": False,
                "kind": "import",
                "error": f"the worker crashed with code {exc.returncode} during the import",
            }
        if reply.get("ok"):
            self.loads[side].append(req)
        return reply

    def call(self, side: str, key: str, payload: bytes, timeout: float) -> dict[str, Any]:
        """Call a loaded function. Timeouts and crashes become outcomes."""
        req = {"op": "call", "key": key, "payload": payload, "timeout": timeout}
        try:
            return self._request(side, req, timeout + GRACE)
        except Deadline:
            self.restart(side)
            return {
                "ok": True,
                "outcome": ("timeout", timeout),
                "mutated": None,
                "seconds": timeout,
            }
        except WorkerDied as exc:
            self.restart(side)
            return {
                "ok": True,
                "outcome": ("crash", exc.returncode),
                "mutated": None,
                "seconds": 0.0,
            }

    def pids(self) -> dict[str, int]:
        return {side: w.pid for side, w in self.workers.items()}

"""The worker process: ``python -m pytest_lockstep.worker --root DIR`` (SPEC §6.4).

It imports only the standard library plus canon, protocol and sandbox.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import os
import random
import signal
import sys
import time
import traceback
from pathlib import Path
from types import FrameType
from typing import IO, Any

from pytest_lockstep import canon, protocol, sandbox

REPLY_LIMIT = protocol.MAX_FRAME - 1024


class CallTimeout(BaseException):
    """Raised by the SIGALRM handler when a call runs past its timeout."""


class _Call:
    active = False
    timed_out = False


CALL = _Call()


def _alarm(signum: int, frame: FrameType | None) -> None:
    if CALL.active:
        CALL.timed_out = True
        raise CallTimeout


def _short(exc: BaseException) -> str:
    try:
        text = str(exc)
    except Exception:
        text = "<str() raised>"
    return text[:1000]


def _resolve(module: Any, qualname: str) -> Any:
    obj = module
    for part in qualname.split("."):
        obj = getattr(obj, part)
    return obj


def root_mismatches(root: str, top: list[str]) -> list[str]:
    """Loaded project modules whose file isn't under ``root`` (AC2.6)."""
    real_root = os.path.realpath(root)
    bad = []
    for name, mod in list(sys.modules.items()):
        if not any(name == t or name.startswith(t + ".") for t in top):
            continue
        file = getattr(mod, "__file__", None)
        if not file:
            continue
        real = os.path.realpath(file)
        if not (real == real_root or real.startswith(real_root + os.sep)):
            bad.append(f"{name} from {real}")
    return bad


class Worker:
    def __init__(self, root: str, out: IO[bytes]) -> None:
        self.root = root
        self.paths = canon.worker_paths(root, str(Path.cwd()))
        self.out = out
        self.functions: dict[str, Any] = {}

    def hello(self, req: dict[str, Any]) -> dict[str, Any]:
        return {
            "ok": True,
            "pid": os.getpid(),
            "python": ".".join(map(str, sys.version_info[:3])),
            "root": self.root,
        }

    def load(self, req: dict[str, Any]) -> dict[str, Any]:
        module_name: str = req["module"]
        sandbox.arm()
        try:
            module = importlib.import_module(module_name)
        except BaseException as exc:
            event = sandbox.disarm()
            error = f"blocked {event}" if event else _format_exc(exc)
            return {"ok": False, "kind": "import", "error": error}
        event = sandbox.disarm()
        if event:
            return {"ok": False, "kind": "import", "error": f"blocked {event}"}
        bad = root_mismatches(self.root, list(req.get("top", [])))
        if bad:
            return {
                "ok": False,
                "kind": "root-mismatch",
                "error": f"loaded outside {os.path.realpath(self.root)}: {', '.join(bad)}",
            }
        try:
            fn = _resolve(module, req["qualname"])
        except AttributeError as exc:
            return {"ok": False, "kind": "attribute", "error": _short(exc)}
        self.functions[req["key"]] = fn
        return {"ok": True, "file": getattr(module, "__file__", "") or ""}

    def call(self, req: dict[str, Any]) -> dict[str, Any]:
        fn = self.functions[req["key"]]
        timeout = float(req["timeout"])
        sandbox.arm()
        try:
            args, kwargs = protocol.loads_payload(req["payload"])
        except BaseException as exc:
            sandbox.disarm()
            bad = ("unpicklable", f"{type(exc).__name__}: {_short(exc)}")
            return {"ok": True, "outcome": bad, "mutated": None, "seconds": 0.0}
        before = _tree_or_none((args, kwargs), self.paths)
        random.seed(0)
        numpy = sys.modules.get("numpy")
        if numpy is not None:
            with contextlib.suppress(Exception):
                numpy.random.seed(0)
        CALL.timed_out = False
        start = time.perf_counter()
        outcome: tuple[Any, ...] = ("timeout", timeout)
        result: Any = None
        returned = False
        try:
            CALL.active = True
            signal.setitimer(signal.ITIMER_REAL, timeout)
            try:
                result = fn(*args, **kwargs)
                returned = True
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                CALL.active = False
        except CallTimeout:
            pass
        except sandbox.SideEffectBlocked:
            pass
        except BaseException as exc:
            message = canon.strip_paths(_short(exc), self.paths)
            outcome = ("raise", canon.qualified_name(type(exc)), message)
        seconds = time.perf_counter() - start
        mutated: Any = None
        try:
            if returned:
                outcome = ("return", canon.canonical(result, paths=self.paths))
            after = _tree_or_none((args, kwargs), self.paths)
            if after != before:
                mutated = after
        except canon.TooLarge as exc:
            outcome = ("too-large", exc.nodes)
            mutated = None
        except sandbox.SideEffectBlocked:
            pass
        event = sandbox.disarm()
        if CALL.timed_out:
            outcome, mutated = ("timeout", timeout), None
        elif event is not None:
            outcome, mutated = ("blocked", event), None
        return {"ok": True, "outcome": outcome, "mutated": mutated, "seconds": seconds}


def _tree_or_none(value: object, paths: canon.Paths = ()) -> Any:
    try:
        return canon.canonical(value, paths=paths)
    except canon.TooLarge:
        return ("too-large",)


def _format_exc(exc: BaseException) -> str:
    lines = traceback.format_exception_only(type(exc), exc)
    return "".join(lines).strip()[:2000]


def _reply(out: IO[bytes], reply: dict[str, Any]) -> None:
    data = protocol.dumps(reply)
    if len(data) > REPLY_LIMIT:
        reply = {
            "ok": True,
            "outcome": ("too-large", len(data)),
            "mutated": None,
            "seconds": reply.get("seconds", 0.0),
        }
    protocol.write_frame(out, reply)


def serve(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pytest_lockstep.worker")
    parser.add_argument("--root", required=True)
    args = parser.parse_args(argv)

    # 1. Private copies of the protocol pipes; user prints and reads hit /dev/null.
    out = os.fdopen(os.dup(1), "wb")
    inp = os.fdopen(os.dup(0), "rb")
    null_w = os.open(os.devnull, os.O_WRONLY)
    null_r = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null_w, 1)
    os.dup2(null_r, 0)
    sys.stdout = os.fdopen(os.dup(null_w), "w")
    sys.stdin = os.fdopen(os.dup(null_r), "r")
    # 2. The import root goes first.
    sys.path.insert(0, args.root)
    # 3. The audit hook and the alarm handler.
    sandbox.install(os.getcwd())  # noqa: PTH109
    signal.signal(signal.SIGALRM, _alarm)
    worker = Worker(args.root, out)
    handlers = {"hello": worker.hello, "load": worker.load, "call": worker.call}
    # 4. Serve until stdin closes.
    while True:
        try:
            req = protocol.read_frame(inp)
        except EOFError:
            return 0
        reply = handlers[req["op"]](req)
        _reply(out, reply)


if __name__ == "__main__":
    sys.exit(serve())

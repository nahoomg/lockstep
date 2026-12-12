"""The worker environment and the side-effect audit hook (SPEC §6.5). Standard library only.

This is a detector, not a security boundary: C extensions, ctypes and file
descriptors opened earlier bypass audit hooks. Install it only in workers:
audit hooks can't be removed.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable, Mapping
from typing import Any


class SideEffectBlocked(BaseException):
    """Raised by the audit hook. A BaseException, so ``except Exception`` won't eat it."""


ALWAYS_BLOCKED = frozenset(
    {
        "socket.connect",
        "socket.bind",
        "socket.sendto",
        "socket.sendmsg",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "subprocess.Popen",
        "os.system",
        "os.exec",
        "os.posix_spawn",
        "os.spawn",
        "os.fork",
        "os.forkpty",
        "os.kill",
        "os.killpg",
        "webbrowser.open",
    }
)
# event -> indexes of the path arguments to check
PATH_EVENTS: dict[str, tuple[int, ...]] = {
    "os.remove": (0,),
    "os.rename": (0, 1),
    "os.rmdir": (0,),
    "os.mkdir": (0,),
    "os.chmod": (0,),
    "os.chown": (0,),
    "os.truncate": (0,),
    "os.symlink": (1,),
    "os.link": (1,),
    "shutil.rmtree": (0,),
    "shutil.copyfile": (1,),
    "shutil.move": (0, 1),
}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
_WATCHED = ALWAYS_BLOCKED | PATH_EVENTS.keys() | {"open"}


class _State:
    armed = False
    installed = False
    root = ""
    event: str | None = None


STATE = _State()


def worker_env(
    parent: Mapping[str, str],
    temp_dir: str,
    names: Iterable[str] = (),
    pythonpath: str | None = None,
) -> dict[str, str]:
    """The worker's environment, built from nothing (SPEC §6.5)."""
    env = {
        "HOME": temp_dir,
        "TMPDIR": temp_dir,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TZ": "UTC",
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "LOCKSTEP_WORKER": "1",
    }
    if "PATH" in parent:
        env["PATH"] = parent["PATH"]
    if "VIRTUAL_ENV" in parent:
        env["VIRTUAL_ENV"] = parent["VIRTUAL_ENV"]
    if pythonpath:
        env["PYTHONPATH"] = pythonpath
    for name in names:
        if name in parent:
            env[name] = parent[name]
    return env


def _resolve(path: Any) -> str | None:
    """An absolute real path, or None for a file descriptor."""
    if isinstance(path, int):
        return None
    try:
        raw = os.fspath(path)
    except TypeError:
        return "<unknown path>"
    text = os.fsdecode(raw)
    return os.path.realpath(text)


def _outside(path: Any) -> str | None:
    resolved = _resolve(path)
    if resolved is None:
        return None
    root = STATE.root
    if resolved == root or resolved.startswith(root + os.sep):
        return None
    return resolved


def _is_write(mode: Any, flags: Any) -> bool:
    if isinstance(mode, str) and any(c in mode for c in "wax+"):
        return True
    return isinstance(flags, int) and bool(flags & _WRITE_FLAGS)


def _block(event: str, detail: str) -> None:
    message = f"{event}: {detail}"
    if STATE.event is None:
        STATE.event = message
    raise SideEffectBlocked(message)


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if not STATE.armed or event not in _WATCHED:
        return
    if event in ALWAYS_BLOCKED:
        detail = repr(args[0]) if args else ""
        _block(event, detail[:200])
    if event == "open":
        path = args[0] if args else None
        mode = args[1] if len(args) > 1 else None
        flags = args[2] if len(args) > 2 else None
        if _is_write(mode, flags):
            outside = _outside(path)
            if outside is not None:
                _block(event, outside)
        return
    for index in PATH_EVENTS[event]:
        if index < len(args):
            outside = _outside(args[index])
            if outside is not None:
                _block(event, outside)


def install(root: str) -> None:
    """Install the hook once, allowing writes only under ``root``."""
    STATE.root = os.path.realpath(root)
    if not STATE.installed:
        sys.addaudithook(_hook)
        STATE.installed = True


def arm() -> None:
    STATE.event = None
    STATE.armed = True


def disarm() -> str | None:
    """Disarm the hook and return the first blocked event since ``arm``, if any."""
    STATE.armed = False
    event, STATE.event = STATE.event, None
    return event

"""Worker behaviour probes, version b (SPEC §9.2)."""

import os
import random
import signal
import socket
import sys
import time

VERSION = "b"


class Box:
    def __init__(self) -> None:
        self.value = 2
        self._cache = 99


def identity(x):
    return x


def env_get(name):
    return os.environ.get(name)


def where():
    return {
        "cwd": os.getcwd(),
        "home": os.environ["HOME"],
        "pgid": os.getpgid(0),
        "pid": os.getpid(),
    }


def write_outside(path):
    with open(path, "w") as f:
        f.write("leaked")
    return "wrote"


def write_inside(name):
    with open(name, "w") as f:
        f.write("ok")
    os.remove(name)
    return "ok"


def caught(path):
    try:
        with open(path, "w") as f:
            f.write("leaked")
    except Exception:
        return "carried on"
    return "wrote"


def caught_base(path):
    try:
        with open(path, "w") as f:
            f.write("leaked")
    except BaseException:
        return "carried on"
    return "wrote"


def connect():
    socket.create_connection(("example.invalid", 80), timeout=1)
    return "connected"


def spawn():
    os.system("true")
    return "spawned"


def forever():
    while True:
        pass


def stuck():
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
    while True:
        pass


def noisy():
    for _ in range(2000):
        print("x" * 1000)
    os.write(1, b"raw bytes on fd 1\n" * 1000)
    sys.stdout.flush()
    return 42


def read_stdin():
    return sys.stdin.read()


def mutate(xs):
    xs.append(1)
    return len(xs)


def seeded():
    return random.random()


def clock():
    return time.time_ns()


def die():
    os._exit(3)


def private():
    return Box()


def big():
    return "x" * (70 * 1024 * 1024)


def many_nodes():
    return list(range(200_000))


def raises(x):
    raise ValueError(f"bad {x}")

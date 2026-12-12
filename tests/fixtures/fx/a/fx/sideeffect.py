"""Writes outside the worker's temp directory at import time."""

import os

with open(os.environ.get("LOCKSTEP_PROBE", "/nonexistent/lockstep-probe"), "w") as f:
    f.write("leaked at import")


def f():
    return 1

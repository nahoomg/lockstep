"""Command-line interface: argument parsing, output and exit codes.

This is the only module that writes to stdout.
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
from collections.abc import Sequence
from pathlib import Path
from types import FrameType

from pytest_lockstep import __version__
from pytest_lockstep.errors import LockstepError


def _sigterm(signum: int, frame: FrameType | None) -> None:
    raise SystemExit(128 + signum)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lockstep",
        description="Check that a pure refactor changed nothing.",
    )
    parser.add_argument("--version", action="version", version=f"lockstep {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    scan = sub.add_parser("scan", help="list changed functions without running any code")
    _add_refs(scan)
    scan.add_argument("--json", action="store_true", help="print JSON instead of text")
    return parser


def _add_refs(p: argparse.ArgumentParser) -> None:
    p.add_argument("--base", default="auto", help="base ref (default: auto)")
    p.add_argument("--head", default=None, help="head ref (default: the working tree)")
    p.add_argument("--paths", nargs="+", metavar="DIR", default=None, help="import roots")


def _scan(args: argparse.Namespace) -> int:
    from pytest_lockstep import gitx
    from pytest_lockstep.config import load
    from pytest_lockstep.engine import Run

    cwd = Path.cwd()
    cfg = load(gitx.toplevel(cwd)).with_overrides(paths=tuple(args.paths) if args.paths else None)
    with Run(cwd, base=args.base, head=args.head, config=cfg, worktrees=False) as run:
        entries = run.scan()
    if args.json:
        print(json.dumps([e.scan_dict() for e in entries], indent=2))
        return 0
    for e in entries:
        check = "checkable" if e.checkable else f"skipped: {e.reason}"
        line = f"{e.file}:{e.line}  {e.key}  {e.status}  {check}"
        if e.detail:
            line += f"  ({e.detail})"
        print(line)
    if not entries:
        print("no changed functions")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    previous = None
    try:
        previous = signal.signal(signal.SIGTERM, _sigterm)
    except ValueError:  # not the main thread
        previous = None
    try:
        if args.command is None:
            parser.print_usage(sys.stderr)
            return 2
        if args.command == "scan":
            return _scan(args)
        parser.print_usage(sys.stderr)
        return 2
    except LockstepError as exc:
        print(f"lockstep: {exc}", file=sys.stderr)
        return exc.exit_code
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)

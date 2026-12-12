"""Command-line interface: argument parsing, output and exit codes."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from pytest_lockstep import __version__
from pytest_lockstep.errors import LockstepError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lockstep",
        description="Check that a pure refactor changed nothing.",
    )
    parser.add_argument("--version", action="version", version=f"lockstep {__version__}")
    parser.add_subparsers(dest="command", metavar="COMMAND")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    try:
        if args.command is None:
            parser.print_usage(sys.stderr)
            return 2
        return 0
    except LockstepError as exc:
        print(f"lockstep: {exc}", file=sys.stderr)
        return exc.exit_code

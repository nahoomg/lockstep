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
from typing import TYPE_CHECKING

from pytest_lockstep import __version__
from pytest_lockstep.errors import LockstepError, UsageError

if TYPE_CHECKING:
    from pytest_lockstep.engine import Report


def _sigterm(signum: int, frame: FrameType | None) -> None:
    raise SystemExit(128 + signum)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lockstep",
        description="Check that a pure refactor changed nothing.",
    )
    parser.add_argument("--version", action="version", version=f"lockstep {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    chk = sub.add_parser("check", help="run base and head on the same inputs and compare")
    _add_refs(chk)
    chk.add_argument("--function", action="append", metavar="GLOB", help="only these keys")
    chk.add_argument("--max-examples", type=int, metavar="N")
    chk.add_argument("--timeout", type=float, metavar="SECONDS")
    chk.add_argument("--budget", type=float, metavar="SECONDS")
    chk.add_argument("--fail-on", choices=("changed", "order", "never"))
    chk.add_argument("--emit-tests", metavar="DIR")
    chk.add_argument("--write", action="append", default=[], metavar="FORMAT=PATH")
    chk.add_argument("--json", action="store_true", help="print the JSON report")
    chk.add_argument("--no-color", action="store_true")
    chk.add_argument("-v", "--verbose", action="store_true")

    demo = sub.add_parser("demo", help="build a small repo with a refactor and check it")
    demo.add_argument("--keep", action="store_true", help="keep the demo repo")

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


def exit_code(verdict_counts: dict[str, int], fail_on: str) -> int:
    """SPEC §4.9."""
    if fail_on == "never":
        return 0
    if verdict_counts["changed"]:
        return 1
    if fail_on == "order" and verdict_counts["order-only"]:
        return 1
    return 0


def _check(args: argparse.Namespace) -> int:
    import os

    from pytest_lockstep import gitx, report
    from pytest_lockstep.config import load
    from pytest_lockstep.engine import Run, check

    cwd = Path.cwd()
    cfg = load(gitx.toplevel(cwd)).with_overrides(
        paths=tuple(args.paths) if args.paths else None,
        functions=tuple(args.function) if args.function else None,
        max_examples=args.max_examples,
        timeout=args.timeout,
        budget=args.budget,
        fail_on=args.fail_on,
    )

    def progress(entry: object) -> None:
        if args.verbose:
            print(f"lockstep: checking {getattr(entry, 'key', entry)}", file=sys.stderr)

    writes = parse_writes(args.write)
    with Run(cwd, base=args.base, head=args.head, config=cfg) as run:
        result = check(run, plan_hook=progress)
        if args.emit_tests:
            write_emitted(result, Path(args.emit_tests))
    if args.verbose:
        for r in result.results:
            rejected = sum(r.rejected.values())
            print(
                f"lockstep: {r.entry.key}: {r.examples} examples, {rejected} rejected, "
                f"{r.seconds:.2f} s",
                file=sys.stderr,
            )
    data = report.to_json(result)
    for fmt, path in writes:
        text = json.dumps(data, indent=2) + "\n" if fmt == "json" else report.markdown(result)
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as exc:
            raise UsageError(f"can't write {path}: {exc}") from exc
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        color = not args.no_color and sys.stdout.isatty() and "NO_COLOR" not in os.environ
        print(report.text(result, color=color), end="")
    return exit_code(result.counts, cfg.fail_on)


def _demo(args: argparse.Namespace) -> int:
    import os
    import shutil

    from pytest_lockstep import report
    from pytest_lockstep.demo import YOUR_TURN, reproduced, run_demo

    result, folder = run_demo()
    try:
        color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        print(report.text(result, color=color), end="")
        print()
        print(YOUR_TURN)
        if args.keep:
            print(f"The demo repo is in {folder / 'shop'}")
    finally:
        if not args.keep:
            shutil.rmtree(folder, ignore_errors=True)
    if not reproduced(result):
        print("lockstep: the demo didn't reproduce; please open an issue", file=sys.stderr)
        return 4
    return 0


def parse_writes(values: list[str]) -> list[tuple[str, str]]:
    out = []
    for value in values:
        fmt, sep, path = value.partition("=")
        if not sep or fmt not in ("json", "markdown") or not path:
            raise UsageError(f"--write takes json=PATH or markdown=PATH, not {value!r}")
        out.append((fmt, path))
    return out


def write_emitted(result: Report, folder: Path) -> None:
    """Write emitted tests (AC7.1) and record where each one went."""
    from pytest_lockstep.emit import emit_tests
    from pytest_lockstep.engine import resolve_class

    files, status = emit_tests(result.results, result.base_sha, resolve_class)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for name, source in files.items():
            (folder / name).write_text(source, encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"can't write tests to {folder}: {exc}") from exc
    for r in result.results:
        written, reason = status.get(r.entry.key, (None, None))
        r.emitted_test = str(folder / written) if written else None
        r.no_test_reason = reason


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
        if args.command == "check":
            return _check(args)
        if args.command == "demo":
            return _demo(args)
        parser.print_usage(sys.stderr)
        return 2
    except LockstepError as exc:
        print(f"lockstep: {exc}", file=sys.stderr)
        return exc.exit_code
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)

"""The pytest plugin: ``pytest --lockstep`` (SPEC §4.3).

Without ``--lockstep`` it adds nothing and imports none of Lockstep's engine
modules: every engine import below is inside a function.
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from pytest_lockstep.changes import Entry
    from pytest_lockstep.engine import Checker, Result, Run


class LockstepOrderWarning(UserWarning):
    """A function returns the same dict items in a different key order."""


class LockstepChanged(AssertionError):
    def __init__(self, result: Result) -> None:
        super().__init__(result.entry.key)
        self.result = result


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("lockstep", "behaviour checks for changed functions")
    group.addoption(
        "--lockstep",
        action="store_true",
        default=False,
        help="check every changed function against the base version",
    )
    group.addoption(
        "--lockstep-base",
        default="auto",
        metavar="REF",
        help="the base ref for --lockstep (default: auto)",
    )
    group.addoption("--lockstep-max-examples", type=int, default=None, metavar="N")
    group.addoption("--lockstep-emit", default=None, metavar="DIR")


def _active(config: pytest.Config) -> bool:
    return bool(config.getoption("lockstep", default=False))


class _State:
    def __init__(self, config: pytest.Config) -> None:
        self.config = config
        self.run: Run | None = None
        self.checker: Checker | None = None
        self.results: list[Result] = []
        self.cwd = Path(config.invocation_params.dir)

    def settings(self) -> Any:
        from pytest_lockstep import gitx
        from pytest_lockstep.config import load

        cfg = load(gitx.toplevel(self.cwd))
        return cfg.with_overrides(max_examples=self.config.getoption("lockstep_max_examples"))

    def scan(self) -> list[Entry]:
        from pytest_lockstep.engine import Run

        base = self.config.getoption("lockstep_base")
        with Run(self.cwd, base=base, config=self.settings(), worktrees=False) as run:
            return run.scan()

    def check(self, entry: Entry) -> Result:
        from pytest_lockstep.engine import Checker, Run

        if self.checker is None:
            base = self.config.getoption("lockstep_base")
            self.run = Run(self.cwd, base=base, config=self.settings()).__enter__()
            self.checker = Checker(self.run, drop_foreign=False)
        result = self.checker.check_entry(entry)
        self.results.append(result)
        return result

    def close(self) -> None:
        try:
            if self.checker is not None:
                self.checker.close()
            emit_dir = self.config.getoption("lockstep_emit")
            if emit_dir and self.run is not None and self.results:
                self._emit(Path(emit_dir))
        finally:
            if self.run is not None:
                self.run.close()
            self.checker = None
            self.run = None

    def _emit(self, folder: Path) -> None:
        from pytest_lockstep.emit import emit_tests
        from pytest_lockstep.engine import resolve_class

        assert self.run is not None  # noqa: S101
        files, _ = emit_tests(self.results, self.run.base_sha, resolve_class)
        folder.mkdir(parents=True, exist_ok=True)
        for name, source in files.items():
            (folder / name).write_text(source, encoding="utf-8")


_STATE = pytest.StashKey[_State]()


class LockstepCollector(pytest.Collector):
    def collect(self) -> list[pytest.Item]:
        return []


class LockstepItem(pytest.Item):
    def __init__(self, *, entry: Entry, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.entry = entry
        self.add_marker("lockstep")

    def runtest(self) -> None:
        from pytest_lockstep.canon import describe

        state = self.config.stash[_STATE]
        result = state.check(self.entry)
        if result.status == "changed":
            raise LockstepChanged(result)
        if result.status == "skipped":
            reason = result.reason or "skipped"
            pytest.skip(f"{reason}: {result.detail}" if result.detail else reason)
        if result.status == "order-only" and result.difference is not None:
            d = result.difference
            warnings.warn(
                LockstepOrderWarning(
                    f"{self.entry.key}: {d.call} {describe(d.base)} before, {describe(d.head)} now"
                ),
                stacklevel=1,
            )

    def repr_failure(
        self,
        excinfo: pytest.ExceptionInfo[BaseException],
        style: Any = None,
    ) -> str:
        if isinstance(excinfo.value, LockstepChanged):
            from pytest_lockstep.report import outcome_lines

            r = excinfo.value.result
            if r.difference is None:
                return f"{r.entry.key} changed behaviour"
            before, now = outcome_lines(r.difference)
            return "\n".join(
                [
                    f"{r.entry.key} changed behaviour ({r.entry.file}:{r.entry.line})",
                    f"  {r.difference.call}",
                    f"    before: {before}",
                    f"    now:    {now}",
                ]
            )
        return str(super().repr_failure(excinfo))

    def reportinfo(self) -> tuple[str, int | None, str]:
        return self.entry.file, self.entry.line - 1, f"lockstep: {self.entry.key}"


def pytest_configure(config: pytest.Config) -> None:
    if not _active(config):
        return
    config.addinivalue_line("markers", "lockstep: a Lockstep behaviour check")
    config.stash[_STATE] = _State(config)


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(
    session: pytest.Session, config: pytest.Config, items: list[pytest.Item]
) -> None:
    if not _active(config):
        return
    from pytest_lockstep.errors import LockstepError

    state = config.stash[_STATE]
    try:
        entries = state.scan()
    except LockstepError as exc:
        raise pytest.UsageError(f"lockstep: {exc}") from exc
    collector = LockstepCollector.from_parent(session, name="lockstep", nodeid="lockstep")
    for entry in entries:
        items.append(LockstepItem.from_parent(collector, name=entry.key, entry=entry))


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if not _active(session.config):
        return
    state = session.config.stash.get(_STATE, None)
    if state is not None:
        state.close()

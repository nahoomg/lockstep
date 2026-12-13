"""The run: base and head trees, the scan, and the differential loop per function."""

from __future__ import annotations

import contextlib
import fnmatch
import platform
import shutil
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Any

from pytest_lockstep import __version__, gitx, protocol
from pytest_lockstep.canon import ORDER_ONLY, SAME, compare_outcomes, is_normal
from pytest_lockstep.changes import Entry, FileChange, find_entries, module_name
from pytest_lockstep.config import Config, import_roots, load, path_matches
from pytest_lockstep.errors import GitError
from pytest_lockstep.pool import Pool

if TYPE_CHECKING:
    from pytest_lockstep.strategies import Plan

DEPENDENCY_FILES = ("pyproject.toml", "uv.lock", "poetry.lock")


def resolve_base(repo: Path, base: str) -> str:
    """AC1.1: ``auto`` is the merge base with origin/HEAD, else with main."""
    if base != "auto":
        return gitx.rev_parse(repo, base)
    for other in ("origin/HEAD", "main"):
        if gitx.ref_exists(repo, other):
            found = gitx.merge_base(repo, "HEAD", other)
            if found:
                return found
            break
    raise GitError("can't find a base automatically; pass --base")


def root_for(path: str, roots: tuple[str, ...]) -> str | None:
    best: str | None = None
    for root in roots:
        if (root == "." or path.startswith(root + "/")) and (
            best is None or best == "." or len(root) > len(best)
        ):
            best = root
    return best


@dataclass
class Run:
    """A context manager that owns the temp directory and the worktrees (AC1.2)."""

    cwd: Path
    base: str = "auto"
    head: str | None = None
    config: Config | None = None
    worktrees: bool = True
    repo: Path = field(init=False)
    cfg: Config = field(init=False)
    tmp: Path = field(init=False)
    base_sha: str = field(init=False)
    head_sha: str = field(init=False)
    base_tree: Path = field(init=False)
    head_tree: Path = field(init=False)
    roots: tuple[str, ...] = field(init=False)
    changed_paths: list[str] = field(init=False, default_factory=list)
    _added: list[Path] = field(init=False, default_factory=list)

    @property
    def head_is_worktree(self) -> bool:
        return self.head is None

    def __enter__(self) -> Run:
        self.repo = gitx.toplevel(self.cwd)
        self.cfg = self.config if self.config is not None else load(self.repo)
        self.roots = import_roots(self.cfg, self.repo)
        gitx.worktree_prune(self.repo)
        self.base_sha = resolve_base(self.repo, self.base)
        self.head_sha = gitx.rev_parse(self.repo, self.head or "HEAD")
        self.tmp = Path(tempfile.mkdtemp(prefix="lockstep-"))
        try:
            (self.tmp / "logs").mkdir()
            self.base_tree = self.tmp / "base"
            self.head_tree = self.repo
            if self.worktrees:
                gitx.worktree_add(self.repo, self.base_tree, self.base_sha)
                self._added.append(self.base_tree)
                if self.head is not None:
                    self.head_tree = self.tmp / "head"
                    gitx.worktree_add(self.repo, self.head_tree, self.head_sha)
                    self._added.append(self.head_tree)
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        for path in reversed(self._added):
            gitx.worktree_remove(self.repo, path)
        self._added.clear()
        gitx.worktree_prune(self.repo)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def import_root(self, side: str, root: str) -> Path:
        tree = self.base_tree if side == "base" else self.head_tree
        return tree if root == "." else tree / root

    def _head_source(self, path: str) -> str | None:
        if self.head is None:
            file = self.repo / path
            try:
                return file.read_text(encoding="utf-8", errors="surrogateescape")
            except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
                return None
        return gitx.show(self.repo, self.head_sha, path)

    def collect_changes(self) -> dict[str, FileChange]:
        """AC1.4: changed ``.py`` files under an import root, minus ``exclude``."""
        names = gitx.diff_names(self.repo, self.base_sha, self.head and self.head_sha)
        if self.head is None:
            names += [p for p in gitx.untracked(self.repo) if p not in names]
        self.changed_paths = names
        out: dict[str, FileChange] = {}
        for path in names:
            if not path.endswith(".py"):
                continue
            root = root_for(path, self.roots)
            if root is None or path_matches(path, self.cfg.exclude):
                continue
            module = module_name(path, root)
            if not module:
                continue
            base_src = gitx.show(self.repo, self.base_sha, path)
            head_src = self._head_source(path)
            if base_src == head_src:
                continue
            out[path] = FileChange(path, module, base_src, head_src)
        return out

    def scan(self) -> list[Entry]:
        return find_entries(self.collect_changes(), self.cfg.ignore)

    def test_sources(self) -> list[str]:
        """Test files of both versions, for the harvest (AC3.3)."""
        sources: list[str] = []
        for tree in (self.base_tree, self.head_tree):
            for rel in self.cfg.tests:
                folder = tree / rel
                if folder.is_file() and folder.suffix == ".py":
                    files = [folder]
                elif folder.is_dir():
                    files = sorted(folder.rglob("*.py"))
                else:
                    continue
                for file in files:
                    try:
                        sources.append(file.read_text(encoding="utf-8", errors="replace"))
                    except OSError:
                        continue
        return sources

    def dependencies_changed(self) -> bool:
        """AC5.6: a dependency file differs between base and head."""
        for path in self.changed_paths:
            name = path.rsplit("/", 1)[-1]
            if name in DEPENDENCY_FILES or (
                name.startswith("requirements") and name.endswith(".txt")
            ):
                return True
        return False


# ---------------------------------------------------------------------------
# The differential check (SPEC §6.8)

REJECTION_KINDS = ("timeout", "blocked", "crash", "too-large", "nondeterministic", "unpicklable")
# AC4.4: the most common rejection decides the skip reason; ties in this order.
SKIP_FOR_REJECTION = {
    "blocked": "side-effects",
    "timeout": "timeouts",
    "crash": "crashes",
    "unpicklable": "unpicklable-input",
    "too-large": "too-large",
}
MIN_EXAMPLES_FOR_SKIP = 20
MAX_NONDETERMINISTIC = 3


@dataclass
class Difference:
    call: str
    base: tuple[Any, ...]
    head: tuple[Any, ...]
    base_mutated: Any
    head_mutated: Any
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = field(default_factory=dict)


@dataclass
class Result:
    entry: Entry
    status: str  # changed | order-only | same | skipped
    reason: str | None = None
    detail: str | None = None
    examples: int = 0
    rejected: dict[str, int] = field(default_factory=lambda: dict.fromkeys(REJECTION_KINDS, 0))
    difference: Difference | None = None
    emitted_test: str | None = None
    no_test_reason: str | None = None
    seconds: float = 0.0

    @classmethod
    def skipped(cls, entry: Entry, reason: str, detail: str | None) -> Result:
        return cls(entry, "skipped", reason, detail)


@dataclass
class Report:
    base_ref: str
    base_sha: str
    head_ref: str
    head_sha: str
    head_worktree: bool
    settings: dict[str, Any]
    results: list[Result]
    warnings: list[str]
    seconds: float
    python: str = field(default_factory=platform.python_version)
    version: str = __version__

    @property
    def counts(self) -> dict[str, int]:
        counts = dict.fromkeys(("changed", "order-only", "same", "skipped"), 0)
        for r in self.results:
            counts[r.status] += 1
        return counts

    @property
    def verdict(self) -> str:
        c = self.counts
        if c["changed"]:
            return "changed"
        if c["order-only"]:
            return "order-only"
        if c["same"]:
            return "unchanged"
        return "nothing-checked"


class BehaviourChanged(AssertionError):
    """Raised inside the Hypothesis property for a confirmed difference."""


class _TooNondeterministic(BaseException):
    """Stops Hypothesis once a function has shown enough nondeterminism."""


def _hypothesis_settings(max_examples: int) -> Any:
    from hypothesis import HealthCheck, Phase, Verbosity, settings

    checks = [HealthCheck.too_slow, HealthCheck.filter_too_much, HealthCheck.data_too_large]
    large = getattr(HealthCheck, "large_base_example", None)
    if large is not None:
        checks.append(large)
    return settings(
        max_examples=max_examples,
        deadline=None,
        derandomize=True,
        database=None,
        phases=[Phase.explicit, Phase.generate, Phase.shrink],
        suppress_health_check=checks,
        report_multiple_bugs=False,
        verbosity=Verbosity.quiet,
        print_blob=False,
    )


def top_level_names(roots: list[Path]) -> list[str]:
    """Project top-level package and module names under the import roots."""
    names: set[str] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for child in root.iterdir():
            if child.name.startswith(".") or child.name in ("tests", "test"):
                continue
            if child.is_dir() and child.name.isidentifier() and any(child.rglob("*.py")):
                names.add(child.name)
            elif child.suffix == ".py" and child.stem.isidentifier():
                names.add(child.stem)
    return sorted(names)


def _unreachable(entry: Entry, side: str, error: str) -> str:
    return (
        f"{entry.module} imported in {side}, but {entry.qualname} isn't reachable "
        f"there by name (deleted or rebound at import time?): {error}"
    )


def check_function(
    entry: Entry,
    plan: Plan,
    pool: Pool,
    cfg: Config,
    top: list[str],
) -> Result:
    """The differential loop for one checkable function."""
    from hypothesis import example, given, reject
    from hypothesis.errors import Flaky, Unsatisfiable

    start = time.perf_counter()
    for side in ("base", "head"):
        reply = pool.load(side, entry.key, entry.module, entry.qualname, top)
        if not reply.get("ok"):
            kind = reply.get("kind", "import")
            detail = reply.get("error", "")
            if kind == "attribute":
                return Result.skipped(entry, "not-reachable", _unreachable(entry, side, detail))
            if kind == "root-mismatch":
                detail = f"root check failed: {detail}"
            return Result.skipped(entry, f"{side}-import-failed", detail)

    result = Result(entry, "same")
    tried = 0
    rejected: Counter[str] = Counter()
    order: list[Difference] = []
    changed: list[Difference] = []
    timeout = cfg.timeout

    def call(side: str, payload: bytes, seconds: float) -> dict[str, Any]:
        return pool.call(side, entry.key, payload, seconds)

    def repeats(first: dict[str, Any], again: dict[str, Any]) -> bool:
        a, b = first["outcome"], again["outcome"]
        if a[0] == b[0] == "timeout":
            return True
        verdict = compare_outcomes(
            a, first["mutated"], b, again["mutated"], cfg.exceptions, cfg.float_rel_tol
        )
        return verdict == SAME

    def prop(ex: dict[str, Any]) -> None:
        nonlocal tried
        tried += 1
        args, kwargs = plan.to_call(ex)
        try:
            payload = protocol.dumps_payload(args, kwargs)
        except protocol.PICKLE_ERRORS:
            rejected["unpicklable"] += 1
            reject()
        a = call("base", payload, timeout)
        b = call("head", payload, timeout)
        oa, ob = a["outcome"], b["outcome"]
        kinds = {oa[0], ob[0]}
        for special in ("unpicklable", "too-large"):
            if special in kinds:
                rejected[special] += 1
                reject()
        if not is_normal(oa) and not is_normal(ob):
            rejected[oa[0]] += 1
            reject()
        verdict = compare_outcomes(
            oa, a["mutated"], ob, b["mutated"], cfg.exceptions, cfg.float_rel_tol
        )
        if verdict == SAME:
            return
        diff = Difference(
            plan.render(args, kwargs), oa, ob, a["mutated"], b["mutated"], args, kwargs
        )
        if verdict == ORDER_ONLY:
            if not order:
                order.append(diff)
            return
        # Confirm (AC4.3, AC4.4): twice more on both sides, with twice the timeout
        # when one side wasn't normal.
        seconds = timeout if is_normal(oa) and is_normal(ob) else timeout * 2
        for _ in range(2):
            a2 = call("base", payload, seconds)
            b2 = call("head", payload, seconds)
            if not (repeats(a, a2) and repeats(b, b2)):
                rejected["nondeterministic"] += 1
                if rejected["nondeterministic"] >= MAX_NONDETERMINISTIC:
                    raise _TooNondeterministic
                reject()
        # Report the confirmed outcomes: for a timeout, the longer rerun.
        diff.base, diff.head = a2["outcome"], b2["outcome"]
        changed.append(diff)
        raise BehaviourChanged(diff.call)

    test: Any = given(plan.strategy)(prop)
    for ex in reversed(plan.examples):
        test = example(ex)(test)
    test = _hypothesis_settings(cfg.max_examples)(test)

    outcome: str | None = None
    try:
        test()
    except BehaviourChanged:
        outcome = "changed"
    except _TooNondeterministic:
        outcome = "nondeterministic"
    except Flaky:
        outcome = "nondeterministic"
    except Unsatisfiable:
        outcome = "unsatisfiable"
    except Exception as exc:
        if changed and isinstance(exc, AssertionError | ExceptionGroup):
            outcome = "changed"
        else:
            result = Result.skipped(entry, "cannot-build-inputs", f"{type(exc).__name__}: {exc}")
            result.seconds = time.perf_counter() - start
            return result

    total_rejected = sum(rejected.values())
    result.examples = tried - total_rejected
    result.rejected = {k: rejected.get(k, 0) for k in REJECTION_KINDS}
    if outcome == "changed" and changed:
        result.status = "changed"
        result.difference = changed[-1]
    elif outcome == "nondeterministic" or rejected["nondeterministic"] >= MAX_NONDETERMINISTIC:
        result.status, result.reason = "skipped", "nondeterministic"
        result.detail = "outcomes changed between identical runs"
    elif outcome == "unsatisfiable" or (
        tried >= MIN_EXAMPLES_FOR_SKIP and total_rejected * 2 > tried
    ):
        counts = {k: rejected.get(k, 0) for k in SKIP_FOR_REJECTION}
        kind = max(counts, key=lambda k: counts[k]) if any(counts.values()) else "blocked"
        result.status, result.reason = "skipped", SKIP_FOR_REJECTION[kind]
        result.detail = (
            f"{total_rejected} of {tried} examples were rejected ({kind} {counts[kind]})"
        )
    elif order:
        result.status = "order-only"
        result.difference = order[0]
    else:
        result.status = "same"
    result.seconds = time.perf_counter() - start
    return result


@contextlib.contextmanager
def _leave_no_trace(hypothesis_home: Path) -> Iterator[None]:
    """Write nothing into the user's checkout (AC1.3) while the parent imports head
    modules and runs Hypothesis: no ``__pycache__`` and no ``.hypothesis/``."""
    import hypothesis.configuration as hc

    saved_bytecode = sys.dont_write_bytecode
    saved_home = vars(hc).get("__hypothesis_home_directory")
    sys.dont_write_bytecode = True
    hc.set_hypothesis_home_dir(hypothesis_home)
    try:
        yield
    finally:
        sys.dont_write_bytecode = saved_bytecode
        hc.set_hypothesis_home_dir(saved_home)


class Checker:
    """Checks entries one at a time, owning the worker pools (one per import root)."""

    def __init__(self, run: Run, drop_foreign: bool = True) -> None:
        self.run = run
        self.drop_foreign = drop_foreign
        self.pools: dict[str, Pool] = {}
        self._sources: list[str] | None = None
        roots = [run.import_root(side, r) for side in ("head", "base") for r in run.roots]
        self.top = top_level_names(roots)
        self._saved_path = list(sys.path)

    @property
    def sources(self) -> list[str]:
        if self._sources is None:
            self._sources = self.run.test_sources()
        return self._sources

    def check_entry(self, entry: Entry) -> Result:
        if not entry.checkable:
            return Result.skipped(entry, entry.reason or "ignored", entry.detail)
        with _leave_no_trace(self.run.tmp / "hypothesis"):
            return self._check(entry)

    def _check(self, entry: Entry) -> Result:
        from pytest_lockstep.strategies import Skip, build_plan, import_head

        run = self.run
        root = root_for(entry.file, run.roots) or "."
        try:
            raw, owner = import_head(
                entry, run.import_root("head", root), self.top, self.drop_foreign
            )
            plan = build_plan(entry, raw, owner, self.sources)
        except Skip as skip:
            return Result.skipped(entry, skip.reason, skip.detail)
        if root not in self.pools:
            self.pools[root] = Pool(
                run.tmp / f"pool-{len(self.pools)}",
                {"base": run.import_root("base", root), "head": run.import_root("head", root)},
                run.cfg.env,
            )
        return check_function(entry, plan, self.pools[root], run.cfg, self.top)

    def close(self) -> None:
        for p in self.pools.values():
            p.close()
        self.pools.clear()
        sys.path[:] = self._saved_path


def build_report(run: Run, results: list[Result], seconds: float) -> Report:
    warnings = []
    if run.dependencies_changed():
        warnings.append(
            "Dependency files differ between base and head; both versions ran against "
            "the dependencies installed now."
        )
    cfg = run.cfg
    return Report(
        base_ref=run.base,
        base_sha=run.base_sha,
        head_ref=run.head or "(working tree)",
        head_sha=run.head_sha,
        head_worktree=run.head_is_worktree,
        settings={
            "max_examples": cfg.max_examples,
            "timeout": cfg.timeout,
            "exceptions": cfg.exceptions,
            "float_rel_tol": cfg.float_rel_tol,
        },
        results=results,
        warnings=warnings,
        seconds=seconds,
    )


def check(
    run: Run,
    entries: list[Entry] | None = None,
    plan_hook: Callable[[Entry], None] | None = None,
    drop_foreign: bool = True,
) -> Report:
    """Check every entry of the run, one function at a time in key order (AC4.7)."""
    started = time.perf_counter()
    cfg = run.cfg
    if entries is None:
        entries = run.scan()
    if cfg.functions:
        entries = [e for e in entries if any(fnmatch.fnmatchcase(e.key, g) for g in cfg.functions)]
    checker = Checker(run, drop_foreign)
    results: list[Result] = []
    try:
        for entry in sorted(entries, key=lambda e: e.key):
            if entry.checkable and time.perf_counter() - started > cfg.budget:
                results.append(
                    Result.skipped(entry, "budget", f"the {cfg.budget:g} s budget ran out")
                )
                continue
            if entry.checkable and plan_hook is not None:
                plan_hook(entry)
            results.append(checker.check_entry(entry))
    finally:
        checker.close()
    return build_report(run, results, time.perf_counter() - started)


def resolve_class(qualified: str) -> Any:
    """A class by qualified name, from modules already imported in this process."""
    parts = qualified.split(".")
    for i in range(len(parts) - 1, 0, -1):
        module = sys.modules.get(".".join(parts[:i]))
        if module is None:
            continue
        obj: Any = module
        try:
            for attr in parts[i:]:
                obj = getattr(obj, attr)
        except AttributeError:
            return None
        return obj
    return None

"""The run: base and head trees, the scan, and the differential loop per function."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType

from pytest_lockstep import gitx
from pytest_lockstep.changes import Entry, FileChange, find_entries, module_name
from pytest_lockstep.config import Config, import_roots, load, path_matches
from pytest_lockstep.errors import GitError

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

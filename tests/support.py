"""Helpers that build git repositories for tests, with stable SHAs."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent.parent / "src" / "pytest_lockstep" / "demo_fixture"

IDENTITY = {
    "GIT_AUTHOR_NAME": "Lockstep test",
    "GIT_AUTHOR_EMAIL": "test@lockstep.invalid",
    "GIT_COMMITTER_NAME": "Lockstep test",
    "GIT_COMMITTER_EMAIL": "test@lockstep.invalid",
}


def git_env(minute: int = 0) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(IDENTITY)
    date = f"2027-01-01T00:{minute:02d}:00Z"
    env["GIT_AUTHOR_DATE"] = date
    env["GIT_COMMITTER_DATE"] = date
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    return env


def git(repo: Path, *args: str, minute: int = 0) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=git_env(minute),
    )
    return out.stdout


def write_files(repo: Path, files: Mapping[str, str | None]) -> None:
    for rel, content in files.items():
        path = repo / rel
        if content is None:
            path.unlink(missing_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def make_repo(
    tmp_path: Path, commits: Sequence[Mapping[str, str | None]], name: str = "repo"
) -> Path:
    """Create a repo with one commit per mapping. A ``None`` value deletes the file."""
    repo = tmp_path / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    for minute, files in enumerate(commits):
        write_files(repo, files)
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "--allow-empty", "-m", f"commit {minute}", minute=minute)
    return repo


def fixture_files(part: str) -> dict[str, str]:
    root = FIXTURE / part
    return {
        str(p.relative_to(root))[: -len(".txt")]: p.read_text() for p in sorted(root.rglob("*.txt"))
    }


def make_demo_repo(tmp_path: Path, name: str = "demo") -> Path:
    """The demo repo of SPEC §12.1: base commit, then head commit."""
    base = {**fixture_files("common"), **fixture_files("base")}
    return make_repo(tmp_path, [base, fixture_files("head")], name=name)


def checkout_state(repo: Path) -> dict[str, str]:
    """Everything AC1.3 says Lockstep must leave untouched."""
    hooks = repo / ".git" / "hooks"
    return {
        "head": git(repo, "rev-parse", "HEAD"),
        "symbolic": git(repo, "symbolic-ref", "-q", "HEAD"),
        "index": git(repo, "ls-files", "-s"),
        "status": git(repo, "status", "--porcelain=v2", "--untracked-files=all"),
        "stash": git(repo, "stash", "list"),
        "refs": git(repo, "show-ref"),
        "hooks": "\n".join(sorted(p.name for p in hooks.iterdir())) if hooks.is_dir() else "",
        "config": (repo / ".git" / "config").read_text(),
        "worktrees": git(repo, "worktree", "list", "--porcelain"),
    }

"""Every git process Lockstep runs goes through this module (SPEC §6.1)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from pytest_lockstep.errors import GitError

TIMEOUT = 60.0
_DROP = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


def git_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """The parent's environment minus repo-steering variables, plus safe settings."""
    env = {k: v for k, v in os.environ.items() if k not in _DROP}
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"})
    if extra:
        env.update(extra)
    return env


def run(
    repo: Path,
    *args: str,
    check: bool = True,
    extra_env: dict[str, str] | None = None,
    config: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[bytes]:
    """Run ``git -C <repo> <args>`` and return the completed process."""
    cfg: list[str] = []
    for item in config:
        cfg += ["-c", item]
    cmd = ["git", *cfg, "-C", str(repo), *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            env=git_env(extra_env),
            timeout=TIMEOUT,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError("git is not installed or not on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(f"git {' '.join(args)} timed out after {TIMEOUT:.0f} s") from exc
    if check and proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip()
        raise GitError(f"git {' '.join(args)} failed: {msg}")
    return proc


def _out(proc: subprocess.CompletedProcess[bytes]) -> str:
    return proc.stdout.decode("utf-8", "surrogateescape").strip()


def toplevel(cwd: Path) -> Path:
    proc = run(cwd, "rev-parse", "--show-toplevel", check=False)
    if proc.returncode != 0:
        raise GitError(f"not a git repository: {cwd}")
    return Path(_out(proc))


def rev_parse(repo: Path, ref: str) -> str:
    proc = run(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)
    if proc.returncode != 0:
        raise GitError(f"not a commit: {ref!r}")
    return _out(proc)


def ref_exists(repo: Path, ref: str) -> bool:
    proc = run(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)
    return proc.returncode == 0


def merge_base(repo: Path, a: str, b: str) -> str | None:
    proc = run(repo, "merge-base", a, b, check=False)
    return _out(proc) if proc.returncode == 0 else None


def diff_names(repo: Path, base: str, head: str | None) -> list[str]:
    """Paths that differ between ``base`` and ``head`` (the working tree when None)."""
    args = ["diff", "--name-only", "-z", "--no-renames", base]
    if head is not None:
        args.append(head)
    proc = run(repo, *args)
    return [p for p in proc.stdout.decode("utf-8", "surrogateescape").split("\0") if p]


def untracked(repo: Path) -> list[str]:
    proc = run(repo, "ls-files", "--others", "--exclude-standard", "-z")
    return [p for p in proc.stdout.decode("utf-8", "surrogateescape").split("\0") if p]


def show(repo: Path, sha: str, path: str) -> str | None:
    """The file at ``sha:path``, or None when it doesn't exist there."""
    proc = run(repo, "show", f"{sha}:{path}", check=False)
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8", "surrogateescape")


def worktree_add(repo: Path, path: Path, sha: str) -> None:
    run(
        repo,
        "worktree",
        "add",
        "--detach",
        "--quiet",
        str(path),
        sha,
        extra_env={"GIT_LFS_SKIP_SMUDGE": "1"},
        config=("core.hooksPath=/dev/null",),
    )


def worktree_remove(repo: Path, path: Path) -> None:
    run(repo, "worktree", "remove", "--force", str(path), check=False)


def worktree_prune(repo: Path) -> None:
    run(repo, "worktree", "prune", check=False)


def worktree_list(repo: Path) -> str:
    return _out(run(repo, "worktree", "list", "--porcelain"))


def init_repo(path: Path) -> None:
    run(path, "init", "--quiet", "-b", "main")


def commit_all(repo: Path, message: str, identity: dict[str, str]) -> None:
    run(repo, "add", "-A", extra_env=identity)
    run(
        repo,
        "commit",
        "--quiet",
        "--no-verify",
        "--no-gpg-sign",
        "-m",
        message,
        extra_env=identity,
        config=("core.hooksPath=/dev/null",),
    )

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tests.support import git, make_demo_repo


def run_fixture_tests(tree: Path) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, PYTHONPATH=str(tree / "src"), PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_fixture_tests_pass_on_both_versions(tmp_path: Path) -> None:
    repo = make_demo_repo(tmp_path)
    head = run_fixture_tests(repo)
    assert "3 passed" in head.stdout, head.stdout + head.stderr
    base = tmp_path / "base"
    git(repo, "worktree", "add", "--detach", "-q", str(base), "HEAD~1")
    try:
        result = run_fixture_tests(base)
        assert "3 passed" in result.stdout, result.stdout + result.stderr
        assert "-cents if negative" in (base / "src/shop/pricing.py").read_text()
    finally:
        git(repo, "worktree", "remove", "--force", str(base))

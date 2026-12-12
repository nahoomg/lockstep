"""SPEC §12.2: the end-to-end check of the demo fixture. Runs in CI on every Python."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from pytest_lockstep.cli import main
from tests.support import checkout_state, git, make_demo_repo


def lockstep(repo: Path, *args: str) -> int:
    cwd = Path.cwd()
    os.chdir(repo)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return main(list(args))
    finally:
        os.chdir(cwd)


def run_pytest(tests: Path, tree: Path) -> str:
    env = dict(os.environ, PYTHONPATH=str(tree / "src"), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tests)],
        cwd=tests,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stdout + proc.stderr


def without_seconds(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: without_seconds(v) for k, v in value.items() if k != "seconds"}
    if isinstance(value, list):
        return [without_seconds(v) for v in value]
    return value


def emitted_tests_pass_on_base_and_fail_on_head(repo: Path, emitted: Path, tmp: Path) -> None:
    base = tmp / "base-tree"
    git(repo, "worktree", "add", "--detach", "-q", str(base), "HEAD~1")
    try:
        on_base = run_pytest(emitted, base)
        assert "2 passed" in on_base, on_base
    finally:
        git(repo, "worktree", "remove", "--force", str(base))
    on_head = run_pytest(emitted, repo)
    assert "2 failed" in on_head, on_head


def test_e2e_demo_fixture(tmp_path: Path, no_orphans: list[int]) -> None:
    # 1. Build the fixture repo.
    repo = make_demo_repo(tmp_path)
    # 2. Snapshot the checkout.
    before = checkout_state(repo)
    # 3. Run the check.
    emitted = tmp_path / "emitted"
    r1, r2 = tmp_path / "r1.json", tmp_path / "r2.json"
    args = ["check", "--base", "HEAD~1", "--head", "HEAD", "--emit-tests", str(emitted)]
    code = lockstep(repo, *args, "--write", f"json={r1}")
    # 4. AC4.2's verdicts, the counts, the verdict and exit code 1.
    report = json.loads(r1.read_text())
    assert code == 1
    assert report["verdict"] == "changed"
    assert report["counts"] == {"changed": 2, "order-only": 0, "same": 1, "skipped": 0}
    statuses = {f["key"]: f["status"] for f in report["functions"]}
    assert statuses == {
        "shop.cart:cart_total": "changed",
        "shop.pricing:format_price": "same",
        "shop.pricing:parse_price": "changed",
    }
    # 5. The emitted tests pass on base and fail on head (AC7.3).
    assert sorted(p.name for p in emitted.iterdir()) == [
        "test_lockstep_shop_cart.py",
        "test_lockstep_shop_pricing.py",
    ]
    emitted_tests_pass_on_base_and_fail_on_head(repo, emitted, tmp_path)
    # 6. The checkout is unchanged, and only the main worktree is listed.
    assert checkout_state(repo) == before
    assert len(git(repo, "worktree", "list").splitlines()) == 1
    # 7. A second run reports the same, apart from timings (AC4.6).
    assert lockstep(repo, *args, "--write", f"json={r2}") == 1
    assert without_seconds(json.loads(r2.read_text())) == without_seconds(report)
    # 8. no_orphans checks that every worker is gone.


def test_ac7_3_emitted_tests_pass_on_base_fail_on_head(
    tmp_path: Path, no_orphans: list[int]
) -> None:
    repo = make_demo_repo(tmp_path)
    emitted = tmp_path / "emitted"
    assert (
        lockstep(repo, "check", "--base", "HEAD~1", "--head", "HEAD", "--emit-tests", str(emitted))
        == 1
    )
    emitted_tests_pass_on_base_and_fail_on_head(repo, emitted, tmp_path)


def test_ac4_6_two_runs_report_the_same_json(tmp_path: Path, no_orphans: list[int]) -> None:
    repo = make_demo_repo(tmp_path)
    paths = [tmp_path / "a.json", tmp_path / "b.json"]
    for path in paths:
        lockstep(repo, "check", "--base", "HEAD~1", "--head", "HEAD", "--write", f"json={path}")
    first, second = (without_seconds(json.loads(p.read_text())) for p in paths)
    assert first == second


def test_ac1_3_check_leaves_checkout_untouched(tmp_path: Path, no_orphans: None) -> None:
    """A real `check` of the working tree runs head code in the parent (to read hints)
    and runs Hypothesis there, so neither may write bytecode or `.hypothesis/` into the
    checkout. Ignored files count too: `.hypothesis/` gitignores itself."""
    repo = make_demo_repo(tmp_path)
    before = checkout_state(repo)
    env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
    env.pop("HYPOTHESIS_STORAGE_DIRECTORY", None)
    proc = subprocess.run(
        [sys.executable, "-m", "pytest_lockstep", "check", "--base", "HEAD~1"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1, proc.stderr
    assert checkout_state(repo) == before

from __future__ import annotations

from pathlib import Path

import pytest

from pytest_lockstep.demo import build_repo
from tests.support import git, write_files

pytest_plugins = ["pytester"]
FLAGS = (
    "--lockstep",
    "--lockstep-base",
    "HEAD~1",
    "-o",
    "pythonpath=src",
    "-p",
    "no:cacheprovider",
)


def workers_rooted_in(folder: Path) -> list[int]:
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if b"pytest_lockstep.worker" in cmd and str(folder).encode() in b" ".join(cmd):
            found.append(int(entry.name))
    return found


def test_ac8_1_inactive_without_flag(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        test_modules="""
        import sys

        def test_only_the_plugin_is_loaded():
            loaded = sorted(m for m in sys.modules if m.startswith("pytest_lockstep"))
            assert loaded == ["pytest_lockstep", "pytest_lockstep.plugin"], loaded
        """
    )
    result = pytester.runpytest_subprocess("-p", "no:cacheprovider")
    result.assert_outcomes(passed=1)
    assert "lockstep::" not in result.stdout.str()


def test_ac8_2_items_per_entry(pytester: pytest.Pytester, no_orphans: list[int]) -> None:
    build_repo(pytester.path)
    result = pytester.runpytest_subprocess(*FLAGS, "-v")
    result.assert_outcomes(passed=4, failed=2)
    out = result.stdout.str()
    assert "lockstep::shop.pricing:format_price PASSED" in out
    assert "lockstep::shop.pricing:parse_price FAILED" in out
    assert "lockstep::shop.cart:cart_total FAILED" in out
    assert "parse_price(text='-0')" in out
    assert "before: returned 0" in out


def test_ac8_2_skipped_items_show_reason(pytester: pytest.Pytester, no_orphans: list[int]) -> None:
    build_repo(pytester.path)
    write_files(
        pytester.path, {"src/shop/pricing.py": "async def parse_price(text):\n    return 1\n"}
    )
    git(pytester.path, "commit", "-qam", "make it async", minute=9)
    result = pytester.runpytest_subprocess(*FLAGS, "-rs", "--ignore", "tests")
    result.assert_outcomes(skipped=2)  # parse_price is async; format_price was removed
    out = result.stdout.str()
    assert "async" in out
    assert "SKIPPED" in out


def test_ac8_2_order_only_warns(pytester: pytest.Pytester, no_orphans: list[int]) -> None:
    pytester.makepyfile(**{"src/om/__init__.py": ""})
    write_files(
        pytester.path,
        {"src/om/m.py": "def f(x: int) -> dict[str, int]:\n    return {'a': x, 'b': 1}\n"},
    )
    git(pytester.path, "init", "-q", "-b", "main")
    git(pytester.path, "add", "-A")
    git(pytester.path, "commit", "-qm", "base")
    write_files(
        pytester.path,
        {"src/om/m.py": "def f(x: int) -> dict[str, int]:\n    return {'b': 1, 'a': x}\n"},
    )
    git(pytester.path, "commit", "-qam", "head", minute=1)
    result = pytester.runpytest_subprocess(*FLAGS, "--lockstep-max-examples", "20", "-W", "default")
    result.assert_outcomes(passed=1, warnings=1)
    assert "LockstepOrderWarning" in result.stdout.str()


def test_ac8_3_k_selects_lockstep_items(pytester: pytest.Pytester, no_orphans: list[int]) -> None:
    build_repo(pytester.path)
    result = pytester.runpytest_subprocess(*FLAGS, "-k", "format_price")
    result.assert_outcomes(passed=2, deselected=4)  # the repo's test_format_price and the item
    result = pytester.runpytest_subprocess(*FLAGS, "-m", "lockstep")
    result.assert_outcomes(passed=1, failed=2, deselected=3)


def test_ac8_3_session_cleanup_leaves_no_orphans(
    pytester: pytest.Pytester, no_orphans: list[int]
) -> None:
    build_repo(pytester.path)
    before = git(pytester.path, "worktree", "list")
    emit = pytester.path / "emitted"
    result = pytester.runpytest_subprocess(*FLAGS, "--lockstep-emit", str(emit))
    result.assert_outcomes(passed=4, failed=2)
    assert workers_rooted_in(pytester.path) == []
    assert git(pytester.path, "worktree", "list") == before
    assert sorted(p.name for p in emit.iterdir()) == [
        "test_lockstep_shop_cart.py",
        "test_lockstep_shop_pricing.py",
    ]

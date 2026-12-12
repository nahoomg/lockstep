from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from pytest_lockstep.cli import main
from pytest_lockstep.engine import Run
from tests.support import checkout_state, git, make_demo_repo, make_repo, write_files


def scan_json(
    repo: Path, *args: str, capsys: pytest.CaptureFixture[str]
) -> list[dict[str, object]]:
    cwd = Path.cwd()
    os.chdir(repo)
    try:
        assert main(["scan", "--json", *args]) == 0
    finally:
        os.chdir(cwd)
    out: list[dict[str, object]] = json.loads(capsys.readouterr().out)
    return out


def test_ac1_1_auto_base_uses_merge_base(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, [{"src/m.py": "def f():\n    return 1\n"}])
    first = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "switch", "-q", "-c", "feature")
    write_files(repo, {"src/m.py": "def f():\n    return 2\n"})
    git(repo, "commit", "-qam", "change", minute=5)
    git(repo, "switch", "-q", "main")
    write_files(repo, {"src/other.py": "x = 1\n"})
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "main moves on", minute=6)
    git(repo, "switch", "-q", "feature")
    with Run(repo, worktrees=False) as run:
        assert run.base_sha == first
    # origin/HEAD wins over main when it exists
    git(repo, "update-ref", "refs/remotes/origin/HEAD", "main")
    with Run(repo, worktrees=False) as run:
        assert run.base_sha == first


def test_ac1_1_no_auto_base_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_repo(tmp_path, [{"a.py": "x = 1\n"}])
    git(repo, "branch", "-m", "trunk")
    os.chdir(repo)
    assert main(["scan"]) == 3
    assert "pass --base" in capsys.readouterr().err


def test_ac1_1_bad_ref_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_demo_repo(tmp_path)
    os.chdir(repo)
    assert main(["scan", "--base", "no-such-ref"]) == 3
    assert "no-such-ref" in capsys.readouterr().err


def test_not_a_repository_exits_3(tmp_path: Path) -> None:
    os.chdir(tmp_path)
    assert main(["scan"]) == 3


def test_ac1_2_worktrees_removed_after_error(tmp_path: Path) -> None:
    repo = make_demo_repo(tmp_path)
    before = git(repo, "worktree", "list")
    seen: list[Path] = []
    with pytest.raises(RuntimeError), Run(repo, base="HEAD~1", head="HEAD") as run:
        seen += [run.tmp, run.base_tree, run.head_tree]
        assert run.base_tree.is_dir() and run.head_tree.is_dir()
        assert not run.base_tree.is_relative_to(repo)
        assert len(git(repo, "worktree", "list").splitlines()) == 3
        raise RuntimeError("boom")
    assert git(repo, "worktree", "list") == before
    assert not any(p.exists() for p in seen)


def test_ac1_2_worktrees_removed_after_sigterm(tmp_path: Path) -> None:
    repo = make_demo_repo(tmp_path)
    before = git(repo, "worktree", "list")
    script = textwrap.dedent(
        f"""
        import signal, sys, time
        from pathlib import Path
        from pytest_lockstep.cli import _sigterm
        from pytest_lockstep.engine import Run
        signal.signal(signal.SIGTERM, _sigterm)
        with Run(Path({str(repo)!r}), base="HEAD~1", head="HEAD") as run:
            print(run.tmp, flush=True)
            time.sleep(60)
        """
    )
    proc = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    assert proc.stdout is not None
    tmp = Path(proc.stdout.readline().strip())
    assert tmp.is_dir()
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(timeout=30) == 128 + signal.SIGTERM
    assert not tmp.exists()
    assert git(repo, "worktree", "list") == before


def test_ac1_3_checkout_untouched(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_demo_repo(tmp_path)
    write_files(repo, {"src/shop/cart.py": "def cart_total():\n    return 0\n", "notes.txt": "x"})
    git(repo, "add", "notes.txt")
    git(repo, "stash", "push", "-q", "-m", "keep")
    write_files(repo, {"src/shop/pricing.py": "def parse_price(text):\n    return 1\n"})
    before = checkout_state(repo)
    scan_json(repo, "--base", "HEAD~1", capsys=capsys)
    with Run(repo, base="HEAD~1", head="HEAD") as run:
        run.scan()
    with Run(repo, base="HEAD~1") as run:
        run.scan()
    assert checkout_state(repo) == before


def test_ac1_4_new_and_removed_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_repo(
        tmp_path,
        [
            {
                "src/pkg/__init__.py": "",
                "src/pkg/old.py": "def gone():\n    return 1\n",
                "tests/test_x.py": "def test_a():\n    pass\n",
                "README.md": "a",
            },
            {
                "src/pkg/old.py": None,
                "src/pkg/new.py": "def fresh():\n    return 2\n",
                "tests/test_x.py": "def test_b():\n    pass\n",
                "README.md": "b",
            },
        ],
    )
    write_files(repo, {"src/pkg/untracked.py": "def loose():\n    return 3\n"})
    entries = scan_json(repo, "--base", "HEAD~1", capsys=capsys)
    got = {(e["key"], e["status"], e["reason"]) for e in entries}
    assert got == {
        ("pkg.old:gone", "removed", "removed"),
        ("pkg.new:fresh", "new", "new"),
        ("pkg.untracked:loose", "new", "new"),
    }


def test_ac1_5_docstring_comment_and_format_edits_ignored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = 'def f(a, b):\n    """Old doc."""\n    return a + b\n\n\ndef g():\n    """Doc."""\n'
    after = (
        "def f(a,\n      b):\n    '''New doc.'''\n    # a comment\n    return (a +\n"
        "            b)\n\n\ndef g():\n    pass\n"
    )
    repo = make_repo(tmp_path, [{"m.py": before}, {"m.py": after}])
    assert scan_json(repo, "--base", "HEAD~1", "--head", "HEAD", capsys=capsys) == []


def test_ac1_6_dependent_of_changed_module_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    v1 = (
        "import re\n_RATE = 2\n\n\ndef helper(x):\n    return x + 1\n\n\n"
        "def uses_rate(x):\n    return x * _RATE\n\n\n"
        "def uses_helper(x):\n    return helper(x)\n\n\n"
        "def untouched(x):\n    return x\n\n\ndef second_level(x):\n    return uses_helper(x)\n"
    )
    v2 = v1.replace("_RATE = 2", "_RATE = 3").replace("x + 1", "x + 2")
    repo = make_repo(tmp_path, [{"m.py": v1}, {"m.py": v2}])
    entries = {
        e["key"]: e for e in scan_json(repo, "--base", "HEAD~1", "--head", "HEAD", capsys=capsys)
    }
    assert set(entries) == {"m:helper", "m:uses_rate", "m:uses_helper"}
    assert entries["m:helper"]["status"] == "changed"
    assert entries["m:uses_rate"]["status"] == "dependent"
    assert entries["m:uses_rate"]["detail"] == "uses `_RATE`, which changed"
    assert entries["m:uses_helper"]["detail"] == "uses `helper`, which changed"
    assert entries["m:uses_rate"]["reason"] is None


REASON_CASES = {
    "async": ("async def f():\n    return 1\n", "async def f():\n    return 2\n", "m:f"),
    "generator": ("def f():\n    yield 1\n", "def f():\n    yield 2\n", "m:f"),
    "property": (
        "class C:\n    @property\n    def p(self):\n        return 1\n",
        "class C:\n    @property\n    def p(self):\n        return 2\n",
        "m:C.p",
    ),
    "nested": (
        "def f():\n    def g():\n        return 1\n    return g\n",
        "def f():\n    def g():\n        return 2\n    return g\n",
        "m:f.<locals>.g",
    ),
    "overload": (
        "from typing import overload\n@overload\ndef f(x: int) -> int: ...\n",
        "from typing import overload\n@overload\ndef f(x: int) -> str: ...\n",
        "m:f",
    ),
    "signature-changed": ("def f(a):\n    return a\n", "def f(a, b=1):\n    return a\n", "m:f"),
    "new": ("x = 1\n", "x = 1\n\n\ndef f():\n    return 1\n", "m:f"),
    "removed": ("def f():\n    return 1\n", "x = 1\n", "m:f"),
    "ignored": ("def f():\n    return 1\n", "def f():\n    return 2\n", "m:f"),
    "syntax-error": ("def f():\n    return 1\n", "def f(:\n    return 2\n", "m:f"),
}


@pytest.mark.parametrize("reason", sorted(REASON_CASES))
def test_ac1_7_checkability_reasons(
    reason: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before, after, key = REASON_CASES[reason]
    files: dict[str, str | None] = {"m.py": before}
    if reason == "ignored":
        files["pyproject.toml"] = '[tool.lockstep]\nignore = ["m:f*"]\n'
    repo = make_repo(tmp_path, [files, {"m.py": after}])
    entries = {
        e["key"]: e for e in scan_json(repo, "--base", "HEAD~1", "--head", "HEAD", capsys=capsys)
    }
    assert entries[key]["reason"] == reason
    assert entries[key]["detail"]


def test_ac1_8_scan_demo_repo(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_demo_repo(tmp_path)
    os.chdir(repo)
    assert main(["scan", "--base", "HEAD~1", "--head", "HEAD"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "src/shop/cart.py:13  shop.cart:cart_total  changed  checkable",
        "src/shop/pricing.py:17  shop.pricing:format_price  changed  checkable",
        "src/shop/pricing.py:8  shop.pricing:parse_price  changed  checkable",
    ]
    entries = scan_json(repo, "--base", "HEAD~1", "--head", "HEAD", capsys=capsys)
    assert [sorted(e) for e in entries] == [
        sorted(["key", "file", "line", "status", "reason", "detail"])
    ] * 3


def test_ac6_2_src_layout_default(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    flat = make_repo(
        tmp_path,
        [{"pkg/m.py": "def f():\n    return 1\n"}, {"pkg/m.py": "def f():\n    return 2\n"}],
        name="flat",
    )
    assert [e["key"] for e in scan_json(flat, "--base", "HEAD~1", capsys=capsys)] == ["pkg.m:f"]
    src = make_repo(
        tmp_path,
        [
            {"src/pkg/m.py": "def f():\n    return 1\n", "tools/t.py": "def t():\n    return 1\n"},
            {"src/pkg/m.py": "def f():\n    return 2\n", "tools/t.py": "def t():\n    return 2\n"},
        ],
        name="srclayout",
    )
    assert [e["key"] for e in scan_json(src, "--base", "HEAD~1", capsys=capsys)] == ["pkg.m:f"]

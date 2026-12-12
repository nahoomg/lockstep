from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

from pytest_lockstep import demo
from pytest_lockstep.cli import main


def test_ac9_1_demo_prints_report(
    capsys: pytest.CaptureFixture[str], no_orphans: list[int]
) -> None:
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Lockstep ")
    assert "CHANGED  shop.pricing:parse_price" in out
    assert "parse_price(text='-0')" in out
    assert out.rstrip().endswith(demo.YOUR_TURN)
    assert "demo repo is in" not in out


def test_ac9_1_keep_leaves_the_repo(
    capsys: pytest.CaptureFixture[str], no_orphans: list[int]
) -> None:
    import shutil

    assert main(["demo", "--keep"]) == 0
    match = re.search(r"The demo repo is in (\S+)", capsys.readouterr().out)
    assert match is not None
    repo = Path(match.group(1))
    try:
        assert (repo / "src" / "shop" / "pricing.py").is_file()
        assert (repo / ".git").is_dir()
    finally:
        shutil.rmtree(repo.parent)


def test_demo_repo_has_stable_shas(tmp_path: Path) -> None:
    from tests.support import git

    a = demo.build_repo(tmp_path / "a")
    b = demo.build_repo(tmp_path / "b")
    assert git(a, "rev-parse", "HEAD") == git(b, "rev-parse", "HEAD")
    assert git(a, "log", "--format=%s").splitlines() == [demo.HEAD_MESSAGE, demo.BASE_MESSAGE]


def test_ac9_2_demo_exit_codes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], no_orphans: list[int]
) -> None:
    monkeypatch.setattr(demo, "reproduced", lambda report: False)
    assert main(["demo"]) == 4
    assert "the demo didn't reproduce; please open an issue" in capsys.readouterr().err
    monkeypatch.setattr(demo.shutil, "which", lambda name: None)
    assert main(["demo"]) == 3


def test_ac9_3_demo_under_60_seconds(
    capsys: pytest.CaptureFixture[str], no_orphans: list[int]
) -> None:
    start = time.monotonic()
    assert main(["demo"]) == 0
    assert time.monotonic() - start < 60

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest_lockstep

ROOT = Path(__file__).resolve().parent.parent


def test_version_matches_pyproject() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert pytest_lockstep.__version__ == project["version"]


def test_release_notes_exist_for_a_release_version() -> None:
    """release.yml takes the GitHub release notes from this version's CHANGELOG section."""
    version = pytest_lockstep.__version__
    changelog = (ROOT / "CHANGELOG.md").read_text()
    if version.startswith("0."):
        assert "## [Unreleased]" in changelog
    else:
        assert f"## [{version}] - " in changelog

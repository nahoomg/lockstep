from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]


@pytest.fixture(autouse=True)
def _restore_cwd() -> Iterator[None]:
    cwd = Path.cwd()
    yield
    os.chdir(cwd)

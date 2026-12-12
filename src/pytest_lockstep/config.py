"""``[tool.lockstep]`` parsing and validation (SPEC §4.2, AC6.1, AC6.2)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from pytest_lockstep.errors import UsageError

FAIL_ON = ("changed", "order", "never")
EXCEPTIONS = ("type", "message", "any")


@dataclass(frozen=True)
class Config:
    paths: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ("tests/**", "**/test_*.py", "**/*_test.py", "**/conftest.py")
    tests: tuple[str, ...] = ("tests",)
    max_examples: int = 200
    timeout: float = 2.0
    budget: float = 300.0
    fail_on: str = "changed"
    exceptions: str = "type"
    float_rel_tol: float = 1e-9
    env: tuple[str, ...] = ()
    ignore: tuple[str, ...] = ()
    functions: tuple[str, ...] = field(default=(), metadata={"cli_only": True})

    def with_overrides(self, **overrides: Any) -> Config:
        clean = {k: v for k, v in overrides.items() if v is not None}
        cfg = replace(self, **clean)
        _check_values(cfg)
        return cfg


_LISTS = {"paths", "exclude", "tests", "env", "ignore"}
_INTS = {"max_examples"}
_FLOATS = {"timeout", "budget", "float_rel_tol"}
_CHOICES = {"fail_on": FAIL_ON, "exceptions": EXCEPTIONS}


def _check_values(cfg: Config) -> None:
    if cfg.max_examples < 1:
        raise UsageError("max_examples must be at least 1")
    if cfg.timeout <= 0:
        raise UsageError("timeout must be positive")
    if cfg.budget <= 0:
        raise UsageError("budget must be positive")
    if cfg.float_rel_tol < 0:
        raise UsageError("float_rel_tol must not be negative")
    for key, choices in _CHOICES.items():
        if getattr(cfg, key) not in choices:
            raise UsageError(f"{key} must be one of {', '.join(choices)}")


def parse(table: dict[str, Any]) -> Config:
    """Validate a ``[tool.lockstep]`` table. Unknown keys and wrong types exit 2."""
    known = {f.name for f in fields(Config) if not f.metadata.get("cli_only")}
    values: dict[str, Any] = {}
    for key, value in table.items():
        if key not in known:
            raise UsageError(f"unknown key in [tool.lockstep]: {key!r}")
        if key in _LISTS:
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise UsageError(f"[tool.lockstep] {key} must be a list of strings")
            values[key] = tuple(value)
        elif key in _INTS:
            if isinstance(value, bool) or not isinstance(value, int):
                raise UsageError(f"[tool.lockstep] {key} must be an integer")
            values[key] = value
        elif key in _FLOATS:
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise UsageError(f"[tool.lockstep] {key} must be a number")
            values[key] = float(value)
        else:
            if not isinstance(value, str):
                raise UsageError(f"[tool.lockstep] {key} must be a string")
            values[key] = value
    cfg = Config(**values)
    _check_values(cfg)
    return cfg


def load(repo: Path) -> Config:
    """Read ``[tool.lockstep]`` from ``<repo>/pyproject.toml``, if there is one."""
    path = repo / "pyproject.toml"
    if not path.is_file():
        return Config()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise UsageError(f"cannot parse {path}: {exc}") from exc
    tool = data.get("tool", {})
    table = tool.get("lockstep", {}) if isinstance(tool, dict) else {}
    if not isinstance(table, dict):
        raise UsageError("[tool.lockstep] must be a table")
    return parse(table)


def import_roots(cfg: Config, repo: Path) -> tuple[str, ...]:
    """Import roots relative to the repo (AC6.2): ``src`` if it exists, else ``.``."""
    if cfg.paths:
        return tuple(_norm(p) for p in cfg.paths)
    return ("src",) if (repo / "src").is_dir() else (".",)


def _norm(path: str) -> str:
    p = path.strip().strip("/")
    while p.startswith("./"):
        p = p[2:]
    return p or "."


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """A path glob where ``**`` crosses directories and ``*`` doesn't."""
    out = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def path_matches(path: str, globs: tuple[str, ...]) -> bool:
    return any(glob_to_regex(g).match(path) for g in globs)

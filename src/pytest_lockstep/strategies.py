"""Hypothesis strategies for one function's arguments (SPEC §6.6).

The parent imports head modules here to read hints and build inputs. It never
calls the function itself; workers do that.
"""

from __future__ import annotations

import importlib
import inspect
import os
import sys
import typing
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hypothesis import strategies as st

from pytest_lockstep.canon import safe_repr
from pytest_lockstep.changes import Entry
from pytest_lockstep.harvest import Harvest, Param, harvest
from pytest_lockstep.worker import root_mismatches

DIGIT_EXTRAS = "0123456789-+., "
TEXT_MAX = 12


class Skip(Exception):
    """A function that can't be checked, with a reason code from SPEC §6.3."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


@dataclass
class Plan:
    """How to generate and send arguments for one function."""

    entry: Entry
    kind: str  # function | method | classmethod | staticmethod
    names: list[str]
    positional_only: list[str]
    defaults: dict[str, Any]
    strategy: st.SearchStrategy[dict[str, Any]]
    examples: list[dict[str, Any]] = field(default_factory=list)
    harvest: Harvest = field(default_factory=Harvest)

    def to_call(self, ex: dict[str, Any]) -> tuple[tuple[Any, ...], dict[str, Any]]:
        args: list[Any] = []
        if self.kind == "method":
            args.append(ex["self"])
        later = set(self.positional_only)
        for name in self.positional_only:
            later.discard(name)
            if name in ex:
                args.append(ex[name])
            elif any(n in ex for n in later):
                args.append(self.defaults[name])
            else:
                break
        kwargs = {n: ex[n] for n in self.names if n in ex and n not in self.positional_only}
        return tuple(args), kwargs

    def render(self, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
        """The call as Python source, for reports."""
        name = self.entry.qualname
        if self.kind in ("function", "classmethod", "staticmethod"):
            name = name.rsplit(".", 1)[-1] if self.kind == "function" else name
        parts = [safe_repr(a) for a in args] + [f"{k}={safe_repr(v)}" for k, v in kwargs.items()]
        return f"{name}({', '.join(parts)})"


def _under(path: str | None, root: Path) -> bool:
    if not path:
        return True
    real = os.path.realpath(path)
    base = os.path.realpath(root)
    return real == base or real.startswith(base + os.sep)


def prepare_imports(root: Path, top: Iterable[str], drop_foreign: bool = True) -> None:
    """Put ``root`` first on sys.path and drop project modules from other trees."""
    text = str(root)
    while text in sys.path:
        sys.path.remove(text)
    sys.path.insert(0, text)
    if drop_foreign:
        tops = list(top)
        for name, mod in list(sys.modules.items()):
            if any(name == t or name.startswith(t + ".") for t in tops) and not _under(
                getattr(mod, "__file__", None), root
            ):
                del sys.modules[name]
    importlib.invalidate_caches()


def import_head(
    entry: Entry, root: Path, top: list[str], drop_foreign: bool = True
) -> tuple[Any, Any]:
    """Import the head function. Returns (function or descriptor, owning class or None)."""
    prepare_imports(root, top, drop_foreign)
    try:
        module = importlib.import_module(entry.module)
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        raise Skip("head-import-failed", f"{type(exc).__name__}: {exc}") from None
    bad = root_mismatches(str(root), top)
    if bad:
        raise Skip("head-import-failed", f"loaded outside {root}: {', '.join(bad)}")
    owner: Any = None
    obj: Any = module
    parts = entry.qualname.split(".")
    try:
        for part in parts[:-1]:
            obj = getattr(obj, part)
        owner = obj if inspect.isclass(obj) else None
        raw = inspect.getattr_static(obj, parts[-1])
    except AttributeError as exc:
        raise Skip(
            "not-reachable",
            f"{entry.module} imported, but {entry.qualname} isn't reachable by name "
            f"(deleted or rebound at import time?): {exc}",
        ) from None
    return raw, owner


def _kind(raw: Any, owner: Any) -> tuple[str, Any]:
    if owner is None:
        return "function", raw
    if isinstance(raw, staticmethod):
        return "staticmethod", raw.__func__
    if isinstance(raw, classmethod):
        return "classmethod", raw.__func__
    return "method", raw


def _check_buildable(strategy: st.SearchStrategy[Any], what: object) -> None:
    try:
        strategy.validate()
        # Resolve lazy strategies such as from_type and builds now, not mid-run.
        _ = strategy.is_empty
        inner = getattr(strategy, "wrapped_strategy", None)
        if inner is not None:
            _ = inner.is_empty
    except Exception as exc:
        raise Skip("cannot-build-inputs", f"can't build {what!r}: {exc}") from None


def text_alphabet(pool: Iterable[Any]) -> str | None:
    """AC3.4: the characters of the pool's strings, plus digit extras if any has a digit."""
    chars = {c for v in pool if isinstance(v, str) for c in v}
    if any(c.isdigit() for c in chars):
        chars |= set(DIGIT_EXTRAS)
    return "".join(sorted(chars)) or None


def _type_name(hint: Any) -> str:
    return getattr(hint, "__qualname__", None) or repr(hint)


def build_plan(entry: Entry, raw: Any, owner: Any, test_sources: Iterable[str] = ()) -> Plan:
    """Strategies for one function (AC3.1-AC3.5)."""
    kind, fn = _kind(raw, owner)
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError) as exc:
        raise Skip("cannot-build-inputs", f"no signature: {exc}") from None
    try:
        hints = typing.get_type_hints(fn)
    except Exception as exc:
        raise Skip("unresolvable-hints", f"{type(exc).__name__}: {exc}") from None

    params = [
        p
        for p in sig.parameters.values()
        if p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
    ]
    first: str | None = None
    if kind in ("method", "classmethod") and params:
        first = params[0].name
    harvest_params = [
        Param(
            p.name,
            positional=p.kind != inspect.Parameter.KEYWORD_ONLY,
            keyword=p.kind != inspect.Parameter.POSITIONAL_ONLY,
            required=p.default is inspect.Parameter.empty,
        )
        for p in params
    ]
    found = harvest(
        test_sources,
        entry.qualname.rsplit(".", 1)[-1],
        harvest_params,
        skip_first_on_attribute=first is not None,
    )

    # A decorated function reports the signature of what it wraps (functools.wraps),
    # but the wrapper may name its parameters differently: `def wrapper(text, *args)`
    # rejects the keyword `integer_text`. Callers pass these positionally, so we do too.
    wrapped = hasattr(fn, "__wrapped__")
    strategies: dict[str, st.SearchStrategy[Any]] = {}
    defaults: dict[str, Any] = {}
    names: list[str] = []
    positional_only: list[str] = []
    for p in params:
        if p.name == first:
            continue
        if p.default is not inspect.Parameter.empty:
            defaults[p.name] = p.default
        hint = hints.get(p.name)
        pool = found.pools.get(p.name, [])
        if hint is None:
            if p.default is not inspect.Parameter.empty:
                continue  # keeps its default
            if not pool:
                raise Skip(
                    "no-hints", f"parameter {p.name!r} has no type hint and no harvested values"
                )
            strat: st.SearchStrategy[Any] = st.sampled_from(pool)
        else:
            options: list[st.SearchStrategy[Any]] = []
            if pool:
                options.append(st.sampled_from(pool))
            alphabet = text_alphabet(pool) if hint is str else None
            if alphabet:
                options.append(st.text(alphabet=alphabet, max_size=TEXT_MAX))
            try:
                from_type = st.from_type(hint)
            except Exception as exc:
                raise Skip(
                    "cannot-build-inputs", f"can't build {_type_name(hint)}: {exc}"
                ) from None
            _check_buildable(from_type, hint)
            options.append(from_type)
            strat = st.one_of(*options) if len(options) > 1 else options[0]
        strategies[p.name] = strat
        names.append(p.name)
        if p.kind == inspect.Parameter.POSITIONAL_ONLY or (
            wrapped and p.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD
        ):
            positional_only.append(p.name)

    if kind == "method":
        self_strategy = st.builds(owner)
        _check_buildable(self_strategy, owner)
        strategies = {"self": self_strategy, **strategies}

    examples: list[dict[str, Any]] = []
    if kind != "method":
        for raw_example in found.examples:
            example = {}
            for name in names:
                if name in raw_example:
                    example[name] = raw_example[name]
                elif name in defaults:
                    example[name] = defaults[name]
                else:
                    break
            else:
                examples.append(example)
    return Plan(
        entry=entry,
        kind=kind,
        names=names,
        positional_only=positional_only,
        defaults=defaults,
        strategy=st.fixed_dictionaries(strategies),
        examples=examples,
        harvest=found,
    )

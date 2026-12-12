"""Literal arguments harvested from test sources (SPEC §6.6.2, AC3.3). Pure."""

from __future__ import annotations

import ast
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

MAX_EXAMPLES = 50
MAX_POOL = 100


@dataclass(frozen=True)
class Param:
    """One parameter as the harvest needs it."""

    name: str
    positional: bool  # can be passed positionally
    keyword: bool  # can be passed by keyword
    required: bool


@dataclass
class Harvest:
    examples: list[dict[str, Any]] = field(default_factory=list)
    pools: dict[str, list[Any]] = field(default_factory=dict)

    def add_to_pool(self, name: str, value: Any) -> None:
        pool = self.pools.setdefault(name, [])
        if len(pool) >= MAX_POOL:
            return
        marker = (type(value), repr(value))
        if all((type(v), repr(v)) != marker for v in pool):
            pool.append(value)


def _literal(node: ast.expr) -> tuple[bool, Any]:
    try:
        return True, ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return False, None


def _calls(tree: ast.AST, name: str) -> Iterable[tuple[ast.Call, bool]]:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == name:
            yield node, False
        elif isinstance(func, ast.Attribute) and func.attr == name:
            yield node, True


def harvest(
    sources: Iterable[str],
    name: str,
    params: Sequence[Param],
    skip_first_on_attribute: bool = False,
) -> Harvest:
    """Collect explicit examples and value pools for calls to ``name``.

    ``params`` are the head signature's parameters in order, including ``self``
    or ``cls`` for methods (``skip_first_on_attribute``), but never ``*args`` or
    ``**kwargs``.
    """
    result = Harvest()
    by_name = {p.name: p for p in params if p.keyword}
    seen_examples: set[str] = set()
    for source in sources:
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError):
            continue
        for call, is_attribute in _calls(tree, name):
            positional = [p for p in params if p.positional]
            if skip_first_on_attribute and is_attribute and positional:
                positional = positional[1:]
            mapped: dict[str, tuple[bool, Any]] = {}
            for param, arg in zip(positional, _until_starred(call.args), strict=False):
                mapped[param.name] = _literal(arg)
            for kw in call.keywords:
                if kw.arg is None or kw.arg not in by_name:
                    continue
                mapped[kw.arg] = _literal(kw.value)
            for pname, (ok, value) in mapped.items():
                if ok:
                    result.add_to_pool(pname, value)
            skipped = {params[0].name} if skip_first_on_attribute and params else set()
            required = [p.name for p in params if p.required and p.name not in skipped]
            if (
                any(isinstance(a, ast.Starred) for a in call.args)
                or any(kw.arg is None for kw in call.keywords)
                or not all(r in mapped and mapped[r][0] for r in required)
                or (skip_first_on_attribute and not is_attribute)
            ):
                continue
            example = {k: v for k, (ok, v) in mapped.items() if ok}
            marker = repr(sorted((k, type(v).__name__, repr(v)) for k, v in example.items()))
            if marker in seen_examples or len(result.examples) >= MAX_EXAMPLES:
                continue
            seen_examples.add(marker)
            result.examples.append(example)
    return result


def _until_starred(args: list[ast.expr]) -> list[ast.expr]:
    out = []
    for arg in args:
        if isinstance(arg, ast.Starred):
            break
        out.append(arg)
    return out

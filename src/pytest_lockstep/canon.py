"""Canonical value trees and the comparison rules of SPEC §6.7. Standard library only.

A tree is made of leaves (``None``, ``int``, ``str``, ``bytes``) and tagged tuples
whose first item names the node. Lists appear only inside tagged nodes.
"""

from __future__ import annotations

import dataclasses
import enum
import math
import os
import re
import types
from pathlib import Path
from typing import Any

MAX_DEPTH = 50
MAX_NODES = 100_000

SAME = "same"
ORDER_ONLY = "order-only"
CHANGED = "changed"
_RANK = {SAME: 0, ORDER_ONLY: 1, CHANGED: 2}

NORMAL_KINDS = ("return", "raise")

_ADDRESS = re.compile(r" at 0x[0-9a-fA-F]+")
_OPAQUE = (
    type,
    types.FunctionType,
    types.BuiltinFunctionType,
    types.MethodType,
    types.ModuleType,
    types.CodeType,
    types.FrameType,
    types.GeneratorType,
)


class TooLarge(Exception):
    def __init__(self, nodes: int) -> None:
        super().__init__(f"more than {MAX_NODES} nodes")
        self.nodes = nodes


def qualified_name(tp: type) -> str:
    return f"{tp.__module__}.{tp.__qualname__}"


def worst(*results: str) -> str:
    return max(results, key=_RANK.__getitem__, default=SAME)


def safe_repr(value: object) -> str:
    """repr() that never raises and drops memory addresses, which differ between
    workers and between runs (`<engine object at 0x7f..>` becomes `<engine object>`)."""
    try:
        text = repr(value)
    except Exception as exc:  # a user __repr__ can raise anything
        text = f"<repr raised {type(exc).__name__}>"
    return _ADDRESS.sub("", text)


def _public_attrs(value: object) -> list[tuple[str, object]] | None:
    names: dict[str, object] = {}
    has = False
    try:
        d = object.__getattribute__(value, "__dict__")
    except AttributeError:
        d = None
    if isinstance(d, dict):
        has = True
        names.update({k: v for k, v in d.items() if isinstance(k, str)})
    for klass in type(value).__mro__:
        slots = klass.__dict__.get("__slots__")
        if slots is None:
            continue
        has = True
        for slot in (slots,) if isinstance(slots, str) else slots:
            if slot in ("__dict__", "__weakref__") or slot in names:
                continue
            try:
                names[slot] = object.__getattribute__(value, slot)
            except AttributeError:
                continue
    if not has:
        return None
    return sorted((k, v) for k, v in names.items() if not k.startswith("_"))


ROOT_PLACEHOLDER = "<root>"
CWD_PLACEHOLDER = "<cwd>"
Paths = tuple[tuple[str, str], ...]


def _forms(path: str) -> set[str]:
    forms = {path.rstrip(os.sep), os.path.realpath(path)}
    # Only absolute, non-trivial paths: never rewrite "/" or a relative name.
    return {f for f in forms if Path(f).is_absolute() and len(f) > 1}


def worker_paths(root: str | None, cwd: str | None = None) -> Paths:
    """The paths a worker replaces in values, longest first: its root (`<root>`) and
    its working directory, which is also its HOME and TMPDIR (`<cwd>`)."""
    pairs = [(f, ROOT_PLACEHOLDER) for f in _forms(root or "")] if root else []
    if cwd:
        pairs += [(f, CWD_PLACEHOLDER) for f in _forms(cwd)]
    return tuple(sorted(pairs, key=lambda p: len(p[0]), reverse=True))


def strip_paths(text: str, paths: Paths) -> str:
    """Replace the worker's own paths in a string. Base and head run from different
    worktrees and different working directories, so a value holding one (`__file__`,
    a captured frame, a path resolved against the cwd) would differ for that reason
    alone."""
    for form, placeholder in paths:
        if form in text:
            text = text.replace(form, placeholder)
    return text


class _Builder:
    def __init__(self, max_depth: int, max_nodes: int, paths: Paths = ()) -> None:
        self.max_depth = max_depth
        self.max_nodes = max_nodes
        self.nodes = 0
        self.path: set[int] = set()
        self.paths = paths

    def _repr(self, value: object) -> str:
        return strip_paths(safe_repr(value), self.paths)

    def build(self, value: object, depth: int = 0) -> Any:
        self.nodes += 1
        if self.nodes > self.max_nodes:
            raise TooLarge(self.nodes)
        if depth > self.max_depth:
            return ("too-deep",)
        if value is None:
            return None
        if isinstance(value, bool):
            return ("bool", value)
        if isinstance(value, enum.Enum):
            return ("enum", qualified_name(type(value)), value.name)
        if isinstance(value, int):
            return int(value)
        if isinstance(value, float):
            return ("float", "nan" if math.isnan(value) else float(value))
        if isinstance(value, complex):
            return ("complex", self.build(value.real, depth + 1), self.build(value.imag, depth + 1))
        if isinstance(value, str):
            return strip_paths(str(value), self.paths) if self.paths else str(value)
        if isinstance(value, bytes | bytearray | memoryview):
            return bytes(value)
        if isinstance(value, _OPAQUE):
            return ("repr", qualified_name(type(value)), self._repr(value))
        ident = id(value)
        if ident in self.path:
            return ("cycle",)
        self.path.add(ident)
        try:
            return self._container(value, depth)
        finally:
            self.path.discard(ident)

    def _container(self, value: object, depth: int) -> Any:
        tp = type(value)
        d = depth + 1
        if isinstance(value, list | tuple):
            return (qualified_name(tp), [self.build(v, d) for v in value])
        if isinstance(value, set | frozenset):
            items = [self.build(v, d) for v in value]
            return ("set", sorted(items, key=repr))
        if tp.__module__.split(".")[0] == "numpy" and hasattr(value, "tolist"):
            dtype = str(getattr(value, "dtype", ""))
            shape = tuple(getattr(value, "shape", ()))
            return ("ndarray", dtype, list(shape), self.build(value.tolist(), d))
        if isinstance(value, BaseException):
            return ("exc", qualified_name(tp), self.build(tuple(value.args), d))
        if isinstance(value, dict) or (
            callable(getattr(value, "items", None)) and hasattr(value, "keys")
        ):
            try:
                pairs = list(value.items())  # type: ignore[attr-defined]
            except Exception:
                return ("repr", qualified_name(tp), self._repr(value))
            return ("dict", [[self.build(k, d), self.build(v, d)] for k, v in pairs])
        if dataclasses.is_dataclass(value) and not isinstance(value, type):
            fields = [
                [f.name, self.build(getattr(value, f.name, None), d)]
                for f in dataclasses.fields(value)
                if f.compare
            ]
            return ("obj", qualified_name(tp), fields)
        attrs = _public_attrs(value)
        if attrs is not None:
            return ("obj", qualified_name(tp), [[k, self.build(v, d)] for k, v in attrs])
        return ("repr", qualified_name(tp), self._repr(value))


def canonical(
    value: object, max_depth: int = MAX_DEPTH, max_nodes: int = MAX_NODES, paths: Paths = ()
) -> Any:
    """The canonical tree of a value. Raises TooLarge past ``max_nodes``. Strings and
    reprs have the worker's ``paths`` replaced (see worker_paths)."""
    return _Builder(max_depth, max_nodes, paths).build(value)


def _floats(a: Any, b: Any, rel_tol: float) -> bool:
    if a == "nan" or b == "nan":
        return bool(a == b)
    return math.isclose(a, b, rel_tol=rel_tol, abs_tol=0.0)


def _same_tree(a: Any, b: Any, rel_tol: float) -> bool:
    return compare_trees(a, b, rel_tol) == SAME


def _compare_dict(a: list[Any], b: list[Any], rel_tol: float) -> str:
    if len(a) != len(b):
        return CHANGED
    if all(_same_tree(ka, kb, rel_tol) for (ka, _), (kb, _) in zip(a, b, strict=True)):
        return worst(
            *(compare_trees(va, vb, rel_tol) for (_, va), (_, vb) in zip(a, b, strict=True))
        )
    remaining = list(b)
    results = [ORDER_ONLY]
    for ka, va in a:
        for i, (kb, vb) in enumerate(remaining):
            if _same_tree(ka, kb, rel_tol):
                results.append(compare_trees(va, vb, rel_tol))
                del remaining[i]
                break
        else:
            return CHANGED
    return worst(*results)


def compare_trees(a: Any, b: Any, rel_tol: float = 1e-9) -> str:
    """``same``, ``order-only`` or ``changed`` for two canonical trees."""
    if isinstance(a, tuple) and isinstance(b, tuple):
        if not a or not b or a[0] != b[0] or len(a) != len(b):
            return CHANGED
        if a[0] == "float":
            return SAME if _floats(a[1], b[1], rel_tol) else CHANGED
        if a[0] == "dict":
            return _compare_dict(a[1], b[1], rel_tol)
        return worst(*(compare_trees(x, y, rel_tol) for x, y in zip(a[1:], b[1:], strict=True)))
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return CHANGED
        return worst(*(compare_trees(x, y, rel_tol) for x, y in zip(a, b, strict=True)))
    if type(a) is not type(b):
        return CHANGED
    return SAME if a == b else CHANGED


def is_normal(outcome: tuple[Any, ...]) -> bool:
    return outcome[0] in NORMAL_KINDS


def compare_outcomes(
    a: tuple[Any, ...],
    a_mutated: Any,
    b: tuple[Any, ...],
    b_mutated: Any,
    exceptions: str = "type",
    rel_tol: float = 1e-9,
) -> str:
    """Compare two call outcomes and their argument mutations (SPEC §6.7)."""
    if a[0] != b[0]:
        return CHANGED
    kind = a[0]
    if kind == "return":
        result = compare_trees(a[1], b[1], rel_tol)
    elif kind == "raise":
        if exceptions == "any":
            result = SAME
        elif exceptions == "message":
            result = SAME if (a[1], a[2]) == (b[1], b[2]) else CHANGED
        else:
            result = SAME if a[1] == b[1] else CHANGED
    else:
        result = SAME if a == b else CHANGED
    if a_mutated is None and b_mutated is None:
        mutation = SAME
    elif a_mutated is None or b_mutated is None:
        mutation = CHANGED
    else:
        mutation = compare_trees(a_mutated, b_mutated, rel_tol)
    return worst(result, mutation)


def _short_type(qualified: str) -> str:
    if qualified.startswith("builtins."):
        return qualified[len("builtins.") :]
    return qualified.rsplit(".", 1)[-1]


def render(tree: Any) -> str:
    """A tree as Python-like source, for reports."""
    if tree is None or isinstance(tree, int | str | bytes):
        return repr(tree)
    if isinstance(tree, list):
        return ", ".join(render(t) for t in tree)
    if not isinstance(tree, tuple) or not tree:
        return repr(tree)
    tag = tree[0]
    if tag == "bool":
        return repr(tree[1])
    if tag == "float":
        return "nan" if tree[1] == "nan" else repr(tree[1])
    if tag == "complex":
        return f"complex({render(tree[1])}, {render(tree[2])})"
    if tag == "dict":
        return "{" + ", ".join(f"{render(k)}: {render(v)}" for k, v in tree[1]) + "}"
    if tag == "set":
        return "{" + render(tree[1]) + "}" if tree[1] else "set()"
    if tag == "enum":
        return f"{_short_type(tree[1])}.{tree[2]}"
    if tag == "obj":
        fields = ", ".join(f"{k}={render(v)}" for k, v in tree[2])
        return f"{_short_type(tree[1])}({fields})"
    if tag == "exc":
        return f"{_short_type(tree[1])}({render(tree[2][1])})"
    if tag == "ndarray":
        return f"array({render(tree[3])}, dtype={tree[1]})"
    if tag == "repr":
        return str(tree[2])
    if tag in ("cycle", "too-deep"):
        return "..."
    if tag == "too-large":
        return "<too large>"
    items = tree[1] if len(tree) > 1 and isinstance(tree[1], list) else []
    if tag == "builtins.list":
        return "[" + render(items) + "]"
    if tag == "builtins.tuple":
        inner = render(items)
        return f"({inner},)" if len(items) == 1 else f"({inner})"
    return f"{_short_type(tag)}([{render(items)}])"


def describe(outcome: tuple[Any, ...]) -> str:
    """One outcome in words: ``returned 0`` or ``raised ValueError('x')``."""
    kind = outcome[0]
    if kind == "return":
        return f"returned {render(outcome[1])}"
    if kind == "raise":
        return f"raised {_short_type(outcome[1])}({outcome[2]!r})"
    if kind == "timeout":
        return f"timed out after {outcome[1]:g} s"
    if kind == "blocked":
        return f"was blocked ({outcome[1]})"
    if kind == "crash":
        return f"crashed (exit code {outcome[1]})"
    if kind == "too-large":
        return f"returned a result too large to compare ({outcome[1]})"
    return str(outcome)

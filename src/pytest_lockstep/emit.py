"""Regression tests that pin the base behaviour (SPEC §4.6, AC7.1-AC7.3). Pure.

Callers pass in a class resolver; this module never imports or writes anything.
"""

from __future__ import annotations

import ast
import dataclasses
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pytest_lockstep import __version__
from pytest_lockstep.canon import SAME, compare_outcomes
from pytest_lockstep.engine import Result

LINE = 100
Resolver = Callable[[str], Any]


class NotEmittable(Exception):
    pass


@dataclass
class _Imports:
    names: dict[str, set[str]] = field(default_factory=dict)
    pytest: bool = False

    def add(self, module: str, name: str) -> None:
        self.names.setdefault(module, set()).add(name)

    def lines(self) -> list[str]:
        out = ["import pytest", ""] if self.pytest else []
        for module in sorted(self.names):
            out.append(f"from {module} import {', '.join(sorted(self.names[module]))}")
        return out


def _literal_ok(value: Any) -> str | None:
    try:
        text = repr(value)
        back = ast.literal_eval(text)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None
    if type(back) is not type(value) or back != value:
        return None
    return text


def _default_dataclass_repr(value: Any) -> bool:
    cls = type(value)
    shown = ", ".join(
        f"{f.name}={getattr(value, f.name)!r}" for f in dataclasses.fields(value) if f.repr
    )
    try:
        return repr(value) == f"{cls.__qualname__}({shown})"
    except Exception:
        return False


def value_source(value: Any, imports: _Imports) -> str:
    """Source for a live value, or NotEmittable."""
    if value is None or isinstance(value, bool | int | str | bytes):
        return repr(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise NotEmittable(f"{value!r} isn't a literal")
        return repr(value)
    if type(value) is list:
        return "[" + ", ".join(value_source(v, imports) for v in value) + "]"
    if type(value) is tuple:
        inner = ", ".join(value_source(v, imports) for v in value)
        return f"({inner},)" if len(value) == 1 else f"({inner})"
    if type(value) is dict:
        pairs = (
            f"{value_source(k, imports)}: {value_source(v, imports)}" for k, v in value.items()
        )
        return "{" + ", ".join(pairs) + "}"
    if type(value) is set:
        if not value:
            return "set()"
        literal = _literal_ok(value)
        if literal is None:
            raise NotEmittable("a set that isn't a literal")
        return literal
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        cls = type(value)
        fields = dataclasses.fields(value)
        if not all(f.init for f in fields) or not _default_dataclass_repr(value):
            raise NotEmittable(f"{cls.__qualname__} has no default dataclass repr")
        top = cls.__qualname__.split(".")[0]
        if "<locals>" in cls.__qualname__:
            raise NotEmittable(f"{cls.__qualname__} is a local class")
        imports.add(cls.__module__, top)
        args = ", ".join(
            f"{f.name}={value_source(getattr(value, f.name), imports)}" for f in fields
        )
        return f"{cls.__qualname__}({args})"
    literal = _literal_ok(value)
    if literal is None:
        raise NotEmittable(f"a {type(value).__name__} value isn't a literal")
    return literal


_LEAF_TYPES = {int: "int", str: "str", bytes: "bytes"}


def tree_source(tree: Any, imports: _Imports, resolve: Resolver) -> tuple[str, str]:
    """(source, type expression) for a canonical tree from the base worker."""
    if tree is None:
        return "None", "type(None)"
    if type(tree) in _LEAF_TYPES:
        return repr(tree), _LEAF_TYPES[type(tree)]
    if not isinstance(tree, tuple) or not tree:
        raise NotEmittable("an unknown value")
    tag = tree[0]
    if tag == "bool":
        return repr(tree[1]), "bool"
    if tag == "float":
        if tree[1] == "nan" or not math.isfinite(tree[1]):
            raise NotEmittable("a non-finite float")
        return repr(tree[1]), "float"
    if tag in ("builtins.list", "builtins.tuple"):
        items = [tree_source(t, imports, resolve)[0] for t in tree[1]]
        if tag == "builtins.list":
            return "[" + ", ".join(items) + "]", "list"
        inner = ", ".join(items)
        return (f"({inner},)" if len(items) == 1 else f"({inner})"), "tuple"
    if tag == "dict":
        pairs = [
            f"{tree_source(k, imports, resolve)[0]}: {tree_source(v, imports, resolve)[0]}"
            for k, v in tree[1]
        ]
        return "{" + ", ".join(pairs) + "}", "dict"
    if tag == "set":
        if not tree[1]:
            return "set()", "set"
        return "{" + ", ".join(tree_source(t, imports, resolve)[0] for t in tree[1]) + "}", "set"
    if tag == "obj":
        cls = resolve(tree[1])
        if not isinstance(cls, type) or not dataclasses.is_dataclass(cls):
            raise NotEmittable(f"{tree[1]} isn't an importable dataclass")
        fields = dataclasses.fields(cls)
        names = [name for name, _ in tree[2]]
        if [f.name for f in fields] != names or not all(f.init for f in fields):
            raise NotEmittable(f"{tree[1]} has fields the test can't rebuild")
        if "<locals>" in cls.__qualname__:
            raise NotEmittable(f"{cls.__qualname__} is a local class")
        imports.add(cls.__module__, cls.__qualname__.split(".")[0])
        args = ", ".join(f"{n}={tree_source(v, imports, resolve)[0]}" for n, v in tree[2])
        return f"{cls.__qualname__}({args})", cls.__qualname__
    raise NotEmittable(f"a {tag} value isn't a literal")


# The canonical tree merges these types (SPEC §6.7), so the base value may be any of
# them: `type(result) is int` would fail on base for an int subclass, and `is set` for
# a frozenset. Each check still rejects what the comparison rejects (True for 1, 1.0
# for 1).
_FAMILIES = {
    "int": "isinstance(result, int) and not isinstance(result, bool)",
    "float": "isinstance(result, float)",
    "str": "isinstance(result, str)",
    "bytes": "isinstance(result, bytes | bytearray | memoryview)",
    "set": "isinstance(result, set | frozenset)",
}


def _type_check(type_expr: str) -> str:
    return _FAMILIES.get(type_expr, f"type(result) is {type_expr}")


def _call_parts(result: Result, imports: _Imports) -> tuple[str, list[str]]:
    """(call target, rendered arguments). A method's test needs ``self`` to be emittable."""
    diff = result.difference
    if diff is None:
        raise NotEmittable("there is no counterexample")
    e = result.entry
    parts = e.qualname.split(".")
    args = list(diff.args)
    imports.add(e.module, parts[0])
    target = e.qualname
    if len(parts) > 1 and args:
        cls = type(args[0])
        if cls.__module__ == e.module and cls.__qualname__ == ".".join(parts[:-1]):
            target = f"{value_source(args.pop(0), imports)}.{parts[-1]}"
    rendered = [value_source(a, imports) for a in args]
    rendered += [f"{k}={value_source(v, imports)}" for k, v in diff.kwargs.items()]
    return target, rendered


def _wrap(prefix: str, target: str, args: list[str], indent: str) -> list[str]:
    one = f"{indent}{prefix}{target}({', '.join(args)})"
    if len(one) <= LINE or not args:
        return [one]
    return [f"{indent}{prefix}{target}("] + [f"{indent}    {a}," for a in args] + [f"{indent})"]


def test_function(result: Result, imports: _Imports, resolve: Resolver) -> list[str]:
    """One test pinning the base outcome, or NotEmittable."""
    diff = result.difference
    if diff is None:
        raise NotEmittable("there is no counterexample")
    same_outcome = compare_outcomes(diff.base, None, diff.head, None) == SAME
    if same_outcome:
        raise NotEmittable("the difference is only in how the arguments were mutated")
    target, args = _call_parts(result, imports)
    name = "test_" + result.entry.qualname.replace(".", "_") + "_matches_base"
    lines = [f"def {name}() -> None:"]
    kind = diff.base[0]
    if kind == "return":
        expected, type_expr = tree_source(diff.base[1], imports, resolve)
        lines += _wrap("result = ", target, args, "    ")
        if expected == "None":
            lines.append("    assert result is None")
        elif type_expr == "dict":
            # The comparison takes any mapping as a dict (SPEC §6.7).
            lines.append(f"    assert dict(result.items()) == {expected}")
        else:
            lines.append(f"    assert {_type_check(type_expr)}")
            lines.append(f"    assert result == {expected}")
    elif kind == "raise":
        module, _, exc_name = diff.base[1].rpartition(".")
        if not exc_name.isidentifier() or not module:
            raise NotEmittable(f"can't import {diff.base[1]}")
        if module != "builtins":
            imports.add(module, exc_name)
        imports.pytest = True
        lines.append(f"    with pytest.raises({exc_name}) as excinfo:")
        lines += _wrap("", target, args, "        ")
        lines.append(f"    assert type(excinfo.value) is {exc_name}")
    else:
        raise NotEmittable(f"the base outcome was {kind}")
    return lines


def file_name(module: str) -> str:
    return f"test_lockstep_{module.replace('.', '_')}.py"


def emit_tests(
    results: list[Result], base_sha: str, resolve: Resolver
) -> tuple[dict[str, str], dict[str, tuple[str | None, str | None]]]:
    """(file name -> source, key -> (file name, None) or (None, reason))."""
    by_module: dict[str, list[Result]] = {}
    for r in results:
        if r.status == "changed":
            by_module.setdefault(r.entry.module, []).append(r)
    files: dict[str, str] = {}
    status: dict[str, tuple[str | None, str | None]] = {}
    for module, module_results in sorted(by_module.items()):
        imports = _Imports()
        bodies: list[list[str]] = []
        for r in sorted(module_results, key=lambda r: r.entry.key):
            trial = _Imports(dict((k, set(v)) for k, v in imports.names.items()), imports.pytest)
            try:
                body = test_function(r, trial, resolve)
            except NotEmittable as exc:
                status[r.entry.key] = (None, str(exc))
                continue
            imports = trial
            bodies.append(body)
            status[r.entry.key] = (file_name(module), None)
        if not bodies:
            continue
        lines = [
            f"# Generated by Lockstep {__version__} from base {base_sha[:7]}.",
            "# These tests pin the behaviour from before the change. "
            "If the change was intended, update or delete them on purpose.",
            "",
            *imports.lines(),
        ]
        for body in bodies:
            lines += ["", "", *body]
        files[file_name(module)] = "\n".join(lines) + "\n"
    return files, status

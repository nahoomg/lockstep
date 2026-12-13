from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings

from pytest_lockstep.changes import Entry
from pytest_lockstep.engine import Run
from pytest_lockstep.harvest import MAX_EXAMPLES, MAX_POOL, Param, harvest
from pytest_lockstep.strategies import Plan, Skip, build_plan, import_head, text_alphabet
from tests.support import make_repo

_counter = [0]


def plan_for(tmp_path: Path, source: str, qualname: str, tests: list[str] | None = None) -> Plan:
    _counter[0] += 1
    pkg = f"inputs_pkg_{_counter[0]}"
    root = tmp_path / "root"
    (root / pkg).mkdir(parents=True)
    (root / pkg / "__init__.py").write_text(textwrap.dedent(source))
    entry = Entry(f"{pkg}:{qualname}", pkg, qualname, f"{pkg}/__init__.py", 1, "changed")
    raw, owner = import_head(entry, root, [pkg])
    return build_plan(entry, raw, owner, tests or [])


def draw(plan: Plan, n: int = 30) -> list[dict[str, Any]]:
    seen: list[dict[str, Any]] = []

    @settings(max_examples=n, database=None, derandomize=True, deadline=None)
    @given(plan.strategy)
    def collect(ex: dict[str, Any]) -> None:
        seen.append(ex)

    collect()
    return seen


def test_ac3_1_default_kept_without_hint(tmp_path: Path) -> None:
    plan = plan_for(tmp_path, "def f(a: int, b=5, c: int = 2):\n    return a\n", "f")
    assert plan.names == ["a", "c"]
    assert plan.defaults == {"b": 5, "c": 2}
    assert all(set(ex) == {"a", "c"} for ex in draw(plan))


def test_ac3_1_no_hints_skips(tmp_path: Path) -> None:
    with pytest.raises(Skip) as info:
        plan_for(tmp_path, "def f(a, b: int):\n    return a\n", "f")
    assert info.value.reason == "no-hints"
    assert "'a'" in info.value.detail
    plan = plan_for(
        tmp_path, "def f(a, b: int):\n    return a\n", "f", ["f('x', 1)\nf(a='y', b=2)\n"]
    )
    assert {ex["a"] for ex in draw(plan)} <= {"x", "y"}


def test_ac3_1_varargs_never_generated(tmp_path: Path) -> None:
    plan = plan_for(tmp_path, "def f(a: int, *args: int, k: int, **kw: int):\n    return a\n", "f")
    assert plan.names == ["a", "k"]
    ex = draw(plan, 5)[0]
    args, kwargs = plan.to_call(ex)
    assert args == ()
    assert set(kwargs) == {"a", "k"}


def test_positional_only_sent_positionally(tmp_path: Path) -> None:
    plan = plan_for(tmp_path, "def f(a: int, /, b: int):\n    return a\n", "f")
    args, kwargs = plan.to_call({"a": 1, "b": 2})
    assert args == (1,)
    assert kwargs == {"b": 2}


CLASS_SOURCE = """
from dataclasses import dataclass


@dataclass
class Cart:
    total: int

    def add(self, x: int) -> int:
        return self.total + x

    @classmethod
    def make(cls, total: int) -> "Cart":
        return cls(total)

    @staticmethod
    def double(x: int) -> int:
        return 2 * x
"""


def test_ac3_2_method_self_from_builds(tmp_path: Path) -> None:
    plan = plan_for(tmp_path, CLASS_SOURCE, "Cart.add", ["c.add(3)\n"])
    assert plan.kind == "method"
    assert plan.names == ["x"]
    assert plan.examples == []  # self can't come from a literal
    assert plan.harvest.pools == {"x": [3]}
    ex = draw(plan, 5)[0]
    assert type(ex["self"]).__name__ == "Cart"
    args, kwargs = plan.to_call(ex)
    assert args == (ex["self"],)
    assert set(kwargs) == {"x"}


def test_ac3_2_classmethod_and_staticmethod(tmp_path: Path) -> None:
    make = plan_for(tmp_path, CLASS_SOURCE, "Cart.make")
    assert make.kind == "classmethod"
    assert make.names == ["total"]
    double = plan_for(tmp_path, CLASS_SOURCE, "Cart.double", ["Cart.double(4)\n"])
    assert double.kind == "staticmethod"
    assert double.names == ["x"]
    assert double.examples == [{"x": 4}]
    assert all(set(ex) == {"x"} for ex in draw(double, 5))


def test_ac3_3_harvest_examples_and_pools() -> None:
    params = [
        Param("self", True, True, True),
        Param("a", True, True, True),
        Param("b", True, True, False),
    ]
    source = textwrap.dedent(
        """
        obj.f(1, b=2)
        obj.f(3)
        f(None, 4, b=[5])
        obj.f(x, b=6)
        obj.f(*rest)
        obj.f(7, unknown=8)
        """
    )
    found = harvest([source], "f", params, skip_first_on_attribute=True)
    assert found.examples == [{"a": 1, "b": 2}, {"a": 3}, {"a": 7}]
    assert found.pools == {"a": [1, 3, 4, 7], "b": [2, [5], 6], "self": [None]}
    plain = [Param("a", True, True, True)]
    many = "\n".join(f"f({i})" for i in range(MAX_POOL + 50))
    capped = harvest([many], "f", plain)
    assert len(capped.examples) == MAX_EXAMPLES
    assert len(capped.pools["a"]) == MAX_POOL


def test_ac3_3_harvest_reads_both_versions(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        [
            {
                "src/pkg3/__init__.py": "def f(x: int) -> int:\n    return x\n",
                "tests/test_f.py": "from pkg3 import f\n\n\ndef test_f():\n"
                "    assert f(41) == 41\n",
            },
            {
                "src/pkg3/__init__.py": "def f(x: int) -> int:\n    return x + 0\n",
                "tests/test_f.py": "def test_nothing():\n    pass\n",
            },
        ],
    )
    with Run(repo, base="HEAD~1", head="HEAD") as run:
        sources = run.test_sources()
        entry = run.scan()[0]
        raw, owner = import_head(entry, run.import_root("head", "src"), ["pkg3"])
        plan = build_plan(entry, raw, owner, sources)
    assert plan.harvest.pools == {"x": [41]}
    assert plan.examples == [{"x": 41}]


def test_ac3_4_alphabet_from_pool_with_digits() -> None:
    assert text_alphabet(["ab", "ba"]) == "ab"
    assert text_alphabet(["$7", 3]) == "".join(sorted(set("$7") | set("0123456789-+., ")))
    assert text_alphabet([1, 2]) is None
    assert text_alphabet([""]) is None


def test_ac3_4_text_strategy_uses_alphabet(tmp_path: Path) -> None:
    plan = plan_for(tmp_path, "def f(s: str) -> int:\n    return 0\n", "f", ["f('ab')\n"])
    assert "text(alphabet='ab', max_size=12)" in repr(plan.strategy)


def test_ac3_5_skip_reasons(tmp_path: Path) -> None:
    with pytest.raises(Skip) as info:
        plan_for(tmp_path, "def f(x: 'Undefined') -> int:\n    return 0\n", "f")
    assert info.value.reason == "unresolvable-hints"
    source = """
    class NeedsCallback:
        def __init__(self, cb: "typing.Callable[..., Missing]") -> None:
            self.cb = cb

    import typing

    def f(x: NeedsCallback) -> int:
        return 0
    """
    with pytest.raises(Skip) as info:
        plan_for(tmp_path, source, "f")
    assert info.value.reason == "cannot-build-inputs"
    assert "NeedsCallback" in info.value.detail


def test_ac4_3_rendered_call_has_no_memory_address(tmp_path: Path) -> None:
    """An object without a __repr__ renders as `<mod.Cart object at 0x7f..>`, and the
    address differs on every run, so a confirmed difference could never match its
    rerun (found in the measurement: inflect f90d024, markdown-it-py df6fd36)."""
    source = "class Engine:\n    def word(self, n: int) -> str:\n        return str(n)\n"
    plan = plan_for(tmp_path, source, "Engine.word")
    ex = draw(plan, 5)[0]
    assert " at 0x" in repr(ex["self"])
    call = plan.render(*plan.to_call(ex))
    assert " at 0x" not in call
    assert call.startswith("Engine.word(<")

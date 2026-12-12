from __future__ import annotations

import dataclasses
import enum
import math
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pytest_lockstep import protocol
from pytest_lockstep.canon import (
    CHANGED,
    ORDER_ONLY,
    SAME,
    TooLarge,
    canonical,
    compare_outcomes,
    compare_trees,
)

values = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats()
    | st.text(max_size=5)
    | st.binary(max_size=5),
    lambda inner: (
        st.lists(inner, max_size=4)
        | st.tuples(inner, inner)
        | st.dictionaries(st.text(max_size=3), inner, max_size=4)
        | st.frozensets(st.integers(), max_size=4)
    ),
    max_leaves=20,
)


def cmp(a: Any, b: Any, tol: float = 1e-9) -> str:
    return compare_trees(canonical(a), canonical(b), tol)


@settings(max_examples=300, deadline=None)
@given(values, values)
def test_canon_compare_reflexive_and_symmetric(a: Any, b: Any) -> None:
    ta, tb = canonical(a), canonical(b)
    assert compare_trees(ta, ta) == SAME
    assert compare_trees(ta, tb) == compare_trees(tb, ta)
    assert protocol.loads(protocol.dumps(ta)) == ta


@settings(max_examples=200, deadline=None)
@given(st.dictionaries(st.integers(), st.integers(), min_size=2, max_size=6))
def test_canon_order_only_comes_from_dicts(d: dict[int, int]) -> None:
    reordered = dict(reversed(list(d.items())))
    assert cmp(d, reordered) == ORDER_ONLY
    assert cmp(list(d.items()), list(reordered.items())) == CHANGED


@dataclasses.dataclass
class Point:
    x: int
    y: int
    note: str = dataclasses.field(default="", compare=False)


class Holder:
    def __init__(self, value: int, cache: int) -> None:
        self.value = value
        self._cache = cache


class Slotted:
    __slots__ = ("_hidden", "a")

    def __init__(self, a: int, hidden: int) -> None:
        self.a = a
        self._hidden = hidden


class Color(enum.Enum):
    RED = 1


def test_canon_private_attributes_ignored() -> None:
    assert cmp(Holder(1, 2), Holder(1, 99)) == SAME
    assert cmp(Holder(1, 2), Holder(2, 2)) == CHANGED
    assert cmp(Slotted(1, 2), Slotted(1, 3)) == SAME
    assert cmp(Point(1, 2, "a"), Point(1, 2, "b")) == SAME
    assert cmp(Point(1, 2), Point(1, 3)) == CHANGED


def test_canon_types_matter() -> None:
    assert cmp(True, 1) == CHANGED
    assert cmp([1], (1,)) == CHANGED
    assert cmp(1, 1.0) == CHANGED
    assert canonical(Color.RED) == ("enum", f"{__name__}.Color", "RED")
    assert canonical({1, 2}) == ("set", [1, 2])
    assert canonical(object())[0] == "repr"
    assert " at 0x" not in canonical(object())[2]


def test_canon_cycles_and_depth() -> None:
    a: list[Any] = [1]
    a.append(a)
    assert canonical(a) == ("builtins.list", [1, ("cycle",)])
    deep: list[Any] = []
    node = deep
    for _ in range(60):
        child: list[Any] = []
        node.append(child)
        node = child
    tree = canonical(deep)
    for _ in range(50):  # depths 0..50 are kept
        tree = tree[1][0]
    assert tree[0] == "builtins.list"
    assert tree[1] == [("too-deep",)]  # depth 51 is beyond the limit
    with pytest.raises(TooLarge):
        canonical(list(range(100_001)))


def test_ac4_8_float_tolerance_nan_and_negative_zero() -> None:
    assert cmp(0.1 + 0.2, 0.3) == SAME
    assert cmp(1.0, 1.0 + 1e-6) == CHANGED
    assert cmp(math.nan, math.nan) == SAME
    assert cmp(-0.0, 0.0) == SAME
    assert cmp(math.nan, 0.0) == CHANGED
    assert cmp(math.inf, math.inf) == SAME
    assert cmp(1.0, 1.001, tol=0.01) == SAME


def test_ac4_8_dict_order_only() -> None:
    assert cmp({"a": 1, "b": 2}, {"b": 2, "a": 1}) == ORDER_ONLY
    assert cmp({"a": 1, "b": 2}, {"b": 3, "a": 1}) == CHANGED
    assert cmp({"a": 1}, {"a": 1, "b": 2}) == CHANGED
    assert cmp([{"a": 1, "b": 2}], [{"b": 2, "a": 1}]) == ORDER_ONLY


def test_compare_outcomes_rules() -> None:
    r1, r2 = ("return", 1), ("return", 2)
    e1 = ("raise", "builtins.ValueError", "a")
    e2 = ("raise", "builtins.ValueError", "b")
    e3 = ("raise", "builtins.KeyError", "a")
    assert compare_outcomes(r1, None, r1, None) == SAME
    assert compare_outcomes(r1, None, r2, None) == CHANGED
    assert compare_outcomes(r1, None, e1, None) == CHANGED
    assert compare_outcomes(e1, None, e2, None) == SAME
    assert compare_outcomes(e1, None, e2, None, exceptions="message") == CHANGED
    assert compare_outcomes(e1, None, e3, None, exceptions="any") == SAME
    assert compare_outcomes(e1, None, e3, None) == CHANGED
    assert compare_outcomes(r1, None, r1, canonical([1])) == CHANGED
    assert compare_outcomes(("timeout", 1.0), None, ("return", 1), None) == CHANGED


def test_protocol_frames_round_trip() -> None:
    import io

    buf = io.BytesIO()
    protocol.write_frame(buf, {"op": "hello"})
    protocol.write_frame(buf, [1, 2])
    buf.seek(0)
    assert protocol.read_frame(buf) == {"op": "hello"}
    assert protocol.read_frame(buf) == [1, 2]
    with pytest.raises(EOFError):
        protocol.read_frame(buf)
    decoder = protocol.FrameDecoder()
    data = protocol.encode("a") + protocol.encode("b")
    assert list(decoder.feed(data[:3])) == []
    assert list(decoder.feed(data[3:])) == ["a", "b"]

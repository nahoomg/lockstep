from __future__ import annotations

import os
import textwrap
from pathlib import Path

import pytest

from pytest_lockstep import report
from pytest_lockstep.cli import main
from pytest_lockstep.config import Config
from pytest_lockstep.engine import Report, Result, Run, check
from tests.support import make_demo_repo, make_repo


def run_check(
    tmp_path: Path,
    base: str,
    head: str,
    tests: str | None = None,
    **settings: object,
) -> Report:
    base_files: dict[str, str | None] = {
        "src/mod/__init__.py": "",
        "src/mod/m.py": textwrap.dedent(base),
    }
    if tests is not None:
        base_files["tests/test_m.py"] = textwrap.dedent(tests)
    repo = make_repo(tmp_path, [base_files, {"src/mod/m.py": textwrap.dedent(head)}])
    cfg = Config(**settings)  # type: ignore[arg-type]
    with Run(repo, base="HEAD~1", head="HEAD", config=cfg) as run:
        return check(run)


def by_key(rep: Report) -> dict[str, Result]:
    return {r.entry.key: r for r in rep.results}


def test_ac4_1_exceptions_compare_by_type(tmp_path: Path, no_orphans: list[int]) -> None:
    base = """
    def message(x: int) -> int:
        raise ValueError("old message")

    def kind(x: int) -> int:
        raise ValueError("same")
    """
    head = """
    def message(x: int) -> int:
        raise ValueError("new " + "message")

    def kind(x: int) -> int:
        raise KeyError("same")
    """
    results = by_key(run_check(tmp_path, base, head))
    assert results["mod.m:message"].status == "same"
    kind = results["mod.m:kind"]
    assert kind.status == "changed"
    assert kind.difference is not None
    assert kind.difference.base[1] == "builtins.ValueError"
    assert kind.difference.head[1] == "builtins.KeyError"


def test_ac4_1_message_mode(tmp_path: Path, no_orphans: list[int]) -> None:
    base = "def f(x: int) -> int:\n    raise ValueError('old')\n"
    head = "def f(x: int) -> int:\n    raise ValueError('new')\n"
    rep = run_check(tmp_path, base, head, exceptions="message")
    assert rep.results[0].status == "changed"


def test_ac4_2_demo_fixture_verdicts(tmp_path: Path, no_orphans: list[int]) -> None:
    repo = make_demo_repo(tmp_path)
    with Run(repo, base="HEAD~1", head="HEAD") as run:
        results = by_key(check(run))
    parse = results["shop.pricing:parse_price"]
    assert parse.status == "changed"
    assert parse.difference is not None
    assert parse.difference.base[0] == "return"
    assert isinstance(parse.difference.base[1], int)
    assert parse.difference.head[:2] == ("raise", "builtins.ValueError")
    assert "-" in parse.difference.call
    cart = results["shop.cart:cart_total"]
    assert cart.status == "changed"
    assert cart.difference is not None
    assert cart.difference.base[1] == cart.difference.head[1] + 1
    fmt = results["shop.pricing:format_price"]
    assert fmt.status == "same"
    assert fmt.examples >= 100


def test_ac4_3_nondeterministic_function_skipped(tmp_path: Path, no_orphans: list[int]) -> None:
    # time.time_ns(), not time.time(): floats near 1.8e9 compare equal within rel_tol=1e-9.
    base = "import time\n\n\ndef f(x: int) -> int:\n    return time.time_ns()\n"
    head = "import time\n\n\ndef f(x: int) -> int:\n    return 0 + time.time_ns()\n"
    result = run_check(tmp_path, base, head).results[0]
    assert result.status == "skipped"
    assert result.reason == "nondeterministic"
    assert result.rejected["nondeterministic"] >= 3


def test_ac4_4_one_sided_timeout_is_a_change(tmp_path: Path, no_orphans: list[int]) -> None:
    base = "def f(x: int) -> int:\n    return x\n"
    head = "def f(x: int) -> int:\n    while x >= 10:\n        pass\n    return x\n"
    tests = "from mod.m import f\n\n\ndef test_f():\n    assert f(10) == 10\n"
    result = run_check(tmp_path, base, head, tests, timeout=0.5).results[0]
    assert result.status == "changed"
    assert result.difference is not None
    assert result.difference.call == "f(x=10)"
    assert result.difference.base == ("return", 10)
    assert result.difference.head == ("timeout", 1.0)  # confirmed with twice the timeout


def test_ac4_4_side_effects_skip(tmp_path: Path, no_orphans: list[int]) -> None:
    target = tmp_path / "outside.txt"
    base = f"def f(x: int) -> int:\n    open({str(target)!r}, 'w').write('x')\n    return x\n"
    head = f"def f(x: int) -> int:\n    open({str(target)!r}, 'w').write('y')\n    return x\n"
    result = run_check(tmp_path, base, head, max_examples=40).results[0]
    assert result.status == "skipped"
    assert result.reason == "side-effects"
    assert result.rejected["blocked"] >= 20
    assert not target.exists()


def test_ac4_5_counterexample_is_shrunk(tmp_path: Path, no_orphans: list[int]) -> None:
    base = "def f(x: int) -> int:\n    return x\n"
    head = "def f(x: int) -> int:\n    return x if x < 10 else x + 1\n"
    result = run_check(tmp_path, base, head).results[0]
    assert result.status == "changed"
    assert result.difference is not None
    assert result.difference.call == "f(x=10)"


def test_ac4_6_two_runs_report_the_same(tmp_path: Path, no_orphans: list[int]) -> None:
    repo = make_demo_repo(tmp_path)
    calls = []
    for _ in range(2):
        with Run(repo, base="HEAD~1", head="HEAD") as run:
            rep = check(run)
        calls.append(
            [
                (r.entry.key, r.status, r.difference and r.difference.call, r.examples)
                for r in rep.results
            ]
        )
    assert calls[0] == calls[1]


def test_ac4_7_budget_skips_the_rest(tmp_path: Path, no_orphans: list[int]) -> None:
    base = """
    import time

    def a_slow(x: int) -> int:
        time.sleep(0.002)
        return x

    def b_fast(x: int) -> int:
        return x
    """
    head = base.replace("return x\n", "return x + 0\n")
    results = by_key(run_check(tmp_path, base, head, budget=0.3))
    assert results["mod.m:a_slow"].status == "same"
    assert results["mod.m:b_fast"].status == "skipped"
    assert results["mod.m:b_fast"].reason == "budget"


def test_ac4_8_order_only_verdict(tmp_path: Path, no_orphans: list[int]) -> None:
    base = "def f(x: int) -> dict[str, int]:\n    return {'a': x, 'b': 2}\n"
    head = "def f(x: int) -> dict[str, int]:\n    return {'b': 2, 'a': x}\n"
    rep = run_check(tmp_path, base, head)
    assert rep.results[0].status == "order-only"
    assert rep.verdict == "order-only"


def test_ac3_5_unpicklable_input_skip(tmp_path: Path, no_orphans: list[int]) -> None:
    base = (
        "from collections.abc import Callable\n\n\n"
        "def f(cb: Callable[[int], int]) -> int:\n    return 1\n"
    )
    head = base.replace("return 1", "return 2")
    result = run_check(tmp_path, base, head, max_examples=30).results[0]
    assert result.status == "skipped"
    assert result.reason == "unpicklable-input"


def test_import_failures_are_skips(tmp_path: Path, no_orphans: list[int]) -> None:
    base = "raise RuntimeError('base is broken')\n\n\ndef f(x: int) -> int:\n    return x\n"
    head = "def f(x: int) -> int:\n    return x + 0\n"
    result = run_check(tmp_path, base, head).results[0]
    assert result.reason == "base-import-failed"
    assert result.detail is not None
    assert "base is broken" in result.detail
    result = run_check(tmp_path / "2", head, base).results[0]
    assert result.reason == "head-import-failed"


def test_mutation_difference_is_a_change(tmp_path: Path, no_orphans: list[int]) -> None:
    base = "def f(xs: list[int]) -> None:\n    xs.append(1)\n"
    head = "def f(xs: list[int]) -> None:\n    xs.append(2)\n"
    result = run_check(tmp_path, base, head).results[0]
    assert result.status == "changed"
    assert result.difference is not None
    before, now = report.outcome_lines(result.difference)
    assert result.difference.call == "f(xs=[])"
    assert before == "returned None; arguments became xs=[1]"
    assert now == "returned None; arguments became xs=[2]"


def test_ac5_1_text_report_shape(
    tmp_path: Path, no_orphans: list[int], capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_demo_repo(tmp_path)
    os.chdir(repo)
    assert main(["check", "--base", "HEAD~1", "--head", "HEAD"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("Lockstep ")
    assert lines[0].endswith("(3 functions checked)")
    assert lines[2:11] == [
        "CHANGED  shop.cart:cart_total  src/shop/cart.py:13",
        "  cart_total(lines=[Line(sku='', unit_cents=1, quantity=1)], discount_percent=10)",
        "    before: returned 1",
        "    now:    returned 0",
        "CHANGED  shop.pricing:parse_price  src/shop/pricing.py:8",
        "  parse_price(text='-0')",
        "    before: returned 0",
        "    now:    raised ValueError(\"not a price: '-0'\")",
        "SAME     shop.pricing:format_price  no difference found in 202 examples",
    ]
    assert lines[-1].startswith("2 changed · 1 same · 0 skipped · ")
    assert lines[-1].endswith(" s")


def test_ac4_2_wrapped_function_called_positionally(tmp_path: Path, no_orphans: list[int]) -> None:
    """A decorator made with functools.wraps reports the wrapped signature, but its
    own parameters can have other names. Found in the measurement (inflect 0ceb873):
    calling by keyword raised TypeError in head only, a false `changed`."""
    base = """
        def group(integer_text: str, separator: str) -> str:
            sign = integer_text[:1] if integer_text[:1] in "+-" else ""
            return sign + separator.join(integer_text[len(sign):])
    """
    head = """
        import functools

        def passthrough_sign(func):
            @functools.wraps(func)
            def wrapper(text, *args, **kwargs):
                sign = text[:1] if text[:1] in "+-" else ""
                return sign + func(text[len(sign):], *args, **kwargs)
            return wrapper

        @passthrough_sign
        def group(integer_text: str, separator: str) -> str:
            return separator.join(integer_text)
    """
    result = by_key(run_check(tmp_path, base, head, max_examples=50))["mod.m:group"]
    assert result.status == "same", result.difference


def test_ac4_2_worktree_paths_in_values_are_not_a_change(
    tmp_path: Path, no_orphans: list[int]
) -> None:
    """Base and head run from different worktrees, so a value holding a path inside
    the tree (`__file__`, a captured frame) differed for that reason alone. Found in
    the measurement (pyparsing b34efe6, match_previous_expr)."""
    base = """
        class Located:
            def __init__(self, n: int) -> None:
                self.n = n
                self.filename = __file__

            def __repr__(self) -> str:
                return f"Located(n={self.n}, filename={self.filename!r})"

        def locate(n: int) -> Located:
            return Located(n)

        def where(n: int) -> str:
            raise ValueError(f"{n} at {__file__}")
    """
    head = base.replace("return Located(n)", "made = Located(n)\n            return made")
    head = head.replace(
        'raise ValueError(f"{n} at {__file__}")',
        'msg = f"{n} at {__file__}"\n            raise ValueError(msg)',
    )
    rep = run_check(tmp_path, base, head, max_examples=20, exceptions="exact")
    results = by_key(rep)
    assert results["mod.m:locate"].status == "same", results["mod.m:locate"].difference
    assert results["mod.m:where"].status == "same", results["mod.m:where"].difference


def test_ac3_5_deleted_at_import_is_not_reachable(tmp_path: Path, no_orphans: list[int]) -> None:
    """dateutil's `__get_gettz` builds `gettz` and is then deleted at import time. The
    module imports fine, so this isn't an import failure (which would mark the whole
    commit env-failed in the measurement); it's `not-reachable`."""
    base = """
        def _make():
            return lambda x: x

        made = _make()
        del _make
    """
    head = base.replace("return lambda x: x", "return lambda x: x + 0")
    result = by_key(run_check(tmp_path, base, head))["mod.m:_make"]
    assert result.status == "skipped"
    assert result.reason == "not-reachable"
    assert "deleted or rebound" in (result.detail or "")


def test_ac4_2_worker_cwd_in_values_is_not_a_change(tmp_path: Path, no_orphans: list[int]) -> None:
    """Each worker runs in its own temp directory, so a path resolved against the
    cwd differed between sides. Found in the measurement (w3lib 7efcb39:
    `any_to_uri('')` returned `file:///…/w-base-1` against `file:///…/w-head-2`)."""
    base = """
        import os

        def to_uri(path: str) -> str:
            return "file://" + os.path.abspath(path)
    """
    head = base.replace(
        'return "file://" + os.path.abspath(path)',
        'full = os.path.abspath(path)\n            return f"file://{full}"',
    )
    result = by_key(run_check(tmp_path, base, head, max_examples=30))["mod.m:to_uri"]
    assert result.status == "same", result.difference

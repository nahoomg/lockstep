from __future__ import annotations

import dataclasses
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

from pytest_lockstep.changes import Entry
from pytest_lockstep.cli import exit_code, main
from pytest_lockstep.emit import NotEmittable, _Imports, emit_tests, file_name, value_source
from pytest_lockstep.engine import Difference, Result
from tests.conftest import watch_workers
from tests.support import make_demo_repo, make_repo

FORBIDDEN = re.compile(r"equivalent|proven|verified", re.IGNORECASE)


def run_cli(repo: Path, *args: str, capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    os.chdir(repo)
    code = main(list(args))
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.fixture(scope="module")
def demo_outputs(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    tmp = tmp_path_factory.mktemp("demo")
    repo = make_demo_repo(tmp)
    cwd = Path.cwd()
    os.chdir(repo)
    try:
        import contextlib
        import io

        buf = io.StringIO()
        with watch_workers(), contextlib.redirect_stdout(buf):
            code = main(
                [
                    "check",
                    "--base",
                    "HEAD~1",
                    "--head",
                    "HEAD",
                    "--write",
                    f"json={tmp / 'r.json'}",
                    "--write",
                    f"markdown={tmp / 'r.md'}",
                    "--emit-tests",
                    str(tmp / "emitted"),
                ]
            )
    finally:
        os.chdir(cwd)
    return {
        "code": code,
        "text": buf.getvalue(),
        "json": json.loads((tmp / "r.json").read_text()),
        "markdown": (tmp / "r.md").read_text(),
        "emitted": {p.name: p.read_text() for p in (tmp / "emitted").iterdir()},
    }


def test_ac5_2_json_report_schema(demo_outputs: dict[str, Any]) -> None:
    data = demo_outputs["json"]
    assert set(data) == {
        "schema",
        "lockstep",
        "python",
        "base",
        "head",
        "settings",
        "verdict",
        "counts",
        "warnings",
        "functions",
    }
    assert data["schema"] == 1
    assert isinstance(data["lockstep"], str)
    assert re.fullmatch(r"\d+\.\d+\.\d+", data["python"])
    assert set(data["base"]) == {"ref", "sha"}
    assert data["base"]["ref"] == "HEAD~1"
    assert len(data["base"]["sha"]) == 40
    assert data["head"] == {"ref": "HEAD", "sha": data["head"]["sha"], "worktree": False}
    assert data["settings"] == {
        "max_examples": 200,
        "timeout": 2.0,
        "exceptions": "type",
        "float_rel_tol": 1e-9,
    }
    assert data["verdict"] == "changed"
    assert data["counts"] == {"changed": 2, "order-only": 0, "same": 1, "skipped": 0}
    assert data["warnings"] == []
    keys = {
        "key",
        "file",
        "line",
        "status",
        "reason",
        "detail",
        "examples",
        "rejected",
        "counterexample",
        "emitted_test",
        "seconds",
    }
    for fn in data["functions"]:
        assert set(fn) == keys
        assert isinstance(fn["line"], int)
        assert isinstance(fn["examples"], int)
        assert isinstance(fn["seconds"], float)
        assert set(fn["rejected"]) == {
            "timeout",
            "blocked",
            "crash",
            "too-large",
            "nondeterministic",
            "unpicklable",
        }
    parse = next(f for f in data["functions"] if f["key"] == "shop.pricing:parse_price")
    assert parse["counterexample"] == {
        "call": "parse_price(text='-0')",
        "base": {"kind": "return", "repr": "0"},
        "head": {"kind": "raise", "type": "builtins.ValueError", "message": "not a price: '-0'"},
    }
    assert parse["emitted_test"].endswith("test_lockstep_shop_pricing.py")
    fmt = next(f for f in data["functions"] if f["key"] == "shop.pricing:format_price")
    assert fmt["counterexample"] is None
    assert fmt["status"] == "same"


def test_ac5_2_json_flag_prints_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], no_orphans: list[int]
) -> None:
    repo = make_demo_repo(tmp_path)
    code, out, _ = run_cli(
        repo,
        "check",
        "--base",
        "HEAD~1",
        "--head",
        "HEAD",
        "--json",
        "--function",
        "shop.pricing:*",
        capsys=capsys,
    )
    assert code == 1
    data = json.loads(out)
    assert [f["key"] for f in data["functions"]] == [
        "shop.pricing:format_price",
        "shop.pricing:parse_price",
    ]


def test_ac5_3_markdown_starts_with_marker(demo_outputs: dict[str, Any]) -> None:
    md = demo_outputs["markdown"]
    lines = md.splitlines()
    assert lines[0] == "<!-- lockstep-report -->"
    assert lines[1].startswith("**Lockstep: 2 functions changed behaviour** (base ")
    assert "### shop.pricing:parse_price" in md
    assert "# before: returned 0" in md
    assert "<details><summary>Same and skipped (1)</summary>" in md
    assert lines[-1].startswith("No difference found is evidence, not proof. · Lockstep ")


def test_ac5_4_fail_on_modes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], no_orphans: list[int]
) -> None:
    counts = {"changed": 0, "order-only": 1, "same": 0, "skipped": 0}
    assert exit_code(counts, "changed") == 0
    assert exit_code(counts, "order") == 1
    assert exit_code(dict(counts, changed=1), "never") == 0
    assert exit_code(dict(counts, changed=1), "changed") == 1
    base = "def f(x: int) -> dict[str, int]:\n    return {'a': x, 'b': 1}\n"
    head = "def f(x: int) -> dict[str, int]:\n    return {'b': 1, 'a': x}\n"
    repo = make_repo(tmp_path, [{"m.py": base}, {"m.py": head}])
    args = ("check", "--base", "HEAD~1", "--head", "HEAD", "--max-examples", "10")
    assert run_cli(repo, *args, capsys=capsys)[0] == 0
    assert run_cli(repo, *args, "--fail-on", "order", capsys=capsys)[0] == 1
    assert run_cli(repo, *args, "--fail-on", "never", capsys=capsys)[0] == 0


def test_ac5_5_no_forbidden_words(demo_outputs: dict[str, Any]) -> None:
    for name in ("text", "markdown"):
        assert not FORBIDDEN.search(demo_outputs[name]), name
    assert not FORBIDDEN.search(json.dumps(demo_outputs["json"]))
    for source in demo_outputs["emitted"].values():
        assert not FORBIDDEN.search(source)


def test_ac5_6_dependency_change_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], no_orphans: list[int]
) -> None:
    repo = make_repo(
        tmp_path,
        [
            {"m.py": "def f(x: int) -> int:\n    return x\n", "requirements-dev.txt": "a\n"},
            {"m.py": "def f(x: int) -> int:\n    return x + 0\n", "requirements-dev.txt": "b\n"},
        ],
    )
    code, out, _ = run_cli(
        repo, "check", "--base", "HEAD~1", "--head", "HEAD", "--json", capsys=capsys
    )
    assert code == 0
    warnings = json.loads(out)["warnings"]
    assert len(warnings) == 1
    assert "dependencies installed now" in warnings[0]
    _, text, _ = run_cli(repo, "check", "--base", "HEAD~1", "--head", "HEAD", capsys=capsys)
    assert "warning: Dependency files differ" in text


def test_ac6_1_unknown_key_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_repo(tmp_path, [{"pyproject.toml": "[tool.lockstep]\nmax_exampels = 5\n"}])
    code, _, err = run_cli(repo, "check", "--base", "HEAD", capsys=capsys)
    assert code == 2
    assert "max_exampels" in err
    repo2 = make_repo(
        tmp_path, [{"pyproject.toml": "[tool.lockstep]\ntimeout = 'slow'\n"}], name="r2"
    )
    code, _, err = run_cli(repo2, "scan", "--base", "HEAD", capsys=capsys)
    assert code == 2
    assert "timeout" in err


def test_ac6_1_cli_overrides_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], no_orphans: list[int]
) -> None:
    config = '[tool.lockstep]\nmax_examples = 5\ntimeout = 1.5\nexceptions = "message"\n'
    repo = make_repo(
        tmp_path,
        [
            {"pyproject.toml": config, "m.py": "def f(x: int) -> int:\n    return x\n"},
            {"m.py": "def f(x: int) -> int:\n    return x + 0\n"},
        ],
    )
    _, out, _ = run_cli(
        repo,
        "check",
        "--base",
        "HEAD~1",
        "--head",
        "HEAD",
        "--json",
        "--max-examples",
        "7",
        capsys=capsys,
    )
    settings = json.loads(out)["settings"]
    assert settings == {
        "max_examples": 7,
        "timeout": 1.5,
        "exceptions": "message",
        "float_rel_tol": 1e-9,
    }
    code, _, err = run_cli(repo, "check", "--base", "HEAD~1", "--write", "pdf=x", capsys=capsys)
    assert code == 2
    assert "--write" in err


# -- emitted tests -----------------------------------------------------------


@dataclasses.dataclass
class Inner:
    a: int
    tags: list[str]


@dataclasses.dataclass
class Outer:
    name: str
    inner: Inner
    pairs: dict[str, tuple[int, float]]


class Opaque:
    def __init__(self) -> None:
        self.x = 1


def result_for(
    key: str,
    base: tuple[Any, ...],
    head: tuple[Any, ...],
    args: tuple[Any, ...] = (),
    kwargs: dict[str, Any] | None = None,
    status: str = "changed",
) -> Result:
    module, qual = key.split(":")
    entry = Entry(key, module, qual, "x.py", 1, "changed")
    diff = Difference("call", base, head, None, None, args, kwargs or {})
    return Result(entry, status, difference=diff)


def test_emit_dataclass_values_round_trip() -> None:
    value = Outer("n", Inner(3, ["x", "y"]), {"k": (1, 2.5)})
    imports = _Imports()
    source = value_source(value, imports)
    assert imports.names == {__name__: {"Outer", "Inner"}}
    assert eval(source, {"Outer": Outer, "Inner": Inner}) == value
    for literal in (None, True, 3, -1.5, "s", b"b", [1, (2,)], {"a": {1, 2}}, set(), (1,)):
        assert eval(value_source(literal, _Imports())) == literal
    with pytest.raises(NotEmittable):
        value_source(Opaque(), _Imports())
    with pytest.raises(NotEmittable):
        value_source(float("nan"), _Imports())


def test_ac7_1_one_file_per_module() -> None:
    results = [
        result_for("pkg.a:f", ("return", 1), ("return", 2), kwargs={"x": 1}),
        result_for("pkg.a:g", ("return", "s"), ("return", "t"), kwargs={"x": 2}),
        result_for("pkg.b:h", ("raise", "builtins.KeyError", "k"), ("return", 0)),
        result_for("pkg.b:same", ("return", 1), ("return", 1), status="same"),
    ]
    files, status = emit_tests(results, "abcdef1234", lambda name: None)
    assert sorted(files) == ["test_lockstep_pkg_a.py", "test_lockstep_pkg_b.py"]
    assert file_name("pkg.a") == "test_lockstep_pkg_a.py"
    a = files["test_lockstep_pkg_a.py"]
    assert a.startswith("# Generated by Lockstep ")
    assert "from base abcdef1." in a.splitlines()[0]
    assert "from pkg.a import f, g" in a
    assert (
        "def test_f_matches_base() -> None:\n    result = f(x=1)\n"
        "    assert isinstance(result, int) and not isinstance(result, bool)\n"
        "    assert result == 1\n" in a
    )
    b = files["test_lockstep_pkg_b.py"]
    assert "import pytest" in b
    assert (
        "    with pytest.raises(KeyError) as excinfo:\n        h()\n"
        "    assert type(excinfo.value) is KeyError\n" in b
    )
    assert status["pkg.a:f"] == ("test_lockstep_pkg_a.py", None)
    assert "pkg.b:same" not in status
    for source in files.values():
        compile(source, "emitted", "exec")


def test_ac7_2_unemittable_values_reported() -> None:
    results = [
        result_for("m:opaque_arg", ("return", 1), ("return", 2), kwargs={"o": Opaque()}),
        result_for("m:timeout", ("timeout", 2.0), ("return", 2)),
        result_for("m:opaque_result", ("return", ("repr", "m.X", "<X>")), ("return", 2)),
    ]
    mutated = result_for("m:mutates", ("return", None), ("return", None))
    assert mutated.difference is not None
    mutated.difference.base_mutated = ("builtins.tuple", [])
    results.append(mutated)
    files, status = emit_tests(results, "abc", lambda name: None)
    assert files == {}
    assert status["m:opaque_arg"][1] == "a Opaque value isn't a literal"
    assert status["m:timeout"][1] == "the base outcome was timeout"
    assert status["m:opaque_result"][1] == "a repr value isn't a literal"
    assert status["m:mutates"][1] == "the difference is only in how the arguments were mutated"


def test_emit_pins_exact_types() -> None:
    files, _ = emit_tests(
        [
            result_for("m:f", ("return", 1), ("return", ("bool", True))),
            result_for(
                "m:g", ("raise", "builtins.LookupError", "x"), ("raise", "builtins.KeyError", "x")
            ),
        ],
        "abc",
        lambda name: None,
    )
    source = files["test_lockstep_m.py"]
    namespace: dict[str, Any] = {}
    exec(source.replace("from m import f, g", ""), namespace)
    namespace["f"] = lambda: True  # head's outcome: True == 1, but the type differs
    with pytest.raises(AssertionError):
        namespace["test_f_matches_base"]()

    def head_g() -> None:
        raise KeyError("x")  # a LookupError subclass

    namespace["g"] = head_g
    with pytest.raises(AssertionError):
        namespace["test_g_matches_base"]()


class _MyInt(int):
    pass


def test_ac7_3_emitted_tests_pass_on_base_for_merged_types() -> None:
    """The canonical tree merges frozenset into set, mappings into dict and int
    subclasses into int (§6.7), so the emitted test can't pin `type(result) is set`:
    it has to pass on the base value it came from, and still fail on the head value."""
    from collections import OrderedDict

    from pytest_lockstep.canon import canonical

    cases = {
        "f": (frozenset({1}), {2}),
        "g": (OrderedDict(a=1), {"a": 2}),
        "h": (_MyInt(3), 3.0),
        "k": (b"x", "x"),
    }
    results = [
        result_for(f"m:{name}", ("return", canonical(base)), ("return", canonical(head)))
        for name, (base, head) in cases.items()
    ]
    files, status = emit_tests(results, "abc", lambda name: None)
    assert all(status[f"m:{name}"][0] for name in cases), status
    source = files["test_lockstep_m.py"].replace("from m import f, g, h, k", "")
    for name, (base, head) in cases.items():
        namespace: dict[str, Any] = {}
        exec(source, namespace)
        namespace[name] = lambda value=base: value
        namespace[f"test_{name}_matches_base"]()
        namespace[name] = lambda value=head: value
        with pytest.raises(AssertionError):
            namespace[f"test_{name}_matches_base"]()

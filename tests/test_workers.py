from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from pytest_lockstep import protocol
from pytest_lockstep.pool import Pool

FX = Path(__file__).resolve().parent / "fixtures" / "fx"
TOP = ["fx"]


@pytest.fixture
def pool(tmp_path: Path, no_orphans: list[int]) -> Iterator[Pool]:
    p = Pool(tmp_path / "run", {"base": FX / "a", "head": FX / "b"})
    try:
        yield p
    finally:
        p.close()


def load(pool: Pool, name: str, side: str = "base", module: str = "fx") -> None:
    reply = pool.load(side, f"{module}:{name}", module, name, TOP)
    assert reply["ok"], reply


def call(
    pool: Pool, name: str, *args: Any, side: str = "base", timeout: float = 5.0, **kw: Any
) -> dict[str, Any]:
    return pool.call(side, f"fx:{name}", protocol.dumps_payload(args, kw), timeout)


def test_ac2_1_worker_environment_is_scrubbed(pool: Pool, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_fake_secret")
    for name in ("env_get", "where"):
        load(pool, name)
    assert call(pool, "env_get", "GITHUB_TOKEN")["outcome"] == ("return", None)
    assert call(pool, "env_get", "PYTHONHASHSEED")["outcome"] == ("return", "0")
    assert call(pool, "env_get", "LOCKSTEP_WORKER")["outcome"] == ("return", "1")
    where = dict(call(pool, "where")["outcome"][1][1])
    # Values report the worker's own cwd as "<cwd>" (SPEC §6.7), so HOME == cwd shows
    # here as both being the placeholder; the real directory comes from /proc.
    assert where["cwd"] == where["home"] == "<cwd>"
    real_cwd = Path(f"/proc/{pool.pids()['base']}/cwd").resolve()
    assert real_cwd.name.startswith("w-base-")
    assert where["pgid"] == where["pid"]


def test_ac2_1_env_setting_passes_named_variables(
    tmp_path: Path, no_orphans: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MY_SETTING", "on")
    with Pool(tmp_path / "run", {"base": FX / "a"}, env_names=("MY_SETTING",)) as p:
        load(p, "env_get")
        assert call(p, "env_get", "MY_SETTING")["outcome"] == ("return", "on")


def test_ac2_2_user_prints_dont_break_protocol(pool: Pool) -> None:
    load(pool, "noisy")
    load(pool, "read_stdin")
    assert call(pool, "noisy")["outcome"] == ("return", 42)
    assert call(pool, "read_stdin")["outcome"] == ("return", "")
    assert call(pool, "noisy")["outcome"] == ("return", 42)


def test_ac2_3_timeout_kills_and_restarts(pool: Pool) -> None:
    for name in ("forever", "stuck", "identity"):
        load(pool, name)
    assert call(pool, "forever", timeout=0.5)["outcome"] == ("timeout", 0.5)
    first = pool.pids()["base"]
    assert call(pool, "identity", 1)["outcome"] == ("return", 1)
    assert pool.pids()["base"] == first  # the alarm handled it without a restart
    # Signals blocked: only the parent's deadline and a process-group kill stop it.
    assert call(pool, "stuck", timeout=0.5)["outcome"] == ("timeout", 0.5)
    assert pool.pids()["base"] != first
    assert call(pool, "identity", 2)["outcome"] == ("return", 2)  # loads were replayed


def test_ac2_4_blocked_even_when_caught(pool: Pool, tmp_path: Path) -> None:
    target = tmp_path / "outside.txt"
    for name in ("write_outside", "caught", "caught_base", "connect", "spawn"):
        load(pool, name)
    for name in ("write_outside", "caught", "caught_base"):
        outcome = call(pool, name, str(target))["outcome"]
        assert outcome[0] == "blocked", (name, outcome)
        assert outcome[1].startswith("open: ")
        assert str(target) in outcome[1]
        assert not target.exists()
    assert call(pool, "connect")["outcome"][1].startswith("socket.getaddrinfo")
    assert call(pool, "spawn")["outcome"][1].startswith("os.system")


def test_ac2_4_writes_inside_temp_allowed(pool: Pool) -> None:
    load(pool, "write_inside")
    assert call(pool, "write_inside", "scratch.txt")["outcome"] == ("return", "ok")


def test_ac2_4_import_time_side_effect_blocked(
    pool: Pool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe = tmp_path / "probe.txt"
    monkeypatch.setenv("LOCKSTEP_PROBE", str(probe))
    with Pool(tmp_path / "run2", {"base": FX / "a"}, env_names=("LOCKSTEP_PROBE",)) as p:
        reply = p.load("base", "fx.sideeffect:f", "fx.sideeffect", "f", TOP)
    assert reply["ok"] is False
    assert reply["error"].startswith("blocked open: ")
    assert not probe.exists()


def test_ac2_5_crash_restarts_worker(pool: Pool) -> None:
    load(pool, "die")
    load(pool, "identity")
    first = pool.pids()["base"]
    assert call(pool, "die")["outcome"] == ("crash", 3)
    assert call(pool, "identity", 5)["outcome"] == ("return", 5)
    assert pool.pids()["base"] != first


def test_ac2_5_too_large_reply(pool: Pool) -> None:
    load(pool, "big")
    load(pool, "many_nodes")
    big = call(pool, "big", timeout=20)["outcome"]
    assert big[0] == "too-large"
    assert big[1] > protocol.MAX_FRAME
    assert call(pool, "many_nodes")["outcome"] == ("too-large", 100_001)


def test_ac2_6_root_mismatch_from_pth_path(
    tmp_path: Path, no_orphans: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    from pytest_lockstep.pool import _package_parent

    empty = tmp_path / "base-root"
    empty.mkdir()
    # Like an editable install's .pth line: the head tree sits on the base worker's path.
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([_package_parent(), str(FX / "b")]))
    with Pool(tmp_path / "run", {"base": empty}, env_names=("PYTHONPATH",)) as p:
        reply = p.load("base", "fx:identity", "fx", "identity", TOP)
    assert reply["ok"] is False
    assert reply["kind"] == "root-mismatch"
    assert str(empty.resolve()) in reply["error"]
    assert str((FX / "b").resolve()) in reply["error"]


def test_ac2_6_root_mismatch_from_meta_path_finder(tmp_path: Path, no_orphans: list[int]) -> None:
    with Pool(tmp_path / "run", {"base": FX / "finder"}) as p:
        reply = p.load("base", "fx.sub:which", "fx.sub", "which", TOP)
    assert reply["kind"] == "root-mismatch"
    assert str((FX / "finder").resolve()) in reply["error"]
    assert str((FX / "b" / "fx" / "sub.py").resolve()) in reply["error"]


def test_ac2_6_own_root_passes(pool: Pool) -> None:
    reply = pool.load("head", "fx.sub:which", "fx.sub", "which", TOP)
    assert reply["ok"]
    assert reply["file"] == str(FX / "b" / "fx" / "sub.py")


def test_ac2_7_random_seeded_per_call(pool: Pool) -> None:
    load(pool, "seeded")
    load(pool, "seeded", side="head")
    first = call(pool, "seeded")["outcome"]
    assert call(pool, "seeded")["outcome"] == first
    assert call(pool, "seeded", side="head")["outcome"] == first


def test_ac2_8_close_leaves_no_orphans(tmp_path: Path, no_orphans: list[int]) -> None:
    p = Pool(tmp_path / "run", {"base": FX / "a", "head": FX / "b"})
    load(p, "identity")
    load(p, "identity", side="head")
    pids = list(p.pids().values())
    p.close()
    assert len(pids) == 2
    for pid in pids:
        assert not Path(f"/proc/{pid}").exists()


def test_ac2_8_close_after_exception(tmp_path: Path, no_orphans: list[int]) -> None:
    with pytest.raises(RuntimeError), Pool(tmp_path / "run", {"base": FX / "a"}) as p:
        load(p, "identity")
        raise RuntimeError("boom")
    assert len(no_orphans) == 1


def test_mutation_and_raise_outcomes(pool: Pool) -> None:
    load(pool, "mutate")
    load(pool, "raises")
    reply = call(pool, "mutate", [0])
    assert reply["outcome"] == ("return", 2)
    assert reply["mutated"] == (
        "builtins.tuple",
        [("builtins.tuple", [("builtins.list", [0, 1])]), ("dict", [])],
    )
    reply = call(pool, "raises", 3)
    assert reply["outcome"] == ("raise", "builtins.ValueError", "bad 3")
    assert reply["mutated"] is None


class OnlyInTheParent:
    pass


def test_unpicklable_payload_in_worker(pool: Pool) -> None:
    """A class the worker can't import is rejected, never reported as a raise (AC3.5)."""
    load(pool, "identity")
    payload = protocol.dumps_payload((OnlyInTheParent(),), {})
    reply = pool.call("base", "fx:identity", payload, 2.0)
    assert reply["outcome"][0] == "unpicklable"
    assert "ModuleNotFoundError" in reply["outcome"][1]

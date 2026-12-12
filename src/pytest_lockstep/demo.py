"""``lockstep demo``: build the shop repo of SPEC §12.1 and check it (§4.8)."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from pytest_lockstep import gitx
from pytest_lockstep.config import Config
from pytest_lockstep.engine import Report, Run, check
from pytest_lockstep.errors import GitError

FIXTURE = Path(__file__).resolve().parent / "demo_fixture"
BASE_MESSAGE = "feat: prices and cart totals"
HEAD_MESSAGE = "refactor: simplify price parsing and cart total (no behaviour change)"
YOUR_TURN = "Your turn: pip install pytest-lockstep in your project, then run lockstep check."


def _identity(minute: int) -> dict[str, str]:
    date = f"2027-01-01T00:{minute:02d}:00Z"
    return {
        "GIT_AUTHOR_NAME": "Lockstep demo",
        "GIT_AUTHOR_EMAIL": "demo@lockstep.invalid",
        "GIT_COMMITTER_NAME": "Lockstep demo",
        "GIT_COMMITTER_EMAIL": "demo@lockstep.invalid",
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
    }


def _copy(part: str, dest: Path) -> None:
    root = FIXTURE / part
    for src in sorted(root.rglob("*.txt")):
        target = dest / str(src.relative_to(root))[: -len(".txt")]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(src.read_bytes())


def build_repo(dest: Path) -> Path:
    """Write the fixture into ``dest`` as two commits with stable SHAs."""
    if shutil.which("git") is None:
        raise GitError("the demo needs git on PATH")
    dest.mkdir(parents=True, exist_ok=True)
    gitx.init_repo(dest)
    _copy("common", dest)
    _copy("base", dest)
    gitx.commit_all(dest, BASE_MESSAGE, _identity(0))
    _copy("head", dest)
    gitx.commit_all(dest, HEAD_MESSAGE, _identity(1))
    return dest


def reproduced(report: Report) -> bool:
    """AC9.2: the report matches AC4.2."""
    results = {r.entry.key: r for r in report.results}
    parse = results.get("shop.pricing:parse_price")
    cart = results.get("shop.cart:cart_total")
    fmt = results.get("shop.pricing:format_price")
    if parse is None or cart is None or fmt is None:
        return False
    if parse.status != "changed" or parse.difference is None:
        return False
    if parse.difference.base[0] != "return" or parse.difference.head[:2] != (
        "raise",
        "builtins.ValueError",
    ):
        return False
    if "-" not in parse.difference.call:
        return False
    if cart.status != "changed" or cart.difference is None:
        return False
    base, head = cart.difference.base, cart.difference.head
    if base[0] != "return" or head[0] != "return" or base[1] != head[1] + 1:
        return False
    return fmt.status == "same" and fmt.examples >= 100


def run_demo(where: Path | None = None) -> tuple[Report, Path]:
    """Build the repo in a new temp directory and check it. The caller removes it."""
    folder = where or Path(tempfile.mkdtemp(prefix="lockstep-demo-"))
    repo = build_repo(folder / "shop")
    with Run(repo, base="HEAD~1", head="HEAD", config=Config(paths=("src",))) as run:
        report = check(run)
    return report, folder

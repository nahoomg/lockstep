"""action-run.sh with a stub PYTHON and a stub gh on PATH (SPEC §4.7)."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support import git, make_repo

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "scripts" / "action-run.sh"

STUB_PYTHON = r"""#!/usr/bin/env bash
echo "$@" > "$STUB_LOG/python-args"
for arg in "$@"; do
  case "$arg" in
    json=*) printf '{"verdict": "changed"}\n' > "${arg#json=}" ;;
    markdown=*) printf '<!-- lockstep-report -->\n**Lockstep: 1 changed**\n' > "${arg#markdown=}" ;;
  esac
done
exit "${STUB_EXIT:-1}"
"""

STUB_GH = r"""#!/usr/bin/env bash
echo "$@" >> "$STUB_LOG/gh-calls"
if [[ "$*" == *"--paginate"* ]]; then
  printf '%s' "${STUB_EXISTING:-}"
  [[ -n "${STUB_EXISTING:-}" ]] && echo
  exit 0
fi
if [[ -n "${STUB_GH_FAIL:-}" ]]; then
  echo "HTTP 403: Resource not accessible by integration" >&2
  exit 1
fi
echo '{"id": 1}'
"""


@dataclass
class Outcome:
    code: int
    stdout: str
    summary: str
    output: str
    python_args: str
    gh_calls: list[str]


@pytest.fixture
def stubs(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("stub-python", STUB_PYTHON), ("gh", STUB_GH)):
        path = bin_dir / name
        path.write_text(body)
        path.chmod(0o755)
    (tmp_path / "log").mkdir()
    (tmp_path / "runner").mkdir()
    return tmp_path


def run_action(stubs: Path, cwd: Path | None = None, **env: str) -> Outcome:
    summary, output = stubs / "summary.md", stubs / "output.txt"
    summary.write_text("")
    output.write_text("")
    full = {
        "PATH": f"{stubs / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(stubs),
        "PYTHON": str(stubs / "bin" / "stub-python"),
        "BASE_SHA": "a" * 40,
        "HEAD_SHA": "b" * 40,
        "FAIL_ON": "changed",
        "COMMENT": "true",
        "EXTRA_ARGS": "",
        "EVENT_NAME": "pull_request",
        "PR_NUMBER": "7",
        "GITHUB_REPOSITORY": "owner/repo",
        "GITHUB_STEP_SUMMARY": str(summary),
        "GITHUB_OUTPUT": str(output),
        "RUNNER_TEMP": str(stubs / "runner"),
        "STUB_LOG": str(stubs / "log"),
        **env,
    }
    proc = subprocess.run(
        ["bash", str(RUN)], cwd=cwd or stubs, env=full, capture_output=True, text=True, check=False
    )
    log = stubs / "log"
    py_args = (log / "python-args").read_text() if (log / "python-args").exists() else ""
    gh = (log / "gh-calls").read_text().splitlines() if (log / "gh-calls").exists() else []
    return Outcome(
        proc.returncode,
        proc.stdout + proc.stderr,
        summary.read_text(),
        output.read_text(),
        py_args,
        gh,
    )


def test_ac10_1_summary_and_verdict_output(stubs: Path) -> None:
    out = run_action(stubs)
    assert out.summary.startswith("<!-- lockstep-report -->")
    assert out.output == "verdict=changed\n"
    assert out.python_args.startswith(
        f"-m pytest_lockstep check --base {'a' * 40} --head {'b' * 40} --fail-on changed"
    )
    assert "--write json=" in out.python_args
    assert "--write markdown=" in out.python_args


def test_ac10_2_updates_existing_comment(stubs: Path) -> None:
    out = run_action(stubs, STUB_EXISTING="111\n222")
    assert out.gh_calls[0].startswith("api --paginate repos/owner/repo/issues/7/comments")
    assert out.gh_calls[1].startswith("api -X PATCH repos/owner/repo/issues/comments/222 -F body=@")
    assert len(out.gh_calls) == 2


def test_ac10_2_creates_comment_when_none(stubs: Path) -> None:
    out = run_action(stubs)
    assert out.gh_calls[1].startswith("api -X POST repos/owner/repo/issues/7/comments -F body=@")


def test_ac10_2_read_only_token_warns(stubs: Path) -> None:
    out = run_action(stubs, STUB_GH_FAIL="1")
    assert "::warning::Lockstep couldn't post its comment" in out.stdout
    assert "403" in out.stdout
    assert out.code == 1  # Lockstep's own exit code, not gh's


def test_comment_false_posts_nothing(stubs: Path) -> None:
    assert run_action(stubs, COMMENT="false").gh_calls == []


def test_ac10_3_refuses_pull_request_target(stubs: Path) -> None:
    out = run_action(stubs, EVENT_NAME="pull_request_target")
    assert out.code == 2
    assert "::error::Lockstep runs the pull request's code." in out.stdout
    assert out.python_args == ""


def test_missing_shas_exit_2(stubs: Path) -> None:
    out = run_action(stubs, BASE_SHA="")
    assert out.code == 2
    assert "needs a pull_request event" in out.stdout


def test_action_passes_exit_code_through(stubs: Path) -> None:
    assert run_action(stubs, STUB_EXIT="0").code == 0
    assert run_action(stubs, STUB_EXIT="1").code == 1
    assert run_action(stubs, STUB_EXIT="3").code == 3


def test_extra_args_are_split_into_words(stubs: Path) -> None:
    out = run_action(stubs, EXTRA_ARGS="--max-examples 50 --function shop.*")
    assert out.python_args.rstrip().endswith("--max-examples 50 --function shop.*")


def test_action_uses_merge_base(stubs: Path, tmp_path: Path) -> None:
    repo = make_repo(tmp_path, [{"a.py": "x = 1\n"}])
    fork = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "switch", "-q", "-c", "feature")
    (repo / "b.py").write_text("y = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feature", minute=2)
    head = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "switch", "-q", "main")
    (repo / "c.py").write_text("z = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "main moves on", minute=3)
    tip = git(repo, "rev-parse", "HEAD").strip()
    out = run_action(stubs, cwd=repo, BASE_SHA=tip, HEAD_SHA=head)
    assert f"--base {fork} --head {head}" in out.python_args


def test_action_inputs_only_through_env() -> None:
    action = (ROOT / "action.yml").read_text()
    runs = action[action.index("runs:") :]
    for line in runs.splitlines():
        if "${{" in line:
            assert re.match(r"\s+[A-Z_]+: \$\{\{ [a-z_.\-]+ \}\}$", line), line
    assert 'run: bash "$GITHUB_ACTION_PATH/scripts/action-install.sh"' in runs
    assert 'run: bash "$GITHUB_ACTION_PATH/scripts/action-run.sh"' in runs
    for script in ("action-install.sh", "action-run.sh"):
        assert (
            subprocess.run(["bash", "-n", str(ROOT / "scripts" / script)], check=False).returncode
            == 0
        )

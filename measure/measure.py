"""The false-alarm measurement behind the launch gate (SPEC §9.3).

Development only: this file isn't in the wheel. Run it from the repo root:

    uv run python measure/measure.py                 # clone, install, check, reproduce
    uv run python measure/measure.py --summary       # counts and the gate line
    uv run python measure/measure.py --markdown docs/MEASUREMENT.md

Clones go to measure/cache/ and results to measure/out/ (both git-ignored).
The human's labels live in measure/labels.toml.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
LOCKSTEP = HERE.parent
CACHE = HERE / "cache"
OUT = HERE / "out"
RESULTS = OUT / "results.json"
LABELS = HERE / "labels.toml"

MAX_COMMITS = 10
MIN_COMMITS = 5
WINDOW_DAYS = 730
CHECK_TIMEOUT = 1800
IMPORT_FAILURES = ("base-import-failed", "head-import-failed")
REFACTOR = re.compile(r"^refactor", re.IGNORECASE)
TOP_UP = re.compile(r"simplify|clean ?up", re.IGNORECASE)


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def run(cmd: list[str], cwd: Path | None = None, timeout: float = 600, **kw: Any) -> Any:
    return subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False, **kw
    )


def git(repo: Path, *args: str) -> str:
    proc = run(["git", "-C", str(repo), *args])
    if proc.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return str(proc.stdout)


# --- setup -------------------------------------------------------------------


def clone(repo: dict[str, Any]) -> Path:
    dest = CACHE / repo["name"]
    if not dest.exists():
        log(f"[{repo['name']}] cloning {repo['url']}")
        proc = run(["git", "clone", "-q", repo["url"], str(dest)], timeout=900)
        if proc.returncode:
            raise RuntimeError(proc.stderr.strip())
    return dest


def venv_for(repo: dict[str, Any], src: Path) -> Path:
    """A venv with the repo at HEAD (plus extras) and Lockstep from this checkout."""
    env = CACHE / "venvs" / repo["name"]
    python = env / "bin" / "python"
    stamp = env / ".installed"
    if stamp.exists():
        return python
    shutil.rmtree(env, ignore_errors=True)
    proc = run(["uv", "venv", "-q", "--python", sys.executable, str(env)])
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip())
    extras = repo.get("extras", [])
    target = f"{src}[{','.join(extras)}]" if extras else str(src)
    # Not editable: an editable install would put a finder for the clone on the
    # path of both workers (SPEC §6.4).
    proc = run(
        ["uv", "pip", "install", "-q", "--python", str(python), target, str(LOCKSTEP)],
        timeout=1200,
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip()[-2000:])
    stamp.write_text("ok\n")
    return python


def pick_commits(src: Path, today: dt.date) -> list[tuple[str, str]]:
    """Up to 10 refactor commits from the last 24 months, topped up to 5 (§9.3 step 2)."""
    since = (today - dt.timedelta(days=WINDOW_DAYS)).isoformat()
    out = git(src, "log", "--no-merges", f"--since={since}", "--format=%H%x1f%P%x1f%s")
    rows = []
    for line in out.splitlines():
        sha, parents, subject = line.split("\x1f", 2)
        if parents:  # C^ has to exist
            rows.append((sha, subject))
    picked = [r for r in rows if REFACTOR.match(r[1])][:MAX_COMMITS]
    if len(picked) < MIN_COMMITS:
        extra = [r for r in rows if r not in picked and TOP_UP.search(r[1])]
        picked += extra[: MAX_COMMITS - len(picked)]
    return picked


# --- one commit ----------------------------------------------------------------


def lockstep(python: Path) -> list[str]:
    return [str(python), "-m", "pytest_lockstep"]


def check_commit(python: Path, src: Path, name: str, sha: str) -> dict[str, Any]:
    short = sha[:7]
    out = OUT / name / short
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    report_path = out / "report.json"
    cmd = [
        *lockstep(python),
        "check",
        "--base",
        f"{sha}^",
        "--head",
        sha,
        "--write",
        f"json={report_path}",
        "--emit-tests",
        str(out / "tests"),
    ]
    try:
        proc = run(cmd, cwd=src, timeout=CHECK_TIMEOUT)
    except subprocess.TimeoutExpired:
        return {"status": "error", "detail": f"timed out after {CHECK_TIMEOUT}s"}
    (out / "stderr.log").write_text(proc.stderr)
    if proc.returncode not in (0, 1) or not report_path.exists():
        tail = proc.stderr.strip().splitlines()[-1:] or [""]
        return {"status": "error", "detail": f"exit {proc.returncode}: {tail[0]}"}
    report = json.loads(report_path.read_text())
    functions = report["functions"]
    reasons = Counter(f["reason"] for f in functions if f["status"] == "skipped")
    checked = sum(1 for f in functions if f["status"] in ("changed", "order-only", "same"))
    if any(reasons[r] for r in IMPORT_FAILURES):
        status = "env-failed"
    elif checked == 0:
        status = "nothing-checked"
    else:
        status = "checked"
    findings = [reproduce(python, src, name, sha, f) for f in functions if f["status"] == "changed"]
    return {
        "status": status,
        "counts": report["counts"],
        "found": len(functions),
        "checked": checked,
        "skipped": dict(reasons),
        "findings": findings,
    }


def reproduce(python: Path, src: Path, name: str, sha: str, f: dict[str, Any]) -> dict[str, Any]:
    """§9.3 step 4: the same counterexample on a rerun; the test passes on base, fails on head."""
    key = f["key"]
    call = f["counterexample"]["call"]
    proc = run(
        [
            *lockstep(python),
            "check",
            "--base",
            f"{sha}^",
            "--head",
            sha,
            *("--function", key, "--json"),
        ],
        cwd=src,
        timeout=CHECK_TIMEOUT,
    )
    rerun_same = False
    try:
        again = {g["key"]: g for g in json.loads(proc.stdout)["functions"]}[key]
        rerun_same = again["status"] == "changed" and again["counterexample"]["call"] == call
    except (json.JSONDecodeError, KeyError, TypeError):
        pass
    test = f.get("emitted_test")
    finding: dict[str, Any] = {
        "key": key,
        "file": f["file"],
        "line": f["line"],
        "call": call,
        "base": f["counterexample"]["base"],
        "head": f["counterexample"]["head"],
        "rerun_same": rerun_same,
        "emitted_test": test,
        "no_test_reason": f.get("detail"),
        "base_pass": None,
        "head_fail": None,
    }
    if test:
        finding["base_pass"] = run_test(python, src, f"{sha}^", Path(test)) == 0
        finding["head_fail"] = run_test(python, src, sha, Path(test)) == 1
    finding["reproduced"] = rerun_same and (
        not test or (finding["base_pass"] and finding["head_fail"])
    )
    return finding


def run_test(python: Path, src: Path, rev: str, test: Path) -> int:
    """Run an emitted test against a detached worktree of `rev`, outside the repo's config."""
    tree = CACHE / "worktrees" / f"{src.name}-{git(src, 'rev-parse', '--short', rev).strip()}"
    if not tree.exists():
        git(src, "worktree", "add", "-q", "--detach", str(tree), rev)
    roots = [tree / "src"] if (tree / "src").is_dir() else [tree]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, roots))}
    ini = OUT / "empty-pytest.ini"
    ini.write_text("[pytest]\n")
    proc = run(
        [str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider", "-c", str(ini), str(test)],
        cwd=test.parent,
        env=env,
    )
    return int(proc.returncode)


# --- whole run -------------------------------------------------------------------


def measure_repo(repo: dict[str, Any], today: dt.date) -> dict[str, Any]:
    name = repo["name"]
    try:
        src = clone(repo)
        head = git(src, "rev-parse", "HEAD").strip()
        python = venv_for(repo, src)
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        log(f"[{name}] setup failed: {exc}")
        return {"url": repo["url"], "setup": f"failed: {exc}", "commits": []}
    commits = []
    for sha, subject in pick_commits(src, today):
        log(f"[{name}] {sha[:7]} {subject[:60]}")
        result = check_commit(python, src, name, sha)
        commits.append({"sha": sha, "subject": subject, **result})
        log(f"[{name}] {sha[:7]} -> {result['status']}")
    shutil.rmtree(CACHE / "worktrees", ignore_errors=True)
    run(["git", "-C", str(src), "worktree", "prune"])
    return {"url": repo["url"], "head": head, "setup": "ok", "commits": commits}


def measure(jobs: int, only: list[str] | None) -> None:
    repos = tomllib.loads((HERE / "repos.toml").read_text())["repo"]
    if only:
        repos = [r for r in repos if r["name"] in only]
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    previous = json.loads(RESULTS.read_text()) if RESULTS.exists() else {"repos": {}}
    today = dt.date.today()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        done = dict(
            zip(
                (r["name"] for r in repos),
                pool.map(lambda r: measure_repo(r, today), repos),
                strict=True,
            )
        )
    data = {
        "date": today.isoformat(),
        "python": sys.version.split()[0],
        "repos": {**previous["repos"], **done},
    }
    RESULTS.write_text(json.dumps(data, indent=2) + "\n")


# --- summary, gate and markdown ----------------------------------------------------


def finding_id(repo: str, sha: str, key: str) -> str:
    return f"{repo}/{sha[:7]}/{key}"


def tally(data: dict[str, Any], labels: dict[str, str]) -> dict[str, Any]:
    t: dict[str, Any] = {
        "commits": Counter(),
        "found": 0,
        "checked": 0,
        "skipped": Counter(),
        "changed": 0,
        "order-only": 0,
        "same": 0,
        "findings": [],
    }
    for name, repo in data["repos"].items():
        for c in repo["commits"]:
            t["commits"][c["status"]] += 1
            if c["status"] != "checked":
                continue
            t["found"] += c["found"]
            t["checked"] += c["checked"]
            t["skipped"].update(c["skipped"])
            for k in ("changed", "order-only", "same"):
                t[k] += c["counts"][k]
            for f in c["findings"]:
                fid = finding_id(name, c["sha"], f["key"])
                t["findings"].append({**f, "id": fid, "label": labels.get(fid)})
    return t


def gate(t: dict[str, Any]) -> tuple[bool, list[str]]:
    problems = []
    n_checked = t["commits"]["checked"]
    if n_checked < 50:
        problems.append(f"only {n_checked} commits checked (need 50)")
    findings = t["findings"]
    if not_reproduced := [f["id"] for f in findings if not f["reproduced"]]:
        problems.append(f"{len(not_reproduced)} findings didn't reproduce")
    if unlabelled := [f["id"] for f in findings if f["label"] is None]:
        problems.append(f"{len(unlabelled)} findings unlabelled")
    artifacts = sum(1 for f in findings if f["label"] == "artifact")
    allowed = int(0.02 * len(findings)) if len(findings) >= 50 else 1
    if artifacts > allowed:
        problems.append(f"{artifacts} artifacts (at most {allowed} allowed)")
    return not problems, problems


def load_labels() -> dict[str, str]:
    if not LABELS.exists():
        return {}
    return dict(tomllib.loads(LABELS.read_text()).get("labels", {}))


def summary(data: dict[str, Any]) -> str:
    t = tally(data, load_labels())
    c = t["commits"]
    lines = [
        f"commits: {c['checked']} checked, {c['env-failed']} env-failed, "
        f"{c['nothing-checked']} with nothing to check, {c['error']} errors",
        f"functions: {t['found']} found, {t['checked']} checked, "
        f"{sum(t['skipped'].values())} skipped",
    ]
    lines += [f"  skipped {reason}: {n}" for reason, n in t["skipped"].most_common()]
    lines.append(f"changed: {t['changed']}, order-only: {t['order-only']}, same: {t['same']}")
    reproduced = sum(1 for f in t["findings"] if f["reproduced"])
    lines.append(f"findings: {len(t['findings'])}, reproduced: {reproduced}")
    for f in t["findings"]:
        lines.append(f"  {f['id']}: {f['label'] or 'UNLABELLED'}")
    ok, problems = gate(t)
    lines.append("gate: PASS" if ok else f"gate: FAIL ({'; '.join(problems)})")
    return "\n".join(lines)


def markdown(data: dict[str, Any]) -> str:
    t = tally(data, load_labels())
    ok, problems = gate(t)
    c = t["commits"]
    out = [
        "# False-alarm measurement",
        "",
        f"Run on {data['date']} with Python {data['python']} by `measure/measure.py` "
        "(SPEC §9.3), with default settings.",
        "",
        f"**Gate: {'PASS' if ok else 'FAIL'}**" + ("" if ok else f" ({'; '.join(problems)})."),
        "",
        "## Repositories and commits",
        "",
        "| Repo | HEAD | Commits | Checked | Env-failed | Nothing to check | Errors |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, repo in data["repos"].items():
        cs = Counter(x["status"] for x in repo["commits"])
        head = repo.get("head", "")[:7] or repo["setup"]
        out.append(
            f"| {name} | `{head}` | {len(repo['commits'])} | {cs['checked']} | "
            f"{cs['env-failed']} | {cs['nothing-checked']} | {cs['error']} |"
        )
    out += [
        f"| **total** | | {sum(c.values())} | {c['checked']} | {c['env-failed']} | "
        f"{c['nothing-checked']} | {c['error']} |",
        "",
        "## Functions (checked commits only)",
        "",
        f"- Found: {t['found']}",
        f"- Checked: {t['checked']} ({t['same']} with no difference found, "
        f"{t['changed']} changed, {t['order-only']} dict key order only)",
        f"- Skipped: {sum(t['skipped'].values())}",
    ]
    out += [f"  - `{reason}`: {n}" for reason, n in t["skipped"].most_common()]
    out += ["", "## Findings", ""]
    if not t["findings"]:
        out.append("No `changed` findings.")
    else:
        out += ["| Finding | Reproduced | Label |", "|---|---|---|"]
        for f in t["findings"]:
            out.append(
                f"| `{f['id']}` | {'yes' if f['reproduced'] else 'no'} | "
                f"{f['label'] or 'unlabelled'} |"
            )
    out += ["", "## Every commit", ""]
    for name, repo in data["repos"].items():
        for x in repo["commits"]:
            detail = x.get("detail") or ", ".join(
                f"{k} {v}" for k, v in x.get("skipped", {}).items()
            )
            subject = x["subject"].replace("|", "\\|")
            out.append(
                f"- {name} `{x['sha'][:7]}` {subject}: **{x['status']}**"
                + (f" ({detail})" if detail else "")
            )
    notes = HERE / "notes.md"
    if notes.exists():
        out += ["", notes.read_text().rstrip()]
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--summary", action="store_true", help="print counts and the gate line")
    parser.add_argument("--markdown", metavar="PATH", help="write the results as Markdown")
    parser.add_argument("--jobs", type=int, default=2, help="repos measured at once")
    parser.add_argument("--repo", action="append", help="only these repos (by name)")
    args = parser.parse_args()
    if not (args.summary or args.markdown):
        measure(args.jobs, args.repo)
    if not RESULTS.exists():
        log("no results yet: run without --summary first")
        return 2
    data = json.loads(RESULTS.read_text())
    if args.markdown:
        Path(args.markdown).write_text(markdown(data))
    text = summary(data)
    print(text)
    return 0 if text.endswith("PASS") else 1


if __name__ == "__main__":
    sys.exit(main())

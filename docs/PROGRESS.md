# Progress log

Append one entry per session, newest at the bottom. Keep each entry short and factual.

## Template

### YYYY-MM-DD — Phase N: title — session K
- **Done:** what was completed, with commit hashes.
- **Verification:** commands run, and whether they passed.
- **Decisions and why:** anything decided that isn't already in SPEC or an ADR.
- **Deviations from the spec:** what differs, and why.
- **Open issues:** bugs, risks or questions for the human.
- **Quota:** whether the session ended because of Claude plan limits.
- **Exact next step:** the first thing the next session should do.

## Log

### 2026-12-12 — Phases 0–8: scaffold through measurement — session 1
- **Done:** every phase's code, in one cloud session: `039cd1f` (handoff docs), `cf97e36` (decisions resolved), then `20e14ee`…`a1d930f` (Phases 0–7), and Phase 8 `0206d70` (measurement script), `1df08e3` `83afb8c` `3f208d3` (reviewer fixes), `8cf8012` (measurement published), `6eed13b` (release workflow). Tools: git 2.43.0, Python 3.13.18 locally (3.12+ required), uv 0.11.32, ruff 0.17.7, mypy 2.4.1, hypothesis 6.173.2, pytest 9.2.0.
- **Verification:** `make check` passed at every commit; the last run had 117 tests passing in about 33 s. `uv run lockstep demo` matches SPEC §4.1 and exits 0. `uv build` gives a wheel with the demo fixture, `py.typed` and `Description-Content-Type: text/markdown`, and without `measure/`. `uv run python measure/measure.py --summary` reads `gate: FAIL` (see Open issues). The reviewer subagent ran over Phases 0–7 and found 1 blocker and 2 majors, all fixed with tests: `check` wrote `__pycache__` and `.hypothesis/` into a working-tree checkout; emitted tests pinned `type(result) is set/dict/int` for frozenset, mappings and int subclasses; and some worker-starting tests lacked `no_orphans`.
- **Decisions and why:**
  - The plugin is `--lockstep` plus a separate `--lockstep-base REF`, because pytest options can't take an optional value cleanly.
  - `too-large` is a rejection kind and a skip reason.
  - Emitted tests check types by family where the canonical tree merges types (SPEC §4.6 and ADR 0004 updated).
  - The version stays 0.1.0 because the launch gate hasn't passed.
- **Deviations from the spec:**
  - Development ran in a Claude Code cloud session that may push only to `claude/eloquent-dijkstra-k0fuye`. So there's one branch instead of `phase-<N>-<slug>`, no PRs, no repo settings or branch protection, and no `pypi` environment.
  - ruff excludes `*.md`, because ruff 0.17 formats code blocks inside the docs.
  - The worker environment also sets `PYTHONPATH` to Lockstep's package parent, so workers can import `pytest_lockstep`.
- **Open issues:**
  1. **Nothing is pushed.** Every push to GitHub got 403: the Claude GitHub App has no access to `nahoomg/lockstep` from this session.
  2. **The §9.3 gate can't pass as written.** The selection rule finds only 29 commits across the 10 repos, and 15 had checkable functions; the gate needs 50. The human chooses whether to widen the selection, add repos or change the floor (options in `docs/MEASUREMENT.md`).
  3. **Two findings need labels** in `measure/labels.toml` (both look real: the commits say "Fix incorrect exception").
  4. **Still manual:**
     - The playground repo and AC10.4.
     - The demo GIF.
     - The PyPI pending publisher.
     - The `pypi` environment.
     - The v1.0.0 bump and tag.
  5. Generators are the largest skip reason in the measurement.
- **Quota:** not the reason for stopping. The rest needs the human or GitHub access.
- **Exact next step:** give this session (or a local clone) push access, then push `claude/eloquent-dijkstra-k0fuye` and let CI run on Python 3.12–3.15. Then decide the gate question, rerun `measure/measure.py`, label the findings, and bump to 1.0.0.

### 2026-12-13 — Phase 8: measurement and hardening — session 1 (continued)
- **Done:**
  - The human agreed to widen the §9.3 selection (`dee0d76`). Picks were then restricted to commits that change a function, and low-yield repos were swapped (`f2096ff`). dateutil's older commits get `six` (`3797364`).
  - Four tool artifacts found by the measurement were fixed, each with a test: `e5ce5a9` (decorated functions called positionally), `8141fd9` (no memory addresses in rendered calls), `9bb5896` (worktree paths inside values), and `2639c78` (`not-reachable` for functions deleted at import time).
  - Measurement docs regenerated.
- **Verification:**
  - `make check` passes with 121 tests.
  - `measure.py --summary`:
    - 96 commits: 46 checked, 49 with nothing to check, 1 env-failed.
    - 159 functions checked.
    - 14 findings, all reproduced.
    - `gate: FAIL` (46 < 50, and 14 findings unlabelled).
  - No worker left behind.
- **Decisions and why:**
  - SPEC §9.3's selection rule was widened with the human's agreement.
  - `not-reachable` was added to the §6.3 reason codes.
  - §6.7 now states the root-path and memory-address rules.
  - I stopped changing the selection at 46 checked commits: moving it until the gate passes would weaken the gate.
- **Deviations from the spec:** the repo list replaces four of the starting ten (`measure/repos.toml` has the history).
- **Open issues:**
  1. Nothing is pushed; GitHub still returns 403.
  2. Four more checked commits are needed: add repos or raise the per-repo cap (the human's call).
  3. The 14 findings need labels; suggestions are commented in `measure/labels.toml`.
  4. pyparsing's `version_info.__str__` is real but noisy. The README documents `ignore` as the remedy.
- **Quota:** not the reason for stopping.
- **Exact next step:** the human labels the findings and chooses how to reach 50 commits. Rerun `uv run python measure/measure.py`, then `--markdown docs/MEASUREMENT.md`. Once the gate reads PASS, bump to 1.0.0.

### 2026-12-13 — Phase 8: gate and 1.0.0 — session 1 (continued)
- **Done:**
  - tomlkit (1 of 10 commits checkable) was replaced by w3lib, chosen before measuring it (`c3b97f6`).
  - A fifth tool artifact, the worker's cwd inside values, was fixed with a test (`2276c22`).
  - A full clean rerun with one Lockstep version gave: 96 commits, 53 checked, 200 functions checked, 15 findings, all reproduced.
  - Labels and docs: `2057ee3`.
  - The release: `b91301e`, bumping to 1.0.0 (`__version__`, `pyproject.toml`, `uv.lock`, `## [1.0.0] - 2026-12-13`).
  - One upstream issue drafted for w3lib in `measure/out/issues/` (git-ignored, per PLAN), not filed.
- **Verification:**
  - `make check` passes with 122 tests.
  - `measure.py --summary` ends `gate: PASS (labels by Claude, not reviewed by a human)`.
  - `uv build` gives `pytest_lockstep-1.0.0` with the demo fixture and `py.typed`.
  - The wheel in a fresh venv runs `lockstep demo` and exits 0.
  - The release-notes awk extracts the 1.0.0 section.
- **Decisions and why:**
  - The owner said "finish it", so Claude labelled the 15 findings, all `real`, with a reason each.
  - `labels.toml` records `labelled_by = "Claude"`, and the gate line and MEASUREMENT.md say the labels are unreviewed. SPEC §9.3 wants a human, so the PLAN task stays unticked until one reviews them.
  - Values now have the worker's cwd replaced by `<cwd>` (§6.7 updated).
- **Deviations from the spec:**
  - Labels by Claude, not a human.
  - Five of the ten starting repos were replaced (history in `measure/repos.toml`).
- **Open issues:**
  1. Nothing is pushed: GitHub returns 403 for this session.
  2. The human reviews the labels and sets `labelled_by = "human"`.
  3. Still manual:
     - the PyPI pending publisher
     - the `pypi` GitHub environment
     - the playground repo and AC10.4
     - the demo GIF
     - the `v1.0.0` tag push
- **Quota:** not the reason for stopping.
- **Exact next step:** restore GitHub access and push `claude/eloquent-dijkstra-k0fuye`, then watch CI on 3.12–3.15. Then the human reviews the labels, adds the PyPI pending publisher, merges, tags `v1.0.0` and pushes the tag.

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

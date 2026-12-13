# Lockstep: phase plan

Each phase fits in one fresh Claude Code session. Run `/ship-phase <N>`.

**Order:** 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8. Phases marked ∥ touch different files and could run at the same time in separate worktrees: 2 ∥ 3, and 6 ∥ 7. On the Pro plan, run them one after another anyway.

**Every phase ends the same way:**
1. `make check` passes.
2. The phase's verification commands have run, and their output is in the PR.
3. The reviewer subagent finds no correctness gaps.
4. A PR is open.
5. PLAN and PROGRESS are updated.

Each `feat` commit includes the tests for what it adds. "The repo" means this repository; "the demo repo" means a throwaway repo built from the fixture in SPEC §12.1.

---

## Phase 0: repo, scaffold, CI and the demo fixture
**Goal:** a public repo that lints, type-checks and tests green on Python 3.12–3.15 in CI, with the demo fixture in place and its premise proven: the fixture's own tests pass on both versions.

**Tasks**
- [x] Record the SPEC §11 decisions on main as `docs: resolve open decisions` (first-session prompt), before creating the repo. Replace `<owner>` and `<owner-name>` in docs/SPEC.md with the values from `gh api user`.
- [x] Check prerequisites and record the versions in PROGRESS: `git --version`, `python3 --version` (3.12 or later), `uv --version`, `gh auth status`.
- [ ] Create the repo: `gh repo create lockstep --public --source . --remote origin --push` (or the name confirmed in the first session).
- [ ] Allow merge commits only: `gh repo edit --enable-merge-commit --enable-squash-merge=false --enable-rebase-merge=false --delete-branch-on-merge`.
- [ ] `git switch -c phase-0-scaffold`
- [x] `pyproject.toml` exactly as SPEC §8.3, `Makefile` as §8.4, `.github/workflows/ci.yml` as §8.5. Run `uv lock` and commit `uv.lock`.
- [x] Package skeleton in `src/pytest_lockstep/`:
  - `__init__.py` with `__version__ = "0.1.0"` and nothing else, plus `py.typed` and `__main__.py`;
  - `errors.py`: `LockstepError` with `UsageError` (2), `GitError` (3) and `InternalError` (4), each carrying its exit code (§4.9);
  - `cli.py`: argparse with `--version`, which prints `lockstep 0.1.0`. Subcommands are registered as later phases add them. An unknown subcommand exits 2 with argparse's usage error;
  - `plugin.py`: a module docstring only. The `pytest11` entry point in §8.3 must resolve from the start; Phase 6 fills it in.
- [x] The demo fixture, exactly as SPEC §12.1: `src/pytest_lockstep/demo_fixture/{common,base,head}/…`, each file name ending in `.txt`.
- [x] `scripts/dev-demo-repo.sh DEST`: builds the demo repo from the fixture files (common and base, commit, then head, commit) with the identities and fixed dates of §4.8. It's for manual verification until Phase 6 adds `lockstep demo`.
- [x] `tests/support.py` with `make_repo(tmp_path, commits)` (§9.1) and `make_demo_repo(tmp_path)`, and `tests/conftest.py` with `pytest_plugins = ["pytester"]`.
- [x] `tests/test_fixture.py::test_fixture_tests_pass_on_both_versions`: build the demo repo, then run its tests with pytest in a subprocess against each version, with that version's `src` on `PYTHONPATH`. Both must report 3 passed. This proves the premise: the fixture's tests miss both changes.
- [x] Docs and repo files:
  - LICENSE: MIT, 2026, with the name from `gh api user`
  - README stub: a one-sentence pitch and status "in development"
  - CONTRIBUTING.md
  - CHANGELOG.md: Keep a Changelog, with an `Unreleased` section
  - `.editorconfig`
- [ ] Push, open the PR, and wait for CI to pass.
- [ ] Protect main once CI has passed once:
  ```bash
  gh api -X PUT "repos/{owner}/{repo}/branches/main/protection" --input - <<'EOF'
  {"required_status_checks":{"strict":true,"contexts":["ci"]},"enforce_admins":true,"required_pull_request_reviews":null,"restrictions":null,"allow_force_pushes":false,"allow_deletions":false}
  EOF
  ```

**Acceptance criteria**
- `make check` exits 0 locally, and CI is green on the PR for all four Python versions.
- `uv run lockstep --version` prints `lockstep 0.1.0`.
- An unknown subcommand prints usage to stderr and exits 2.
- With the package installed, `uv run pytest -q` starts without plugin errors.
- The fixture premise test passes.
- main requires the `ci` check, and the repo allows merge commits only.

**Tests to add:** `test_cli_version` and `test_cli_unknown_command_exits_2` in `tests/test_cli.py`; `test_fixture_tests_pass_on_both_versions` in `tests/test_fixture.py`.

**Verification (expected output)**
- `make check`: exits 0.
- `uv run lockstep --version`: `lockstep 0.1.0`.
- `uv run pytest -q tests/test_fixture.py`: `1 passed`.
- `gh api "repos/{owner}/{repo}/branches/main/protection" --jq .required_status_checks.contexts`: `["ci"]`.

**Planned commits**
1. `build: add pyproject, lockfile, ruff, mypy and Makefile`
2. `ci: add lint, type and test matrix workflow`
3. `feat(cli): add version flag, typed errors and usage handling`
4. `test: add the demo fixture and prove its tests pass on both versions`
5. `docs: add license, readme stub, contributing guide and changelog`

---

## Phase 1: base worktree, changed functions and `scan`
**Goal:** `lockstep scan` lists every changed function and dependent with its checkability, runs no project code, and leaves the checkout untouched.

**Cites:** SPEC §3.2 F1, §4.1, §4.2 (`paths`, `exclude`, `ignore`), §4.4 (scan JSON), §6.1, §6.2, §6.3.

**Tasks**
- [x] `gitx.py`: a runner with the §6.1 environment and timeout, and `toplevel`, `rev_parse`, `merge_base`, `diff_names` (with `-z`), `show`, `worktree_add`, `worktree_remove` and `worktree_prune`. Failures raise `GitError`.
- [x] `engine.Run`: a context manager that creates the temp directory, resolves base and head (AC1.1), adds the worktrees (AC1.2) and always removes them. The CLI turns SIGTERM into `SystemExit` (§6.1).
- [x] `config.py`, first part: `paths` (with the AC6.2 default), `exclude`, `ignore` and `tests`, read from `[tool.lockstep]`. Validation comes in Phase 5.
- [x] `changes.py` (pure): fingerprints, the walk, top-level names, dependents, checkability, and entries with `key`, `file`, `line`, `status`, `reason` and `detail`.
- [x] `cli scan`, with text output and `--json`.

**Acceptance criteria:** AC1.1–AC1.8, AC6.2.

**Tests to add:**
- `test_ac1_1_auto_base_uses_merge_base`, `test_ac1_1_bad_ref_exits_3`
- `test_ac1_2_worktrees_removed_after_error`, `test_ac1_2_worktrees_removed_after_sigterm`
- `test_ac1_3_checkout_untouched`
- `test_ac1_4_new_and_removed_files`
- `test_ac1_5_docstring_comment_and_format_edits_ignored`
- `test_ac1_6_dependent_of_changed_module_name`
- `test_ac1_7_checkability_reasons`, parametrized over every reason in AC1.7
- `test_ac1_8_scan_demo_repo`: 3 entries, all `changed` and checkable
- `test_ac6_2_src_layout_default`

**Verification (expected output)**
- `make check`: exits 0.
- `bash scripts/dev-demo-repo.sh /tmp/lsdemo && cd /tmp/lsdemo && uv run --project "$OLDPWD" lockstep scan --base HEAD~1 --head HEAD`: three lines (`shop.cart:cart_total`, `shop.pricing:format_price`, `shop.pricing:parse_price`), each `changed` and checkable.
- `git -C /tmp/lsdemo worktree list`: one line.

**Planned commits**
1. `feat(gitx): add git runner, refs, diff and worktree helpers`
2. `feat(engine): add run directory with guaranteed worktree cleanup`
3. `feat(changes): fingerprint functions and find changed ones`
4. `feat(changes): add dependents and checkability reasons`
5. `feat(cli): add scan command with text and json output`

---

## Phase 2 (∥ 3): workers, protocol, canonical outcomes and the side-effect guard
**Goal:** the parent loads a function into a base and a head worker and gets back canonical, comparable outcomes, with timeouts, crashes, side effects and root mismatches all handled.

**Cites:** SPEC §3.2 F2, AC4.8, §6.4, §6.5, §6.7, §9.2.

**Tasks**
- [x] `protocol.py`: frames, the 64 MiB limit, and payload `dumps` and `loads`.
- [x] `canon.py`: canonical trees (the §6.7 table, depth and node limits, cycles) and `compare` (floats, dicts with `order-only`, outcomes, the three `exceptions` modes, mutations).
- [x] `sandbox.py`: the worker environment builder, and the audit hook with arming, blocked events, path checks and `SideEffectBlocked`.
- [x] `worker.py`: the startup sequence of §6.4, and `hello`, `load` (with the AC2.6 root check) and `call` (seeding, `SIGALRM`, outcome, mutation, `too-large`).
- [x] `pool.py`: start (process group, log file, temp `cwd` and `HOME`), `call` with deadline, kill, restart and load replay, crash handling, `close()`, and the PID hook for tests.
- [x] The `tests/fixtures/fx/` modules of §9.2, and the `no_orphans` fixture in `tests/conftest.py`.

**Acceptance criteria:** AC2.1–AC2.8, plus the float and dict rules of AC4.8 at the level of `canon.compare`.

**Tests to add:**
- `test_ac2_1_worker_environment_is_scrubbed`: a fake `GITHUB_TOKEN` in the parent never reaches the worker
- `test_ac2_2_user_prints_dont_break_protocol`
- `test_ac2_3_timeout_kills_and_restarts`: an endless loop with `timeout=0.5` gives `timeout`, and the next call works
- `test_ac2_4_blocked_even_when_caught`, `test_ac2_4_writes_inside_temp_allowed`, `test_ac2_4_import_time_side_effect_blocked`
- `test_ac2_5_crash_restarts_worker`, `test_ac2_5_too_large_reply`
- `test_ac2_6_root_mismatch_from_pth_path`, `test_ac2_6_root_mismatch_from_meta_path_finder`
- `test_ac2_7_random_seeded_per_call`
- `test_ac2_8_close_leaves_no_orphans`
- `test_canon_compare_reflexive_and_symmetric` (Hypothesis), `test_canon_private_attributes_ignored`, `test_canon_cycles_and_depth`
- `test_ac4_8_float_tolerance_nan_and_negative_zero`, `test_ac4_8_dict_order_only`

**Verification (expected output)**
- `make check`: exits 0.
- `uv run pytest -q -k "ac2_ or canon" -v`: every test listed above passes, and none is skipped.

**Planned commits**
1. `feat(protocol): add length-prefixed pickle frames`
2. `feat(canon): add canonical trees and comparison rules`
3. `feat(sandbox): add worker environment and audit hook`
4. `feat(worker): add worker entry point with root check and timeouts`
5. `feat(pool): add worker lifecycle with deadlines and restarts`

---

## Phase 3 (∥ 2): inputs from type hints and test literals
**Goal:** for any checkable entry, Lockstep builds a Hypothesis strategy for its arguments from type hints, harvested examples and pools, or gives a precise skip reason.

**Cites:** SPEC §3.2 F3, §6.3, §6.6.

**Tasks**
- [x] `harvest.py` (pure), as §6.6.2, with the caps of AC3.3.
- [x] `strategies.py`: importing the head function with the `sys.modules` cleanup and root check of §6.6.1; signature and hints; strategies per parameter (§6.6.3); `self` from `st.builds` for methods; class methods and static methods; the pickling check (§6.6.4); and the reasons `no-hints`, `unresolvable-hints` and `cannot-build-inputs`.
- [x] `docs/adr/0003-inputs-from-hints-and-test-literals.md`.

**Acceptance criteria:** AC3.1–AC3.5.

**Tests to add:**
- `test_ac3_1_default_kept_without_hint`, `test_ac3_1_no_hints_skips`, `test_ac3_1_varargs_never_generated`
- `test_ac3_2_method_self_from_builds`, `test_ac3_2_classmethod_and_staticmethod`
- `test_ac3_3_harvest_examples_and_pools`: positional and keyword mapping, attribute calls skipping `self`, and the caps
- `test_ac3_3_harvest_reads_both_versions`: a literal from a test deleted in head still joins the pool
- `test_ac3_4_alphabet_from_pool_with_digits`
- `test_ac3_5_skip_reasons`: unresolvable hints, an unbuildable type, unpicklable inputs

**Verification (expected output)**
- `make check`: exits 0.
- `uv run pytest -q -k ac3_ -v`: every test listed above passes.

**Planned commits**
1. `feat(harvest): collect literal examples and pools from tests`
2. `feat(strategies): build argument strategies from type hints`
3. `feat(strategies): add harvested pools, alphabets and skip reasons`
4. `docs: add adr for inputs from hints and test literals`

---

## Phase 4: the differential engine and `lockstep check`
**Goal:** `lockstep check` on the demo repo reports the two changes and the one unchanged function, the same way on every run. This is the magic moment.

**Cites:** SPEC §3.2 F4, AC5.1, §4.1, §6.7, §6.8, §6.9, §12.

**Tasks**
- [x] `engine.py`: the per-function loop with the §6.8 settings and property, confirmation reruns, rejection counting, the verdict mapping, the budget, and `Run` driving scan, workers and functions in key order.
- [x] `report.py`: the text report of §4.1, with the wording rule of AC5.5.
- [x] `cli check`, with the text report. Exit 1 when any function is `changed`, otherwise 0; the other `--fail-on` modes come in Phase 5.
- [x] `tests/test_e2e.py::test_e2e_demo_fixture`: steps 1–4 and 6–8 of §12.2. Step 5 (emitted tests) arrives in Phase 5.

**Acceptance criteria:** AC4.1–AC4.8, AC5.1.

**Tests to add:**
- `test_ac4_1_exceptions_compare_by_type`
- `test_ac4_2_demo_fixture_verdicts`
- `test_ac4_3_nondeterministic_function_skipped`: the `time.time_ns()` fixture (`time.time()` is a float near 1.8e9, so `rel_tol=1e-9` treats calls within 1.8 s as equal)
- `test_ac4_4_one_sided_timeout_is_a_change`: head loops forever on one input
- `test_ac4_4_side_effects_skip`: the file-writing fixture
- `test_ac4_5_counterexample_is_shrunk`: for `f(x: int)` that changed only for `x >= 10`, the counterexample is `f(x=10)`
- `test_ac4_6_two_runs_report_the_same`
- `test_ac4_7_budget_skips_the_rest`
- `test_ac4_8_order_only_verdict`
- `test_ac5_1_text_report_shape`

**Verification (expected output)**
- `make check`: exits 0.
- `bash scripts/dev-demo-repo.sh /tmp/lsdemo && cd /tmp/lsdemo && uv run --project "$OLDPWD" lockstep check --base HEAD~1 --head HEAD; echo "exit $?"`: the report of §4.1, with `cart_total` and `parse_price` CHANGED and `format_price` SAME, then `exit 1`.
- The same command again: identical counterexamples.
- `git -C /tmp/lsdemo worktree list`: one line.

**Planned commits**
1. `feat(engine): add differential loop with confirmation reruns`
2. `feat(engine): add verdicts, rejection reasons and run budget`
3. `feat(report): add text report`
4. `feat(cli): add check command`
5. `test: add end-to-end check of the demo fixture`

---

## Phase 5: reports, exit codes, configuration and emitted tests
**Goal:** machine-readable and PR-ready reports, strict configuration, and regression tests that pin the base behaviour.

**Cites:** SPEC §3.2 F5–F7, §4.2, §4.4, §4.5, §4.6, §4.9.

**Tasks**
- [x] `report.py`: JSON schema 1 (§4.4), Markdown (§4.5) and the dependency warning (AC5.6).
- [x] `cli`: `--write`, `--json`, `--fail-on`, `--function`, `--max-examples`, `--timeout`, `--budget`, `--no-color` and `-v`, with the exit codes of §4.9.
- [x] `config.py`: all of `[tool.lockstep]`, with validation (AC6.1).
- [x] `emit.py` (pure), wired to `--emit-tests`.
- [x] Step 5 of the end-to-end test.
- [x] `docs/adr/0004-emitted-tests-pin-base-behaviour.md`.

**Acceptance criteria:** AC5.2–AC5.6, AC6.1, AC7.1–AC7.3.

**Tests to add:**
- `test_ac5_2_json_report_schema`: every key and type of §4.4
- `test_ac5_3_markdown_starts_with_marker`
- `test_ac5_4_fail_on_modes`
- `test_ac5_5_no_forbidden_words`: text, JSON and Markdown
- `test_ac5_6_dependency_change_warning`
- `test_ac6_1_unknown_key_exits_2`, `test_ac6_1_cli_overrides_config`
- `test_ac7_1_one_file_per_module`, `test_ac7_2_unemittable_values_reported`, `test_ac7_3_emitted_tests_pass_on_base_fail_on_head`
- `test_emit_dataclass_values_round_trip`

**Verification (expected output)**
- `make check`: exits 0.
- In `/tmp/lsdemo`: `uv run --project "$OLDPWD" lockstep check --base HEAD~1 --head HEAD --write json=/tmp/r.json --write markdown=/tmp/r.md --emit-tests /tmp/emitted`, then:
  - `jq -r .verdict /tmp/r.json`: `changed`
  - `head -1 /tmp/r.md`: `<!-- lockstep-report -->`
  - `git worktree add /tmp/lsbase HEAD~1 && PYTHONPATH=/tmp/lsbase/src uv run --project "$OLDPWD" pytest -q /tmp/emitted`: 2 passed; with `PYTHONPATH=/tmp/lsdemo/src`: 2 failed. Then `git worktree remove /tmp/lsbase`.

**Planned commits**
1. `feat(report): add json and markdown reports`
2. `feat(config): validate tool.lockstep settings`
3. `feat(cli): add output, filter and fail-on options`
4. `feat(emit): write regression tests that pin base behaviour`
5. `docs: add adr for emitted regression tests`

---

## Phase 6 (∥ 7): pytest plugin and `lockstep demo`
**Goal:** `pytest --lockstep` and `lockstep demo` work, and the demo shows the magic moment on a clean machine in seconds.

**Cites:** SPEC §3.2 F8–F9, §4.3, §4.8.

**Tasks**
- [x] `plugin.py`: the options, a session-level collector and items (with `tryfirst=True`), lazy session state, teardown in `pytest_sessionfinish`, and `LockstepOrderWarning`. Without `--lockstep`, no engine module is imported.
- [x] `demo.py`: `build_repo(dest)` through `gitx`, with the fixed identities and dates of §4.8, the `demo` command, and the expected-result check of AC9.2.
- [x] Make `tests/support.make_demo_repo` call `demo.build_repo`. Delete `scripts/dev-demo-repo.sh`, and point CONTRIBUTING at `lockstep demo --keep` instead.
- [x] Check the wheel: `uv build`, then confirm with `python -m zipfile -l dist/*.whl` that it holds `pytest_lockstep/demo_fixture/head/src/shop/pricing.py.txt` and `pytest_lockstep/py.typed`.

**Acceptance criteria:** AC8.1–AC8.3, AC9.1–AC9.3.

**Tests to add:**
- `test_ac8_1_inactive_without_flag`
- `test_ac8_2_items_per_entry`: with `pytester`, the demo repo and `--lockstep --lockstep-base HEAD~1`, expect 4 passed (the repo's 3 tests and `format_price`) and 2 failed
- `test_ac8_2_order_only_warns`
- `test_ac8_3_k_selects_lockstep_items`, `test_ac8_3_session_cleanup_leaves_no_orphans`
- `test_ac9_1_demo_prints_report`, `test_ac9_2_demo_exit_codes`, `test_ac9_3_demo_under_60_seconds`

**Verification (expected output)**
- `make check`: exits 0.
- `time uv run lockstep demo; echo "exit $?"`: the report, `exit 0`, well under 30 seconds.
- `uv run lockstep demo --keep`, then in the printed directory: `uv run --project "$OLDPWD" pytest --lockstep --lockstep-base HEAD~1 -q -o pythonpath=src`: 2 failed, 4 passed.

**Planned commits**
1. `feat(plugin): add --lockstep items for changed functions`
2. `feat(demo): add demo command with the shop fixture`
3. `test: build the end-to-end repo with demo.build_repo`
4. `build: ship the demo fixture and py.typed in the wheel`

---

## Phase 7 (∥ 6): GitHub Action and README
**Goal:** the Action posts a sticky report on a real PR, and the README makes the case for the tool.

**Cites:** SPEC §3.2 F10, §3.3, §4.7, §7, §12.3.

**Tasks**
- [x] `action.yml` (composite), `scripts/action-install.sh` and `scripts/action-run.sh`, as §4.7, with inputs passed only through `env:`.
- [x] `tests/test_action_scripts.py`: run `action-run.sh` with a stub `PYTHON` (a script that writes canned JSON and Markdown reports and exits 1) and a stub `gh` on `PATH`, using temp files for `GITHUB_STEP_SUMMARY` and `GITHUB_OUTPUT`.
- [ ] The playground (§12.3). Ask the human before creating `<owner>/lockstep-playground`. Push the fixture's base commit with the §4.7 workflow pinned to this branch's SHA, open a PR with the head commit, then push a second commit. Record the run URL and the comment URL in PROGRESS.
- [x] README: the pitch; a spot for the demo GIF; a quickstart (install, `lockstep demo`, `lockstep check`, `pytest --lockstep`, the Action YAML); how it works, with the §5 diagram; what it checks and what it doesn't (§3.3, §7); the comparison rules in brief; limitations; a "Measured results" section for Phase 8; the license.
- [ ] Ask the human to record the demo GIF of `lockstep demo` (for example with `vhs` or asciinema and `agg`) and save it as `docs/demo.gif`.

**Acceptance criteria:** AC10.1–AC10.4. The README has every section listed above, and `bash -n` passes on both scripts.

**Tests to add:**
- `test_ac10_1_summary_and_verdict_output`
- `test_ac10_2_updates_existing_comment`, `test_ac10_2_creates_comment_when_none`, `test_ac10_2_read_only_token_warns`
- `test_ac10_3_refuses_pull_request_target`
- `test_action_passes_exit_code_through`

**Verification (expected output)**
- `make check`: exits 0.
- On the playground PR: a failed job, the report in the job summary, and one comment listing `shop.cart:cart_total` and `shop.pricing:parse_price`.
- After the second push: `gh api repos/<owner>/lockstep-playground/issues/1/comments --jq 'length'`: `1`.

**Planned commits**
1. `feat(action): add composite action and install script`
2. `feat(action): add run script with summary and sticky comment`
3. `test: cover action scripts with stub python and gh`
4. `docs: write the readme`

---

## Phase 8: false-alarm measurement, hardening and v1.0.0
**Goal:** published numbers that justify trusting Lockstep, fixes for whatever the measurement exposes, and v1.0.0 on PyPI with a matching Action tag.

**Cites:** SPEC §8.6, §9.3, §10.

**Tasks**
- [x] Confirm or replace each of the 10 repos in §9.3: it needs typed, mostly pure functions and refactor commits. Write `measure/repos.toml`.
- [x] `measure/measure.py`, as §9.3, with a `--summary` flag that prints the counts and a final gate line, `PASS` or `FAIL`.
- [ ] Run it. Ask the human to label each reproduced finding as a real behaviour change or a tool artifact. Fix each artifact with a test, or document it, and rerun until the gate passes. Write `docs/MEASUREMENT.md` and fill the README's "Measured results" section.
- [x] For each real behaviour change in someone's library, draft an upstream issue in `measure/out/issues/` for the human to review and file. Never file it yourself.
- [x] Anything else the runs exposed (timeouts, import quirks) gets a test named after the criterion it protects.
- [x] Version 1.0.0: `__version__`, `pyproject.toml`, and a `## [1.0.0] - <date>` CHANGELOG section. Add `test_version_matches_pyproject`.
- [ ] `.github/workflows/release.yml`, as §8.6. Create the `pypi` environment with `gh api -X PUT "repos/{owner}/{repo}/environments/pypi"`, and confirm with the human that the PyPI pending publisher exists (§10).
- [ ] Push, open the PR, and wait for CI.

**After the human merges the Phase 8 PR** (a short follow-up session):
1. `git switch main && git pull --ff-only`, then `git tag -a v1.0.0 -m "Lockstep 1.0.0"`. Ask the human to run `git push origin v1.0.0` themselves. The permissions deny tag pushes, because a tag publishes to PyPI and can't be undone.
2. Watch the release run with `gh run watch`.
3. In a fresh venv: `uvx --from pytest-lockstep==1.0.0 lockstep demo` must exit 0.
4. Check that the GitHub release carries the CHANGELOG notes, and record everything in PROGRESS.

**Acceptance criteria**
- The §9.3 gate passes, and `docs/MEASUREMENT.md` holds the numbers.
- `uv build` produces a wheel whose metadata includes the README (`Description-Content-Type: text/markdown`) and that contains the demo fixture and `py.typed`.
- After the tag: PyPI lists 1.0.0, `lockstep demo` from PyPI exits 0, and the GitHub release has the CHANGELOG notes.

**Tests to add:** one per hardening fix, plus `test_version_matches_pyproject`.

**Verification (expected output)**
- `uv run python measure/measure.py --summary`: the gate line reads `PASS`.
- `uv build && python -m zipfile -l dist/pytest_lockstep-1.0.0-py3-none-any.whl | grep -E 'demo_fixture/head/src/shop/pricing.py.txt|py.typed'`: two lines.

**Planned commits**
1. `chore(measure): add measurement script and repo list`
2. `fix: …`, one per artifact, each with its test
3. `docs: publish the false-alarm measurement`
4. `ci: add release workflow with trusted publishing`
5. `chore: release 1.0.0`

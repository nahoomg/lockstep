# Lockstep

Lockstep is a Python CLI, pytest plugin and GitHub Action. For every function a change touched, it runs the base and head versions in two worker processes on the same Hypothesis-generated inputs. It compares what each one returned, raised or mutated, confirms and shrinks any difference, and can write a pytest regression test that pins the old behaviour. Distribution `pytest-lockstep`, import package `pytest_lockstep`, CLI `lockstep`.

Docs, read by path (don't @-import them): spec `docs/SPEC.md`, phases `docs/PLAN.md`, session log `docs/PROGRESS.md`, decisions `docs/adr/`, background `docs/RESEARCH.md`, measurement results `docs/MEASUREMENT.md` (from Phase 8).

## Session protocol (every session)
1. Read `docs/PLAN.md` and `docs/PROGRESS.md` first, then the `docs/SPEC.md` sections the current phase cites.
2. Work only on the next unchecked phase. Never start the phase after it.
3. Before ending: tick finished tasks in `docs/PLAN.md`, append a `docs/PROGRESS.md` entry from its template, and commit both.
4. The `ship-phase` skill (`/ship-phase`) runs the whole loop for one phase.

## Commands
- Set up: `uv sync`
- Run: `uv run lockstep <command>` (SPEC §4.1). `uv run lockstep demo` shows the magic moment.
- Before every commit: `make check` (ruff format check, ruff lint, mypy strict on `src`, all tests)
- All tests: `uv run pytest -q`
- One test: `uv run pytest -q -k ac4_2`
- Types only: `uv run mypy`
- Format: `make fmt`

## Architecture boundaries (what may import what)
- `cli` parses arguments, prints, and maps errors to exit codes. It's the only module that writes to stdout or calls `sys.exit`. `plugin` reports through pytest instead.
- `gitx` runs every git process, with the environment of SPEC §6.1. No other module calls git.
- `pool` starts, talks to, restarts and stops worker processes (process group, deadline, cleanup). No other module uses `subprocess`, except `gitx`.
- `worker` is the child-process entry point (`python -m pytest_lockstep.worker`). It imports only the standard library plus `canon`, `protocol` and `sandbox`, and never hypothesis or pytest.
- `canon`, `protocol` and `sandbox` import only the standard library. `protocol` is the only module that imports `pickle`, and ruff enforces that (SPEC §8.3).
- `changes`, `harvest`, `report` and `emit` are pure: they take strings and data and return data. Their callers do the file and git access.
- `strategies` builds Hypothesis strategies. `engine` runs the differential loop for one function and owns verdicts. `config` parses `[tool.lockstep]`. `demo` builds the demo repo.
- `__init__.py` holds only `__version__`, so a worker starts fast.

## Rules that differ from defaults
- Runtime dependencies are hypothesis and pytest only. Dev tools are ruff and mypy. Ask the human before adding any dependency.
- The parent process never calls a changed function; only workers do. The parent imports head modules only to read type hints and build inputs.
- Never touch the user's checkout: working tree, index, stash, refs, hooks or config. Base and head worktrees live under Lockstep's temp directory and are always removed, including on errors and Ctrl-C.
- Every worker gets its own process group, a deadline and cleanup. Killing the leader alone isn't enough.
- Install the audit hook only inside workers. Audit hooks can't be removed, so a hook in the parent or in pytest would leak into the user's session.
- Report wording: never say "equivalent", "proven" or "verified". Say "no difference found in N examples".
- stdout carries the command's result (text, or JSON with `--json`) and nothing else. Diagnostics go to stderr.
- Errors are typed (`LockstepError` subclasses, each carrying an exit code). No bare `except:`. A function Lockstep can't check gets a reason, never a crash.

## Testing rules
- Every acceptance criterion in `docs/SPEC.md` has at least one test named after it (`test_ac4_4_one_sided_timeout_is_a_change`). The one exception is AC10.4, which is checked by hand on the playground repo.
- Tests build git repos in `tmp_path` with `tests/support.py`, using a fixed author, committer and dates so SHAs are stable. They never touch the developer's own repos.
- Every test that starts workers uses the `no_orphans` fixture, which fails if a worker process is left behind.
- Tests never use the network. Plugin tests use pytest's `pytester` fixture.
- Never weaken, skip or delete a test to make it pass. If a test is wrong, fix it in its own `test:` commit that explains why.

## Git rules
- One branch per phase, `phase-<N>-<slug>`, cut from an up-to-date main: `git switch main && git pull --ff-only`.
- Conventional Commits, one logical change per commit, subject at most 72 characters. Use the planned messages in `docs/PLAN.md`.
- From the first code commit on, every commit passes `make check`.
- Never commit secrets, `.env` files, or `.claude/state/`.
- Never force-push and never push to main. The only push to main is Phase 0's initial `gh repo create --push`.
- One PR per phase, opened with `gh pr create`. The human merges it with a merge commit.

## Known gotchas
- An editable install or a `.pth` file can make the base worker import the head version, and then every check passes. That's why each worker checks that every module it loads comes from its own root (SPEC §6.4, AC2.6). Never weaken that check.
- The base worktree holds only committed files. Generated files (`_version.py` from setuptools-scm, compiled extensions) are missing there, so the base import can fail. Report that as `base-import-failed`, with the error.
- `signal.setitimer` only interrupts Python bytecode in the worker's main thread. A call stuck in C code needs the parent's deadline and a process-group kill.
- Pickle sends classes by reference, so each worker resolves `shop.cart.Line` to its own version. That's the point. Local classes, lambdas and open files can't be sent; those inputs are rejected with a reason.
- Hypothesis: use `derandomize=True` so CI gets the same inputs on every run, and `database=None` so nothing is written into the user's repo. `Unsatisfiable` means every example was rejected, and `Flaky` means a result didn't reproduce. Map both to skip reasons, never to crashes.
- `typing.get_type_hints` evaluates string annotations against module globals and can raise. That's `unresolvable-hints`, not a crash.
- The plugin's `pytest_collection_modifyitems` runs with `tryfirst=True`, so `-k` and `-m` filter Lockstep's items like any other test.
- The demo fixture is data. Its files end in `.txt` so ruff, mypy and pytest leave them alone, and `demo` strips the suffix when it writes them out.
- The Stop hook blocks the end of a turn while ruff, mypy or the tests fail, and gives up after 3 tries. Only the human may create `.claude/state/allow-red` to pause it.
- Pro plan limits: one phase per session. If usage runs low, stop at a green commit, write PROGRESS with the exact next step, and end the session.

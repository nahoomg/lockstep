# Lockstep: specification (v1.0.0)

## 1. Summary

Lockstep answers one question about a change to Python code: did any changed function start behaving differently? It finds every function whose code changed between a base and a head, plus same-module functions that use a changed name. It runs the base and head versions in two separate worker processes on the same inputs and compares the outcomes. Inputs come from Hypothesis strategies built from type hints and from literal values in the project's tests. When outcomes differ, Lockstep confirms the difference with reruns, shrinks it to a minimal input, and reports the call, what it did before and what it does now. It can also write a pytest test that pins the base behaviour.

It ships as one Python distribution, `pytest-lockstep`, with three front ends: the `lockstep` CLI, a pytest plugin (`pytest --lockstep`), and a composite GitHub Action in the same repository.

## 2. Problem and user

The user is a developer whose agent, or teammate, says "refactor only, no behaviour change", and whose test suite passes. Passing tests is weak evidence. In a 2026 study, 19–35% of LLM-generated refactorings across six models changed behaviour, and about 21% of those still passed every existing test (docs/RESEARCH.md). Checking a refactor line by line for equivalence is slow and error-prone, and it's exactly the review that gets skipped.

Lockstep turns the claim into a check. In the demo, an agent's refactor of `parse_price` passes the project's tests, and seconds later Lockstep shows that `parse_price('-0')` returned 0 before and raises `ValueError` now, then writes the regression test.

The second user is a reviewer in CI. The GitHub Action posts the same findings as a PR comment.

## 3. Scope

### 3.1 Terms
- **Base and head:** the two versions compared. Base is a git ref. Head is a git ref, or the working tree (the default, uncommitted changes included).
- **Import root:** a directory placed first on `sys.path` for one version, for example `<tree>/src`. Set by `paths` (§4.2).
- **Changed function:** a function or method present in both versions under the same module and qualified name, whose fingerprint differs (§6.2).
- **Dependent:** a function with the same fingerprint in both versions that loads, by name, a module-level name of the same module that changed (§6.2).
- **Key:** `<module>:<qualname>`, for example `shop.pricing:parse_price` or `shop.cart:Cart.total`.
- **Worker:** a child process that imports one version and calls functions on request (§6.4).
- **Outcome:** what one call did: `return`, `raise`, `timeout`, `blocked`, `crash` or `too-large`, plus any change to its arguments (§6.7). `return` and `raise` are normal outcomes; the others aren't.
- **Example:** one set of arguments, sent to both workers.
- **Verdict:** for each function, one of `changed`, `order-only`, `same` or `skipped` (§6.9).

### 3.2 MVP features and acceptance criteria

**F1. Base, head and changed functions** (§6.1, §6.2, §6.3)
- **AC1.1** `--base auto` resolves to `git merge-base HEAD origin/HEAD` when `origin/HEAD` exists, otherwise `git merge-base HEAD main`, otherwise it exits 3 with "pass --base". An explicit ref is resolved with `git rev-parse --verify <ref>^{commit}`; a bad ref exits 3.
- **AC1.2** The base tree, and the head tree when `--head REF` is given, are created with `git worktree add --detach` under Lockstep's temp directory, outside the repository. They're removed when the run ends: normally, on an error, or on SIGINT or SIGTERM. `git worktree list` is the same before and after.
- **AC1.3** No Lockstep command changes the user's checkout. HEAD, the index, `git status --porcelain=v2`, `git stash list`, every ref, hooks and config are identical before and after.
- **AC1.4** Changed files are the `.py` files that `git diff --name-only -z <base> [<head>]` reports under an import root, plus, when head is the working tree, untracked `.py` files from `git ls-files --others --exclude-standard -z`, minus the `exclude` globs (§4.2). A file present in only one version produces `new` or `removed` entries, not checks.
- **AC1.5** A function is changed when its fingerprint differs: the `ast.dump(..., include_attributes=False)` of its definition, with a leading docstring removed. Edits to docstrings, comments or formatting alone are not changes.
- **AC1.6** A function with an unchanged fingerprint is a dependent when its body loads, by name, a module-level name of the same module that changed: a changed function, or a top-level assignment, import or class whose statement fingerprint changed. Its entry names the changed name ("uses `_PRICE`, which changed").
- **AC1.7** Every entry gets a checkability result before any project code runs. Entries that can't be checked get one of these reason codes: `async`, `generator`, `property`, `nested`, `overload`, `signature-changed`, `new`, `removed`, `ignored`, `syntax-error` (§6.2).
- **AC1.8** `lockstep scan` prints one line per entry: file, head line, key, status (`changed`, `dependent`, `new` or `removed`) and checkability. `--json` prints the same entries as a list in the §4.4 shape, without results. It runs no project code.

**F2. Workers and the side-effect guard** (§6.4, §6.5)
- **AC2.1** There is one long-lived worker per version, started as `[sys.executable, "-m", "pytest_lockstep.worker", "--root", <import root>]` in a new process group. Its working directory and `HOME` are a fresh temp directory, and its environment is the scrubbed one of §6.5.
- **AC2.2** Requests and replies are length-prefixed pickles (§6.4). The user's own prints, including prints from C code, can't corrupt the protocol: the worker keeps a private copy of fd 1 for replies and points fd 1 at `/dev/null`.
- **AC2.3** A call that runs past `timeout` returns `("timeout", seconds)`. The worker interrupts it with `SIGALRM`. If no reply arrives within `timeout + 2` seconds, the parent kills the worker's process group, starts a new worker, reloads its functions and records the timeout.
- **AC2.4** While a module loads and while a call runs, the audit hook blocks network access, subprocesses, signals to other processes, and writes, renames or deletes outside the worker's temp directory. A blocked call returns `("blocked", "<event>: <detail>")`, even when the user's code catches the exception, because the hook raises a `BaseException` subclass and also records the event.
- **AC2.5** A worker that dies (a segfault, `os._exit`) gives `("crash", returncode)`, and the parent starts a new one. A reply larger than 64 MiB gives `("too-large", size)`.
- **AC2.6** After loading a module, the worker checks that the file of every loaded module from the project's top-level packages is under its own import root. On a mismatch the load fails with kind `root-mismatch`, and the function is skipped as `base-import-failed` or `head-import-failed`, with both paths in the message. Tests cover an editable-install `.pth` path and a meta-path finder, each pointing at the other tree.
- **AC2.7** `random` is seeded with 0 before every call, and `numpy.random` too when numpy is already imported. Workers run with `PYTHONHASHSEED=0`.
- **AC2.8** `close()` ends both workers: it closes stdin, waits up to 5 seconds, then kills the process group. No worker outlives the run, including a run that ends with an exception.

**F3. Inputs** (§6.6)
- **AC3.1** Strategies come from `typing.get_type_hints` on the head function, through `st.from_type`. A parameter with a default and no hint keeps its default. A parameter with neither makes the function `no-hints`, unless the harvest found values for it (AC3.3). `*args` and `**kwargs` are never generated.
- **AC3.2** Methods get `self` from `st.builds(<head class>)`. Class methods and static methods get no generated first argument.
- **AC3.3** The harvest reads the test files of both versions (the `tests` setting, §4.2). For each call to the function's name, written `name(...)` or `obj.name(...)`, it takes every argument that `ast.literal_eval` accepts. A call whose required arguments are all literal becomes an explicit example, up to 50 per function. Every literal also joins its parameter's value pool, up to 100 values per parameter.
- **AC3.4** A `str` parameter whose pool holds strings also draws from `st.text` over the characters seen in those strings, plus `0123456789-+., ` when any of them contains a digit, with `max_size=12`.
- **AC3.5** Hints that can't be evaluated give `unresolvable-hints`. A type `st.from_type` can't build gives `cannot-build-inputs`, naming the type. An example that can't be pickled in the parent, or can't be unpickled in a worker (for example, a class that exists only in head), is rejected as `unpicklable`; it never becomes a `raise` outcome. When every example is rejected for that reason, or it's the most common rejection (AC4.4), the function is `unpicklable-input`.

**F4. The differential check** (§6.7, §6.8)
- **AC4.1** Each example goes to both workers. Outcomes compare by the rules of §6.7: return values as canonical trees, raised exceptions by qualified type (with `exceptions = "type"`), and argument mutations by the same rules as return values.
- **AC4.2** For the demo fixture (§12), `shop.pricing:parse_price` is `changed`: base returns an `int` and head raises `ValueError`, on an input that contains `-`. `shop.cart:cart_total` is `changed`, with a base result exactly 1 higher than head's. `shop.pricing:format_price` is `same` after at least 100 examples.
- **AC4.3** A candidate difference is confirmed by running the same example twice more on both sides. If either side's outcome changes between runs, the example counts as nondeterministic and is rejected. Three or more nondeterministic examples skip the function as `nondeterministic`.
- **AC4.4** A one-sided `timeout`, `blocked` or `crash`, where one side has a normal outcome and the other doesn't, is a difference once confirmed; the confirmation reruns use twice the timeout. When both sides are non-normal, the example is rejected. A `too-large` outcome on either side rejects the example. When at least 20 examples were tried and more than half were rejected, the function is skipped by the most common rejection: blocked → `side-effects`, timeout → `timeouts`, crash → `crashes`, unpicklable → `unpicklable-input`, too-large → `too-large` (ties in that order).
- **AC4.5** The reported counterexample is the shrunk one: the arguments of the last failing call Hypothesis makes, which is its replay of the minimal example.
- **AC4.6** Hypothesis runs with `derandomize=True`, so two runs on the same commits report the same counterexamples. A test runs the demo twice and compares the JSON reports, ignoring timings.
- **AC4.7** Functions are checked one at a time, in key order. Once `budget` seconds have passed, the remaining functions are skipped as `budget`.
- **AC4.8** Dicts that hold the same items in a different order give `order-only`, not `changed`. Floats compare with `math.isclose(rel_tol=float_rel_tol)`, `nan` equals `nan`, and `-0.0` equals `0.0`.

**F5. Reports and exit codes** (§4.1, §4.4, §4.5, §4.9)
- **AC5.1** The text report lists every entry, changed ones first, each changed one with its counterexample as a Python call and "before:" and "now:" lines, then a summary line. Skipped entries show their reason code and message.
- **AC5.2** `--write json=PATH` writes the schema of §4.4. `--json` prints it to stdout instead of the text report.
- **AC5.3** `--write markdown=PATH` writes the PR comment of §4.5. Its first line is `<!-- lockstep-report -->`.
- **AC5.4** Exit codes follow §4.9. `--fail-on changed` (the default) exits 1 when any function is `changed`; `--fail-on order` also fails on `order-only`; `--fail-on never` exits 0 after any completed run.
- **AC5.5** No report, in any format, contains "equivalent", "proven" or "verified". A test greps every format's output.
- **AC5.6** When `pyproject.toml`, `uv.lock`, `poetry.lock` or any `requirements*.txt` differs between base and head, every report carries a warning that both versions ran against the dependencies installed now.

**F6. Configuration** (§4.2)
- **AC6.1** `[tool.lockstep]` in the repository's `pyproject.toml` sets defaults, and CLI flags override them. Unknown keys and wrong types exit 2, naming the key.
- **AC6.2** Without `paths`, the import root is `src` when `<repo>/src` exists, otherwise the repository root.

**F7. Emitted regression tests** (§4.6)
- **AC7.1** `--emit-tests DIR` writes one file per module that has a `changed` function, `DIR/test_lockstep_<module with dots as underscores>.py`, replacing earlier output for that module.
- **AC7.2** A test is emitted only when every argument and the base outcome are emittable (§4.6), and the difference isn't only in argument mutation. Otherwise the report says "no test emitted" and why.
- **AC7.3** For the demo fixture, the emitted tests pass on the base tree and fail on the head tree, for both changed functions. The test runs pytest on each tree.

**F8. pytest plugin** (§4.3)
- **AC8.1** Without `--lockstep`, the plugin adds nothing and imports none of Lockstep's engine modules. A `pytester` test checks `sys.modules`.
- **AC8.2** `pytest --lockstep [--lockstep-base REF]` adds one item per scan entry, with node ID `lockstep::<key>`. Changed functions fail with their counterexample, skipped ones show as skipped with their reason, and `order-only` passes with a `LockstepOrderWarning`.
- **AC8.3** `-k` and `-m` select Lockstep items like any other test. Workers and worktrees are created once per session and cleaned up at the end of it.

**F9. Demo** (§4.8)
- **AC9.1** `lockstep demo` builds the §12 repository in a temp directory, runs `check --base HEAD~1 --head HEAD`, prints the text report, and removes the directory unless `--keep` is given. It needs only git and the installed package.
- **AC9.2** It exits 0 when the report matches AC4.2. Otherwise it exits 4 with "the demo didn't reproduce; please open an issue".
- **AC9.3** It finishes in under 30 seconds on a laptop. A test fails if it takes more than 60.

**F10. GitHub Action** (§4.7)
- **AC10.1** `action.yml` installs Lockstep from the action's own checkout into the workflow's Python, runs `check` with the PR's base and head SHAs, appends the Markdown report to the job summary, sets the `verdict` output, and exits with Lockstep's exit code.
- **AC10.2** With `comment: true`, it updates its earlier comment, found by the `<!-- lockstep-report -->` marker, or creates one. On a read-only token (pull requests from forks) it prints a warning and continues.
- **AC10.3** It refuses `pull_request_target` with an error and exit code 2.
- **AC10.4** On the playground repo, a PR that applies the demo fixture's head commit gets a comment listing both changed functions, and the job fails. This one is checked by hand (§12.3) and recorded in PROGRESS; it has no automated test.

### 3.3 Non-goals
- Proving equivalence (symbolic execution, SMT solvers). Lockstep searches for counterexamples.
- Functions that need files, a network, a database or a running service. They're reported as `side-effects`, never checked through mocks.
- Async functions, generators and properties. They're v0.2 candidates.
- Dependents in other modules, renamed functions and moved modules. A moved function shows up as `removed` plus `new`.
- Running the project's test suite. That's Goalpost's job.
- Inputs for untyped parameters beyond the harvested values. Inferring them from call sites in the tests is a v0.2 idea.
- Windows. macOS probably works, but CI covers Linux only.

### 3.4 Cut line (if behind schedule)
Cut in this order: the Action's sticky comment (keep the job summary); dataclass values in emitted tests (keep literals); the dependency warning (AC5.6); `--lockstep-emit` in the plugin; `scan --json`. Never cut the root-mismatch check (AC2.6), the side-effect guard, confirmation reruns, the checkout invariant (AC1.3), derandomized runs, or the wording rule (AC5.5).

## 4. Interfaces

### 4.1 CLI
```text
lockstep check [--base REF] [--head REF] [--paths DIR ...] [--function GLOB ...]
               [--max-examples N] [--timeout SECONDS] [--budget SECONDS]
               [--fail-on {changed,order,never}] [--emit-tests DIR]
               [--write json=PATH] [--write markdown=PATH] [--json] [--no-color] [-v]
lockstep scan  [--base REF] [--head REF] [--paths DIR ...] [--json]
lockstep demo  [--keep]
lockstep --version
```
- `--base` defaults to `auto` (AC1.1). `--head` defaults to the working tree.
- `--function` takes `fnmatch` globs over keys, for example `shop.pricing:*`.
- `--write` may repeat. The formats are `json` and `markdown`.
- `-v` prints worker logs and per-function example counts to stderr.
- Colour is used only when stdout is a TTY and `NO_COLOR` is unset. `--no-color` turns it off.
- `python -m pytest_lockstep` is the same CLI.

The text report for the demo looks like this (SHAs differ):
```text
Lockstep 1.0.0: base 3f1c2ab, head 9e47d10 (3 functions checked)

CHANGED  shop.cart:cart_total  src/shop/cart.py:13
  cart_total(lines=[Line(sku='', unit_cents=1, quantity=1)], discount_percent=10)
    before: returned 1
    now:    returned 0
CHANGED  shop.pricing:parse_price  src/shop/pricing.py:8
  parse_price(text='-0')
    before: returned 0
    now:    raised ValueError("not a price: '-0'")
SAME     shop.pricing:format_price  no difference found in 202 examples

2 changed · 1 same · 0 skipped · 1.4 s
```

### 4.2 Configuration: `[tool.lockstep]`
```toml
[tool.lockstep]
paths = ["src"]          # import roots, relative to the repo; default: "src" if it exists, else "."
exclude = ["tests/**", "**/test_*.py", "**/*_test.py", "**/conftest.py"]
tests = ["tests"]        # where the harvest looks for literal arguments
max_examples = 200
timeout = 2.0            # seconds per call
budget = 300             # seconds for the whole run
fail_on = "changed"      # changed | order | never
exceptions = "type"      # type | message | any
float_rel_tol = 1e-9
env = []                 # extra environment variable names passed to workers
ignore = []              # key globs never checked, for example "shop.legacy:*"
```

### 4.3 pytest plugin
- Entry point: `[project.entry-points.pytest11] lockstep = "pytest_lockstep.plugin"`.
- Options: `--lockstep` (a flag), `--lockstep-base REF` (default `auto`; head is always the working tree), `--lockstep-max-examples N` and `--lockstep-emit DIR`. The base is a separate option so `pytest --lockstep tests/` can't read `tests/` as a ref. Everything else comes from `[tool.lockstep]`.
- Items hang under a session-level collector named `lockstep`, with node IDs `lockstep::<key>`.
- The scan and both workers are created on the first Lockstep item that runs, and torn down in `pytest_sessionfinish`.

### 4.4 JSON report (`"schema": 1`)
```json
{
  "schema": 1,
  "lockstep": "1.0.0",
  "python": "3.13.18",
  "base": {"ref": "HEAD~1", "sha": "3f1c2ab…"},
  "head": {"ref": "HEAD", "sha": "9e47d10…", "worktree": false},
  "settings": {"max_examples": 200, "timeout": 2.0, "exceptions": "type", "float_rel_tol": 1e-9},
  "verdict": "changed",
  "counts": {"changed": 2, "order-only": 0, "same": 1, "skipped": 0},
  "warnings": [],
  "functions": [
    {
      "key": "shop.pricing:parse_price",
      "file": "src/shop/pricing.py",
      "line": 8,
      "status": "changed",
      "reason": null,
      "detail": null,
      "examples": 111,
      "rejected": {"timeout": 0, "blocked": 0, "crash": 0, "too-large": 0, "nondeterministic": 0, "unpicklable": 0},
      "counterexample": {
        "call": "parse_price(text='-0')",
        "base": {"kind": "return", "repr": "0"},
        "head": {"kind": "raise", "type": "builtins.ValueError", "message": "not a price: '-0'"}
      },
      "emitted_test": null,
      "seconds": 0.07
    }
  ]
}
```
- `head.worktree` is `true` when head is the working tree; then `head.sha` is `HEAD`'s SHA and `head.ref` is `"(working tree)"`.
- `verdict`: `changed` if any function is `changed`; otherwise `order-only` if any is; otherwise `unchanged` if any is `same`; otherwise `nothing-checked`.
- `status`: `changed`, `order-only`, `same` or `skipped`. Entries that weren't checkable appear as `skipped` with their reason.
- `reason` (skipped only) is a code from §6.3. `detail` holds the human-readable message.
- Outcome objects: `{"kind": "return", "repr": …}`, `{"kind": "raise", "type": …, "message": …}`, `{"kind": "timeout", "seconds": …}`, `{"kind": "blocked", "event": …}`, `{"kind": "crash", "returncode": …}`, `{"kind": "too-large", "bytes": …}`. Each gets `"mutated": "<repr of the arguments after the call>"` when the call changed its arguments.
- Scan JSON (`lockstep scan --json`) is the `functions` list with only `key`, `file`, `line`, `status`, `reason` and `detail`.

### 4.5 Markdown report (the PR comment)
1. `<!-- lockstep-report -->`
2. A verdict line: `**Lockstep: 2 functions changed behaviour** (base 3f1c2ab → head 9e47d10)`, or `**Lockstep: no behaviour change found** in 3 functions (200 examples each)`.
3. For each changed function: `### shop.pricing:parse_price` with the file and line, then a `python` code block holding the call with `# before: …` and `# now: …` comments.
4. `<details><summary>Same and skipped (N)</summary>`, one line each.
5. Warnings (AC5.6), then the footer: `No difference found is evidence, not proof. · Lockstep 1.0.0`.

### 4.6 Emitted regression tests
- The file starts with `# Generated by Lockstep 1.0.0 from base <short sha>.` and `# These tests pin the behaviour from before the change. If the change was intended, update or delete them on purpose.`
- One test per changed function, `test_<qualname with dots as underscores>_matches_base`, importing the function from its module.
- If base returned `v`: `result = parse_price('-0')`, then a type check and `assert result == 0`, so `True` against `1` or `1` against `1.0` still fails. The type check is `type(result) is T` where the canonical tree pins the exact type (bool, list, tuple, dataclasses); where it merges types (§6.7) it covers what was merged: `isinstance(result, int) and not isinstance(result, bool)`, `isinstance(result, set | frozenset)`, and the like, and a mapping is compared as `dict(result.items()) == {...}`, so the test passes on base whatever subclass base returned. If base raised `E`: `with pytest.raises(E) as excinfo:` around the call, then `assert type(excinfo.value) is E`, so a subclass raised by head still fails. `E` is imported from its module unless it's a builtin.
- Emittable values: anything whose `repr` round-trips through `ast.literal_eval` to an equal value, and dataclass instances with the default `repr` whose fields are emittable (their class gets imported). A method's test is emitted only when `self` is such a dataclass.
- Lockstep formats the code itself, with lines up to 100 characters; it doesn't depend on a formatter in the user's environment.

### 4.7 GitHub Action (`action.yml`, composite)
Inputs: `base` (default `${{ github.event.pull_request.base.sha }}`), `head` (default `${{ github.event.pull_request.head.sha }}`), `fail-on` (default `changed`), `comment` (default `true`), `python` (default `python`, the interpreter with the project's dependencies), `args` (extra CLI arguments, default empty). Output: `verdict`.

Its steps call two scripts and pass every input through `env:`. An input is never interpolated into a script, which prevents script injection.

**`scripts/action-install.sh`** (`set -euo pipefail`): `"$PYTHON" -m pip install --quiet "$GITHUB_ACTION_PATH"`, then `"$PYTHON" -m pytest_lockstep --version`.

The steps' `env:` also passes `GH_TOKEN: ${{ github.token }}`, `PR_NUMBER: ${{ github.event.pull_request.number }}` and `EVENT_NAME: ${{ github.event_name }}`.

**`scripts/action-run.sh`** (`set -euo pipefail`):
1. If `EVENT_NAME` is `pull_request_target`, print `::error::Lockstep runs the pull request's code. Use it on pull_request, never on pull_request_target.` and exit 2.
2. If `BASE_SHA` or `HEAD_SHA` is empty, print `::error::Lockstep needs a pull_request event, or base and head inputs.` and exit 2.
3. Replace `BASE_SHA` with `git merge-base "$BASE_SHA" "$HEAD_SHA"` when that succeeds: `pull_request.base.sha` is the base branch's tip, and diffing against it would blame the PR for later commits on the base branch. Then run `"$PYTHON" -m pytest_lockstep check --base "$BASE_SHA" --head "$HEAD_SHA" --fail-on "$FAIL_ON" --write json="$RUNNER_TEMP/lockstep.json" --write markdown="$RUNNER_TEMP/lockstep.md" $EXTRA_ARGS` with `set +e` around it, and keep its exit code. `EXTRA_ARGS` is deliberately unquoted: it's the workflow author's input, split into words.
4. If the JSON report exists: append the Markdown report to `$GITHUB_STEP_SUMMARY`, and write `verdict=<verdict>` (read with `jq -r .verdict`) to `$GITHUB_OUTPUT`.
5. If `COMMENT` is `true` and `PR_NUMBER` is set, post the comment:
   1. Find the newest comment whose body starts with `<!-- lockstep-report -->`: `gh api --paginate "repos/$GITHUB_REPOSITORY/issues/$PR_NUMBER/comments" --jq '.[] | select(.body | startswith("<!-- lockstep-report -->")) | .id' | tail -n 1`.
   2. Update it with `PATCH repos/$GITHUB_REPOSITORY/issues/comments/<id>`, or create one with `POST repos/$GITHUB_REPOSITORY/issues/$PR_NUMBER/comments`, sending the body with `-F body=@$RUNNER_TEMP/lockstep.md`.
   3. If that fails, print `::warning::` with the reason and continue.
6. Exit with Lockstep's exit code.

**Usage, from the README:**
```yaml
name: lockstep
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  lockstep:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: python -m pip install -e . pytest
      - uses: nahoomg/lockstep@v1.0.0
```
The job installs the project's dependencies itself, as for its normal tests. `fetch-depth: 0` makes the base commit available for the worktree.

### 4.8 Demo (`lockstep demo`)
1. Check that `git` is on PATH; otherwise exit 3.
2. In a new temp directory, write `common/` and `base/` from the package data (`pytest_lockstep/demo_fixture/`), stripping the `.txt` suffix, and commit as `feat: prices and cart totals`. Then write `head/` over it and commit as `refactor: simplify price parsing and cart total (no behaviour change)`. Both commits use author and committer `Lockstep demo <demo@lockstep.invalid>` and fixed dates, so the SHAs are the same on every machine.
3. Run the check with `--base HEAD~1 --head HEAD` and `paths = ["src"]`. The harvest uses the demo repo's own `tests/`.
4. Print the text report, then: `Your turn: pip install pytest-lockstep in your project, then run lockstep check.`
5. Remove the temp directory, unless `--keep` was given; then print its path.

### 4.9 Exit codes
| Code | Meaning |
|---|---|
| 0 | The run completed, and nothing reached `--fail-on` |
| 1 | The run completed, and at least one function reached `--fail-on` |
| 2 | Usage or configuration error |
| 3 | Git or environment error: not a repository, a bad ref, git missing, a worktree failure |
| 4 | Internal error, or the demo didn't reproduce |

## 5. Architecture

```mermaid
flowchart LR
  CLI[cli] --> ENG[engine]
  PLG[plugin] --> ENG
  DEMO[demo] --> ENG
  ENG --> CH[changes]
  CH --> GX[gitx]
  ENG --> ST[strategies]
  ST --> HV[harvest]
  ENG --> POOL[pool]
  POOL -- pickle frames --> WB["worker (base)"]
  POOL -- pickle frames --> WH["worker (head)"]
  WB --> CN[canon]
  WH --> CN
  WB --> SB[sandbox]
  WH --> SB
  ENG --> RP[report]
  ENG --> EM[emit]
```

| Module (`src/pytest_lockstep/`) | Job |
|---|---|
| `__init__.py`, `__main__.py` | `__version__`; `python -m pytest_lockstep` runs `cli.main` |
| `cli.py` | argparse, output, exit codes |
| `config.py` | `[tool.lockstep]` parsing and validation, with `tomllib` |
| `errors.py` | `LockstepError` and its subclasses, each with an exit code |
| `gitx.py` | git subprocesses: rev-parse, merge-base, diff, show, worktree add, remove and prune |
| `changes.py` | fingerprints, changed functions, dependents, checkability |
| `harvest.py` | literal arguments from test sources |
| `strategies.py` | Hypothesis strategies per parameter |
| `protocol.py` | frames and messages. The only module that imports `pickle`. |
| `canon.py` | canonical value trees and the comparison rules of §6.7 |
| `sandbox.py` | the audit hook and the worker environment |
| `worker.py` | the child-process entry point |
| `pool.py` | the parent side: worker lifecycle, deadlines, restarts |
| `engine.py` | the differential loop per function, confirmation, verdicts, and the whole run |
| `report.py` | text, JSON and Markdown rendering |
| `emit.py` | regression test generation |
| `plugin.py` | the pytest plugin |
| `demo.py`, `demo_fixture/` | the demo repo builder and its data |

The flow for one function: `engine` gets entries from `changes`. For a checkable entry it imports the head function, with the head import root first on `sys.path` and the same root check as AC2.6, and builds strategies. It tells both workers to load the key, then runs the Hypothesis property: pickle the example, `pool.call` on base, `pool.call` on head, `canon.compare`. A candidate difference is confirmed, then the verdict goes to `report` and `emit`.

## 6. Algorithms

### 6.1 Base, head and the git environment
- Every git call is `git -C <repo> …` with the parent's environment minus `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`, plus `GIT_TERMINAL_PROMPT=0`, `GIT_OPTIONAL_LOCKS=0` and `LC_ALL=C`, and a 60-second timeout.
- The repository is `git rev-parse --show-toplevel` from the current directory. Not a repository: exit 3.
- `auto` base: AC1.1.
- The run's temp directory is `tempfile.mkdtemp(prefix="lockstep-")`. It holds `base/`, `head/` (only with `--head REF`), `logs/`, and one directory per worker.
- Worktrees: `git -c core.hooksPath=/dev/null worktree add --detach --quiet <tmp>/base <sha>` with `GIT_LFS_SKIP_SMUDGE=1`, so the repository's post-checkout hook and LFS downloads never run; removal is `git worktree remove --force <path>` followed by `git worktree prune`. At startup the run calls `git worktree prune`, which drops entries left by crashed runs whose directories are gone.
- The CLI turns SIGTERM into `SystemExit`, so `finally` blocks clean up on SIGTERM as on Ctrl-C. The plugin cleans up in `pytest_sessionfinish`.

### 6.2 Changed functions, dependents and checkability
- Changed files: AC1.4. The module name is the path relative to its import root, with `/` replaced by `.`, `.py` dropped, and a trailing `.__init__` dropped.
- Each version of a file is parsed with `ast.parse`. When either side fails to parse, every function in that file is skipped as `syntax-error`.
- Walk: module-level `FunctionDef` and `AsyncFunctionDef` give qualname `name`. `ClassDef` bodies are walked recursively and give `Class.name` and `Outer.Inner.name`. A function defined inside a function is recorded as `nested`.
- Fingerprint: copy the node, drop a leading docstring (a first statement that is an `Expr` holding a `str` `Constant`, replaced by `pass` if the body would be empty), then `ast.dump(node, include_attributes=False)`. Decorators and annotations stay in.
- Top-level names, for dependents: each top-level `Assign`, `AnnAssign`, `AugAssign`, `Import`, `ImportFrom`, function and class maps every name it binds to that statement's `ast.dump(include_attributes=False)`. A class's fingerprint is its header (bases, keywords, decorators) plus its class-level assignments; its methods count separately. A name is changed when its fingerprint differs or it exists in only one version.
- Dependents: a function with an unchanged fingerprint whose body contains `ast.Name` with `ctx=Load` for a changed name. One level only: a dependent of a dependent isn't added.
- Checkability, from the head version's AST (AC1.7):
  - `async`: an `AsyncFunctionDef`.
  - `generator`: a `Yield` or `YieldFrom` in the body, outside nested functions and lambdas.
  - `property`: a decorator `property`, `functools.cached_property`, `cached_property`, or `<name>.setter`, `.getter` or `.deleter`.
  - `overload`: a decorator `overload` or `typing.overload`.
  - `nested`: defined inside a function.
  - `signature-changed`: `ast.dump(node.args)` differs between versions.
  - `ignored`: the key matches an `ignore` glob.
- Line numbers come from the head version.

### 6.3 Reason codes
All reasons a function can be skipped, as used in reports:

| Code | When |
|---|---|
| `new`, `removed` | the function exists in one version only |
| `async`, `generator`, `property`, `overload`, `nested`, `signature-changed`, `ignored`, `syntax-error` | §6.2 |
| `base-import-failed`, `head-import-failed` | the module didn't import in that version, or AC2.6's root check failed. The message holds the error. |
| `not-reachable` | the module imported, but the function isn't an attribute at its qualified name afterwards, for example `del` or rebinding at import time |
| `unresolvable-hints` | `typing.get_type_hints` raised |
| `no-hints` | a required parameter has no hint and no harvested values |
| `cannot-build-inputs` | `st.from_type` can't build a parameter's type; the message names it |
| `unpicklable-input` | every example was rejected because it couldn't be pickled |
| `nondeterministic` | AC4.3, or Hypothesis raised `Flaky` or `FlakyFailure` |
| `side-effects`, `timeouts`, `crashes`, `too-large` | AC4.4 |
| `budget` | AC4.7 |

### 6.4 Workers and the protocol
- Start: as AC2.1, with `stdin` and `stdout` as pipes, `stderr` to `<tmp>/logs/<side>-<n>.log`, `start_new_session=True`, and `cwd`, `HOME` and `TMPDIR` set to a fresh `<tmp>/w-<side>-<n>/`.
- Worker startup, in order:
  1. Keep a private copy of fd 1 for replies (`os.fdopen(os.dup(1), "wb")`), point fd 1 at `/dev/null` with `os.dup2`, and replace `sys.stdout` with a `/dev/null` writer.
  2. Insert `--root` at `sys.path[0]`.
  3. Install the audit hook (§6.5) and the `SIGALRM` handler.
  4. Serve requests until stdin closes, then exit 0.
- A frame is a 4-byte big-endian unsigned length followed by `pickle.dumps(obj, protocol=5)`. A frame is at most 64 MiB in either direction. The worker measures a reply's pickled size before sending it, and sends a `too-large` outcome instead of anything bigger.
- Requests and replies are dicts:
  - `{"op": "hello"}` → `{"ok": True, "pid": int, "python": "3.13.18", "root": str}`
  - `{"op": "load", "key": str, "module": str, "qualname": str, "top": [str, …]}` → `{"ok": True, "file": str}`, or `{"ok": False, "kind": "import" | "attribute" | "root-mismatch", "error": str}`. `top` lists the project's top-level package names, taken from the files under the import roots. After the import, every entry of `sys.modules` named `<top>` or `<top>.…` that has a `__file__` must resolve (`os.path.realpath`) to a path under the root.
  - `{"op": "call", "key": str, "payload": bytes, "timeout": float}` → `{"ok": True, "outcome": tuple, "mutated": tree or None, "seconds": float}`. The parent makes `payload` with `pickle.dumps((args, kwargs))`. The worker unpickles it with the audit hook armed, because unpickling can run user code.
- Parent deadline (`pool`): after sending a request, wait for the reply with `selectors` for `timeout + 2` seconds (60 seconds for `load`). When the deadline passes, the parent runs `os.killpg(pgid, SIGKILL)`, reaps the process, starts a fresh worker, replays every `load` it had made, and returns `("timeout", timeout)`. On EOF it reaps the process, returns `("crash", returncode)` and restarts the worker the same way.
- The parent applies the root check to the head modules it imports itself.

### 6.5 Sandbox: environment and audit hook
- The worker's environment is built from nothing: `PATH` (inherited); `HOME` and `TMPDIR` (the worker's temp directory); `LANG=C.UTF-8`, `LC_ALL=C.UTF-8`, `TZ=UTC`; `PYTHONHASHSEED=0`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONIOENCODING=utf-8`; `VIRTUAL_ENV` when set; `LOCKSTEP_WORKER=1`; and every variable named in `env` (§4.2) that the parent has. Nothing else passes through, so no tokens or cloud credentials reach the project's code.
- The hook is armed during `load` (the import) and during `call` (unpickling, the call and building the canonical tree), and disarmed otherwise.
- Blocked at any path: `socket.connect`, `socket.bind`, `socket.sendto`, `socket.getaddrinfo`, `socket.gethostbyname`, `subprocess.Popen`, `os.system`, `os.exec`, `os.posix_spawn`, `os.spawn`, `os.fork`, `os.forkpty`, `os.kill`, `os.killpg`, `webbrowser.open`.
- Blocked when the path resolves outside the worker's temp directory: `open` with a write mode (`w`, `a`, `x` or `+`) or write flags (`O_WRONLY`, `O_RDWR`, `O_APPEND`, `O_CREAT`, `O_TRUNC`); `os.remove`, `os.rename`, `os.rmdir`, `os.mkdir`, `os.chmod`, `os.chown`, `os.truncate`, `os.symlink`, `os.link`; `shutil.rmtree`, `shutil.copyfile`, `shutil.move`. Relative paths resolve against the worker's working directory; a file descriptor argument is allowed.
- On a blocked event the hook records it in a module-level variable and raises `SideEffectBlocked`, a `BaseException` subclass. The worker turns either signal into a `blocked` outcome.
- This is a detector, not a security boundary: C extensions, `ctypes` and file descriptors opened earlier bypass audit hooks. The README and §7 say so.
- The parent is not guarded. It imports head modules (running their import-time code) and builds inputs (running constructors such as `__init__` and `__post_init__`) in the user's own environment. Only the calls being compared run in workers.

### 6.6 Inputs
**6.6.1 The head function.** The parent puts the head import root at `sys.path[0]`, imports the module, applies the root check, and resolves the qualname with a `getattr` chain (keeping the class for methods). It reads `inspect.signature(fn)` and `typing.get_type_hints(fn)`. Before importing, it drops from `sys.modules` every module named `<top>` or `<top>.…` whose file isn't under the head root, so a module imported earlier from another tree can't stand in for head. This matters in Lockstep's own tests, which build many repos in one process. In the pytest plugin, head is the working tree the session already imported from, so nothing is dropped.

**6.6.2 Harvest** (`harvest.harvest(sources, name, signature) -> Harvest`, pure). As AC3.3. Positional arguments map to the head signature's positional parameters in order, skipping `self` or `cls` when the call is an attribute call on a method. Keyword arguments map by name, and unknown names are ignored. A starred argument ends positional mapping for that call.

**6.6.3 Strategy per parameter.** `st.one_of` of: `st.sampled_from(pool)` when the pool isn't empty; for `str` hints, `st.text(alphabet=…, max_size=12)` as in AC3.4; and `st.from_type(hint)`. A parameter with a pool but no hint uses `st.sampled_from(pool)` alone. An example is `st.fixed_dictionaries` over the generated parameters. Positional-only parameters are sent positionally, everything else by keyword. Explicit examples from the harvest are added with `@example`.

**6.6.4 Pickling.** The parent pickles each example. A `pickle.PicklingError`, `TypeError` or `AttributeError` rejects it with `hypothesis.reject()` and counts it as `unpicklable`.

### 6.7 What counts as the same behaviour
The worker builds a canonical tree of each value, so live objects never cross between processes. In every string, repr and exception message, the worker's own root path is replaced by `<root>` and its working directory (also its `HOME` and `TMPDIR`) by `<cwd>`: base and head run from different worktrees and directories, so a value holding one of those paths (`__file__`, a captured frame, a path resolved against the cwd) would otherwise differ for that reason alone. Memory addresses (` at 0x7f…`) are dropped from reprs for the same reason.

| Value | Canonical form |
|---|---|
| `None`, `int` (not `bool`), `str`, `bytes` | the value itself |
| `bool` | `("bool", v)` |
| `float` | `("float", v)`, with NaN as the string `"nan"` |
| `complex` | `("complex", ("float", re), ("float", im))` |
| `list`, `tuple` and their subclasses | `(<qualified type name>, [items])` |
| `dict` and other mappings with `items()` | `("dict", [[key, value], …])` in iteration order |
| `set`, `frozenset` | `("set", items sorted by repr)` |
| `enum.Enum` member | `("enum", qualified type, name)` |
| numpy array (a `numpy` type with `tolist`) | `("ndarray", dtype, shape, tree of tolist())` |
| dataclass instance | `("obj", qualified type, [[field, value], …])` for fields with `compare=True` |
| exception instance | `("exc", qualified type, tree of args)` |
| other object with `__dict__` or `__slots__` | `("obj", qualified type, [[name, value], …])`, public names only (no leading `_`), sorted |
| anything else | `("repr", qualified type, repr with " at 0x…" addresses removed)` |

Beyond depth 50 a node becomes `("too-deep",)`. More than 100,000 nodes makes the outcome `too-large`. A cycle becomes `("cycle",)` at the repeated node.

`canon.compare(base, head)` returns `same`, `order-only` or `changed`:
- Two `float` nodes are equal when both are `"nan"`, or when `math.isclose(a, b, rel_tol=float_rel_tol, abs_tol=0.0)`; `0.0` and `-0.0` are equal.
- Two `dict` nodes are equal when they have the same keys (compared as trees) and equal values. Same items in a different key order is `order-only`. Anything else is `changed`.
- Everything else compares structurally.

Comparing two outcomes:
- Different kinds (for example `return` against `raise`) is `changed`.
- Two `return`s compare their trees.
- Two `raise`s compare by `exceptions`: `type` compares qualified types, `message` compares types and messages, `any` treats any two raises as the same.
- Then mutations compare the same way. `None` means no mutation, and `None` against a tree is `changed`.
- The result is the worst of the parts, in the order `changed` > `order-only` > `same`.

### 6.8 The differential loop
```python
settings(
    max_examples=config.max_examples,
    deadline=None,
    derandomize=True,
    database=None,
    phases=[Phase.explicit, Phase.generate, Phase.shrink],
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much, HealthCheck.data_too_large],
    report_multiple_bugs=False,
)
```
Why each health check is suppressed: `too_slow`, because every example is two process round trips; `filter_too_much`, because Lockstep counts rejections itself and turns them into skip reasons; `data_too_large`, because harvested pools can be large.

The property, for one example:
1. Pickle the example, or reject it (§6.6.4).
2. `a = pool.call(base, …)`, `b = pool.call(head, …)`.
3. Both non-normal: count by kind and `reject()`.
4. `r = compare(a, b)`. `same`: return. `order-only`: remember the first one, then return; it doesn't stop the search.
5. A candidate `changed`: confirm it (AC4.3, AC4.4). If either side's outcome changes between runs, count it as nondeterministic and `reject()`. Otherwise record `(example, a, b)` and raise `BehaviourChanged`, an `AssertionError` subclass.

After `@given` returns or raises:
- `BehaviourChanged`: verdict `changed`, with the last recorded example (AC4.5).
- `hypothesis.errors.Flaky` or `FlakyFailure`, or 3 or more nondeterministic examples: `skipped` as `nondeterministic`.
- `hypothesis.errors.Unsatisfiable`, or at least 20 examples with more than half rejected: `skipped` with the most common rejection reason (AC4.4, AC3.5).
- Otherwise `order-only` if one was seen, else `same`, with `examples` set to the number of examples run.

### 6.9 Verdicts
- `changed`: a confirmed difference in the return value, the exception, an argument mutation, or a one-sided `timeout`, `blocked` or `crash`.
- `order-only`: only dict key order differs.
- `same`: no difference found in N examples.
- `skipped`: a reason code from §6.3, with a message.
- The run's verdict follows §4.4.

## 7. Security and trust rules
- Lockstep runs the project's code from two refs. That needs the same trust as running its test suite.
- In GitHub Actions it runs only on `pull_request`. The script refuses `pull_request_target` (AC10.3), and the README explains why.
- Workers get the scrubbed environment and the audit hook of §6.5, and a temp `HOME` and working directory. The hook detects side effects; it doesn't contain hostile code.
- The parent process imports head modules and builds inputs without the guard (§6.5), so import-time code and constructors run unguarded, as they would in the test suite.
- Lockstep unpickles only data its own processes produced (examples from the parent, replies from workers) over private pipes. It never unpickles anything from disk or the network.
- It never touches the user's checkout (AC1.3). Worktrees live only under the run's temp directory.
- Lockstep makes no network calls of its own: no telemetry, no update checks.

## 8. Stack and repository layout

### 8.1 Stack (versions checked Dec 12, 2026)
- Python 3.12 or later. CI tests 3.12, 3.13, 3.14 and 3.15; 3.15.2 is current, and 3.16 is an alpha that isn't tested.
- Runtime: hypothesis 6.173 or later, pytest 9.2 or later, and the standard library (`ast`, `pickle`, `selectors`, `signal`, `subprocess`, `tempfile`, `tomllib`).
- Dev: ruff 0.17 and mypy 2.4 (strict, on `src`). The project is managed with uv (0.11 or later), with a hatchling 1.33 build backend.
- CI: GitHub Actions with `actions/checkout@v7` and `astral-sh/setup-uv@v7`, both on Node 24. Releases use `actions/upload-artifact@v7`, `actions/download-artifact@v8` and `pypa/gh-action-pypi-publish@release/v1`.
- External: git.

### 8.2 Layout
```text
pyproject.toml  uv.lock  Makefile  action.yml  README.md  LICENSE  CHANGELOG.md  CONTRIBUTING.md
src/pytest_lockstep/                    §5
  demo_fixture/{common,base,head}/…     §12.1; every file ends in .txt
scripts/action-install.sh  scripts/action-run.sh
tests/
  conftest.py  support.py               no_orphans fixture, git repo builder
  fixtures/fx/                          worker behaviour modules (§9.2)
  test_*.py                             one file per module or feature
  test_e2e.py                           §12.2
measure/                                Phase 8: repos.toml and measure.py (not shipped)
docs/  SPEC.md  PLAN.md  PROGRESS.md  RESEARCH.md  MEASUREMENT.md  adr/
.github/workflows/ci.yml  .github/workflows/release.yml
```

### 8.3 `pyproject.toml`
```toml
[project]
name = "pytest-lockstep"
version = "0.1.0"
description = "Check that a pure refactor changed nothing: run the old and new version of every changed Python function on the same generated inputs"
readme = "README.md"
requires-python = ">=3.12"
license = "MIT"
license-files = ["LICENSE"]
authors = [{ name = "nahom" }]
keywords = ["pytest", "hypothesis", "refactoring", "differential-testing", "ai-agents"]
classifiers = [
  "Framework :: Pytest",
  "Framework :: Hypothesis",
  "Programming Language :: Python :: 3.12",
  "Programming Language :: Python :: 3.13",
  "Programming Language :: Python :: 3.14",
  "Programming Language :: Python :: 3.15",
  "Topic :: Software Development :: Testing",
  "Typing :: Typed",
]
dependencies = ["hypothesis>=6.173", "pytest>=9.2"]

[project.urls]
Homepage = "https://github.com/nahoomg/lockstep"
Issues = "https://github.com/nahoomg/lockstep/issues"

[project.scripts]
lockstep = "pytest_lockstep.cli:main"

[project.entry-points.pytest11]
lockstep = "pytest_lockstep.plugin"

[build-system]
requires = ["hatchling>=1.33"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/pytest_lockstep"]

[dependency-groups]
dev = ["ruff>=0.17", "mypy>=2.4"]

[tool.pytest.ini_options]
testpaths = ["tests"]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM", "S", "PTH", "PT", "RUF"]
ignore = ["S603", "S607"]

[tool.ruff.lint.per-file-ignores]
"src/pytest_lockstep/protocol.py" = ["S301", "S403"]
"tests/**" = ["S101", "S108", "S301", "S403"]

[tool.mypy]
python_version = "3.12"
strict = true
files = ["src"]
```
`protocol.py` is the only source module allowed to import `pickle`, and the per-file ignore makes ruff enforce that. `src/pytest_lockstep/py.typed` ships in the wheel.

### 8.4 `Makefile`
```make
.PHONY: check fmt test types demo
check:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run pytest -q
fmt:
	uv run ruff format .
	uv run ruff check --fix .
test:
	uv run pytest -q
types:
	uv run mypy
demo:
	uv run lockstep demo
```

### 8.5 `.github/workflows/ci.yml`
```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  lint:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v7
      - run: uv sync --locked --python 3.12
      - run: uv run ruff format --check .
      - run: uv run ruff check .
      - run: uv run mypy
  test:
    runs-on: ubuntu-24.04
    strategy:
      fail-fast: false
      matrix:
        python: ["3.12", "3.13", "3.14", "3.15"]
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v7
      - run: uv sync --locked --python ${{ matrix.python }}
      - run: uv run pytest -q -rs
  ci:
    if: always()
    needs: [lint, test]
    runs-on: ubuntu-24.04
    steps:
      - if: contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled')
        run: exit 1
      - run: echo "lint and all test jobs passed"
```
Branch protection requires the single `ci` job, so the matrix can change without touching the protection rule. `if: always()` makes `ci` run, and fail, when a needed job fails; a skipped required check would otherwise count as passing.

### 8.6 `.github/workflows/release.yml` (Phase 8)
```yaml
name: release
on:
  push:
    tags: ["v*"]
permissions:
  contents: read
jobs:
  build:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v7
      - run: uv build
      - uses: actions/upload-artifact@v7
        with:
          name: dist
          path: dist/
  publish:
    needs: build
    runs-on: ubuntu-24.04
    environment: pypi
    permissions:
      id-token: write
    steps:
      - uses: actions/download-artifact@v8
        with:
          name: dist
          path: dist/
      - uses: pypa/gh-action-pypi-publish@release/v1
  github-release:
    needs: publish
    runs-on: ubuntu-24.04
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@v7
      - uses: actions/download-artifact@v8
        with:
          name: dist
          path: dist/
      - run: |
          awk -v tag="${GITHUB_REF_NAME#v}" '$0 ~ "^## \\[" tag "\\]" {p=1; next} /^## \[/ {p=0} p' CHANGELOG.md > notes.md
          gh release create "$GITHUB_REF_NAME" dist/* --title "$GITHUB_REF_NAME" --notes-file notes.md
        env:
          GH_TOKEN: ${{ github.token }}
```

## 9. Quality system

### 9.1 Tests
- Unit tests per module, named after the acceptance criteria.
- Property tests with Hypothesis for `canon.compare`: it's reflexive and symmetric, and `order-only` occurs only through dicts. Emittable values round-trip through `ast.literal_eval`.
- Worker tests go through `pool` with the modules of §9.2 and use `no_orphans`.
- Git tests use `tests/support.py`: `make_repo(tmp_path, commits)` takes a list of `{path: content}` dicts and commits each with fixed names, emails and dates (`GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE` set to `2027-01-01T00:00:00Z` plus one minute per commit).
- `no_orphans`: `pool` reports every worker PID it starts to a test hook. After the test, each one must have exited, and no process whose command line contains `pytest_lockstep.worker` may have the test process as an ancestor (read from `/proc`).
- The end-to-end test (§12.2) runs in CI on every Python version.

### 9.2 Worker fixtures
`tests/fixtures/fx/a/fx/` and `tests/fixtures/fx/b/fx/` hold two versions of a module with functions that: write a file outside the temp directory; open a socket; loop forever; print a lot; catch the block and carry on; mutate their argument; use seeded `random`; use `time.time_ns()`; crash with `os._exit(3)`; and return objects with private attributes that differ between versions. Two more fixtures exercise AC2.6: a `.pth`-style path entry, and a meta-path finder, each pointing the base worker at the head tree.

### 9.3 False-alarm measurement (the launch gate)
`measure/repos.toml` lists 10 repositories, and `measure/measure.py` (development only, not in the wheel) does this:
1. Clone each repo into `measure/cache/` with full history, create a venv with uv, and install the repo at its HEAD with its test extras, plus Lockstep from this checkout.
2. Pick up to 10 commits from the last 24 months that change an existing library function (as `lockstep scan` reports it), most recent first within each tier, filling the tiers in order: (a) the subject starts with `refactor`, case-insensitive; (b) the subject says simplify, clean up, tidy, extract, inline, rename, restructure, reorganise or deduplicate; (c) the commit changes no tests. (Widened on Dec 13, 2026: tiers (a) and a narrower (b) found only 29 commits across the ten repos, short of the gate's 50. See `docs/MEASUREMENT.md`.)
3. For each commit `C`, run `lockstep check --base C^ --head C --write json=measure/out/<repo>/<sha>.json --emit-tests measure/out/<repo>/<sha>/tests` with default settings. A commit whose base or head doesn't import in the venv counts as `env-failed` and is excluded.
4. For each `changed` finding: rerun with `--function <key>` and require the same counterexample, then run the emitted test on both trees and require a pass on base and a failure on head.
5. Write `docs/MEASUREMENT.md`: repos and commits, functions found, checked, and skipped by reason, `changed` and `order-only` counts, reproduced findings, and the human's labels.

The human labels every reproduced finding as a real behaviour change or a tool artifact, such as a comparison rule that's too strict. Artifacts get fixed or documented before launch.

**Gate:** at least 50 commits were checked (not `env-failed`), every finding reproduces, and artifacts are at most 2% of findings (with fewer than 50 findings, at most one).

Starting list, not yet checked: `pypa/packaging`, `python-semver/python-semver`, `python-humanize/humanize`, `more-itertools/more-itertools`, `hukkin/tomli`, `kjd/idna`, `pallets/markupsafe`, `jaraco/inflect`, `dateutil/dateutil`, `mahmoud/boltons`. Phase 8 confirms that each has typed, mostly pure functions and refactor commits, or replaces it.

## 10. Distribution
- PyPI: `pip install pytest-lockstep`, or `uv add --dev pytest-lockstep`, into the project's own environment, because Lockstep has to import the project. `uvx --from pytest-lockstep lockstep demo` works for the demo alone.
- Then: `lockstep demo`, then `lockstep check` in a repo with a change, or `pytest --lockstep`.
- GitHub Action: §4.7.
- Release (Phase 8): the tag `v1.0.0` triggers `release.yml`, which builds with `uv build`, publishes with trusted publishing, and creates the GitHub release from the CHANGELOG section.
- PyPI pending publisher, added by the human before Phase 8: PyPI → Account settings → Publishing → Add a new pending publisher, with PyPI project name `pytest-lockstep`, owner `nahoomg`, repository name `lockstep`, workflow name `release.yml`, and environment name `pypi`. The session creates the GitHub environment with `gh api -X PUT repos/nahoomg/lockstep/environments/pypi`.

## 11. Decisions (resolved Dec 12, 2026)
1. **Names.** Product Lockstep; PyPI distribution `pytest-lockstep`, free on PyPI on Dec 12, 2026 (`lockstep` itself is taken by an empty 0.0.1 placeholder); import package `pytest_lockstep`; CLI `lockstep`; repo `nahoomg/lockstep`. Check that the repo name is free under your account. If either name is taken, the fallback is `lockstep-check`, which was also free on Dec 12.
2. **GitHub owner and visibility.** The owner comes from `gh api user --jq .login`. Replace every `nahoomg` in this spec with it, and `nahom` with `gh api user --jq '.name // .login'`. The repo is public.
3. **Publishing.** Either trusted publishing to PyPI in Phase 8 (needs the pending publisher in §10), or GitHub releases only. A pytest plugin is much less useful without PyPI.
4. **Defaults.** `max_examples = 200`, `timeout = 2.0`, `budget = 300`, `fail_on = "changed"`, `exceptions = "type"`, `float_rel_tol = 1e-9`. Confirm or change them.
5. **Playground repo** for Phase 7's Action test: `nahoomg/lockstep-playground`, public, archived after launch.
6. **Measurement repos** (§9.3): keep the starting list or name others.

Resolved: names kept (both still free on PyPI on Dec 12, 2026); owner `nahoomg`, author name `nahom`, the repo already exists and is public; trusted publishing to PyPI; defaults kept; playground `nahoomg/lockstep-playground`; the starting measurement list, confirmed in Phase 8. Development runs in a Claude Code cloud session, which pushes only to its assigned branch and uses `gh api` instead of `gh pr`; PLAN's git steps are adapted accordingly (PROGRESS records each deviation).

## 12. End-to-end verification scenario

### 12.1 The demo fixture
These are the exact files, stored in `src/pytest_lockstep/demo_fixture/` with `.txt` appended to each name. `common/` holds the files that don't change, and `base/` and `head/` hold the two versions of the rest. `common/src/shop/__init__.py` is an empty file.

`common/tests/test_pricing.py`:
```python
from shop.pricing import format_price, parse_price


def test_parse_price():
    assert parse_price("12.34") == 1234
    assert parse_price("$7") == 700
    assert parse_price("0.5") == 50


def test_format_price():
    assert format_price(1234) == "12.34"
    assert format_price(-150) == "-1.50"
```

`common/tests/test_cart.py`:
```python
from shop.cart import Line, cart_total


def test_cart_total():
    lines = [Line("apple", 50, 3), Line("pear", 120, 1)]
    assert cart_total(lines) == 270
    assert cart_total(lines, discount_percent=10) == 243
```

`base/src/shop/pricing.py`:
```python
"""Prices for the shop, in cents."""


def parse_price(text: str) -> int:
    """Parse a price such as "12.34", "$7" or "-5" (a refund) into cents."""
    cleaned = text.strip().removeprefix("$")
    negative = cleaned.startswith("-")
    whole, _, frac = cleaned.removeprefix("-").partition(".")
    if not whole.isdigit() or (frac and not frac.isdigit()) or len(frac) > 2:
        raise ValueError(f"not a price: {text!r}")
    cents = int(whole) * 100 + int(frac.ljust(2, "0"))
    return -cents if negative else cents


def format_price(cents: int) -> str:
    """Format cents as a price such as "-1.50"."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"
```

`base/src/shop/cart.py`:
```python
"""Cart totals."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    sku: str
    unit_cents: int
    quantity: int


def cart_total(lines: list[Line], discount_percent: int = 0) -> int:
    """Total in cents after a whole-percent discount, rounded in the shop's favour."""
    subtotal = sum(line.unit_cents * line.quantity for line in lines)
    return subtotal - subtotal * discount_percent // 100
```

`head/src/shop/pricing.py`:
```python
"""Prices for the shop, in cents."""

import re

_PRICE = re.compile(r"\$?(\d+)(?:\.(\d{0,2}))?")


def parse_price(text: str) -> int:
    """Parse a price such as "12.34", "$7" or "-5" (a refund) into cents."""
    match = _PRICE.fullmatch(text.strip())
    if match is None:
        raise ValueError(f"not a price: {text!r}")
    whole, frac = match.groups()
    return int(whole) * 100 + int((frac or "").ljust(2, "0"))


def format_price(cents: int) -> str:
    """Format cents as a price such as "-1.50"."""
    whole, frac = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{whole}.{frac:02d}"
```

`head/src/shop/cart.py`:
```python
"""Cart totals."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    sku: str
    unit_cents: int
    quantity: int


def cart_total(lines: list[Line], discount_percent: int = 0) -> int:
    """Total in cents after a whole-percent discount, rounded in the shop's favour."""
    return sum(line.unit_cents * line.quantity for line in lines) * (100 - discount_percent) // 100
```

**Checked during planning**, on Dec 12, 2026 with Python 3.13.18, Hypothesis 6.173.2 and pytest 9.2.0, using a 150-line prototype of §6.4–§6.8:
- The fixture's three tests pass on both commits, so the test suite misses both changes.
- `parse_price` shrank to `parse_price(text='-0')`: base returned `0`, head raised `ValueError("not a price: '-0'")`. 111 calls, 0.07 s.
- `cart_total` failed on `cart_total(lines=[Line(sku='', unit_cents=1, quantity=1)], discount_percent=10)`: base returned `1`, head `0`. 68 calls. The `Line` built in the parent arrived in each worker as that worker's own class.
- `format_price`: no difference in 202 calls.
- The whole run, including the worktree and both workers, took 1.2 s.
- Worker probes: a file write and a DNS lookup were blocked, including when the user's code caught the exception; an endless loop timed out at 0.5 s; 2 KB of user prints didn't disturb the protocol; a list mutation was captured; seeded `random` repeated exactly; `time.time()` differed between runs.
- With the project installed in editable mode (hatchling and setuptools), the base import still came from the base tree when its root was first on `sys.path`.
- A pytest 9.2 plugin added items with `from_parent(session, …)`, and `-k` filtered them.

If the final strategies shrink `parse_price` to a different minimal negative input, record it in PROGRESS and use the real output in the README.

### 12.2 `tests/test_e2e.py::test_e2e_demo_fixture` (runs in CI)
1. Build the fixture repo in `tmp_path` with `demo.build_repo`.
2. Snapshot the checkout state described in AC1.3.
3. Run `lockstep check --base HEAD~1 --head HEAD --emit-tests <tmp>/emitted --write json=<tmp>/r1.json` through `cli.main`.
4. Expect AC4.2's three verdicts, `counts` equal to `{"changed": 2, "order-only": 0, "same": 1, "skipped": 0}`, verdict `changed`, and exit code 1.
5. Run pytest on the emitted tests with each tree's import root first on `sys.path`: both tests pass on base, and both fail on head (AC7.3).
6. The checkout snapshot is unchanged, and `git worktree list` shows only the main worktree.
7. A second run writes `r2.json`, equal to `r1.json` apart from `seconds` (AC4.6).
8. `no_orphans` passes.

### 12.3 The Action on the playground repo (manual, Phase 7)
Push the fixture's base commit to `nahoomg/lockstep-playground` main with the usage workflow from §4.7, pointing at `nahoomg/lockstep@<the Phase 7 branch SHA>`. Then open a PR with the head commit. Expect a failing job, the report in the job summary, and one PR comment listing both changed functions. Push a second commit to the PR and check that the same comment is updated, not duplicated.

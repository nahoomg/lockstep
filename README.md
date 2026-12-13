# Lockstep

**Did that "pure refactor" really change nothing?** Lockstep runs the old and the new version of every Python function a change touched, side by side, on the same generated inputs. When they disagree, it shrinks the difference to the smallest input that shows it and writes a regression test you can commit.

It's for the moment an agent (or a teammate) says *"refactor only, no behaviour change"* and the test suite passes. Passing tests are weak evidence: in a 2026 study, 19–35% of LLM-generated refactorings changed behaviour, and about 21% of those still passed every existing test ([Dristi and Dwyer, arXiv 2602.15761](https://arxiv.org/abs/2602.15761)).

<!-- docs/demo.gif goes here once recorded: ![lockstep demo](docs/demo.gif) -->

```text
$ lockstep demo
Lockstep 1.0.0: base 00c4065, head 76538b3 (3 functions checked)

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

The demo repo's own tests pass on both commits. Lockstep finds both changes in about a second.

## Quickstart

Lockstep imports your project, so install it into the project's own environment:

```bash
pip install pytest-lockstep        # or: uv add --dev pytest-lockstep
```

See it work on a built-in example (needs only git):

```bash
lockstep demo
```

Check your uncommitted changes against the merge base with `origin/HEAD` (or `main`):

```bash
lockstep check
```

Or compare two commits, write the reports and emit regression tests:

```bash
lockstep check --base main --head HEAD --write markdown=lockstep.md --emit-tests tests/lockstep
```

From pytest, each changed function becomes a test item (`lockstep::<module>:<function>`):

```bash
pytest --lockstep                      # base: auto
pytest --lockstep --lockstep-base main
```

To see what would be checked without running any code:

```bash
lockstep scan
```

### GitHub Action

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

The job installs your project's dependencies itself, as for its normal tests. `fetch-depth: 0` makes the base commit available. The action compares head against its merge base with the PR's base branch, posts the report as a PR comment (updating its earlier one), adds it to the job summary, sets the `verdict` output, and fails the job when a function changed behaviour.

Inputs: `base`, `head`, `fail-on` (`changed`, `order` or `never`), `comment` (`true`), `python` (the interpreter with your dependencies) and `args` (extra `lockstep check` arguments).

**Use it on `pull_request` only, never on `pull_request_target`.** Lockstep runs the pull request's code; `pull_request_target` would run it with a write token and secrets. The action refuses that event.

## How it works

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

1. **Find what changed.** Lockstep diffs base and head and compares each function's AST, ignoring docstrings, comments and formatting. Functions in the same module that use a changed name (a constant, a helper) are checked too.
2. **Build inputs.** Hypothesis strategies come from the head function's type hints, plus every literal argument your tests pass to it, in either version.
3. **Run both versions.** Base and head each run in their own long-lived worker process, from their own git worktree, so their modules can't mix. Each worker checks that every project module it loaded came from its own tree.
4. **Compare, confirm, shrink.** Each input goes to both workers. A candidate difference is rerun twice on both sides; one that doesn't repeat is called nondeterministic, not a finding. Hypothesis shrinks a confirmed one to a minimal input.
5. **Report.** A text report, JSON (`--write json=`), a PR-ready Markdown comment (`--write markdown=`) and, with `--emit-tests DIR`, pytest tests that pin the old behaviour.

Your checkout is never touched: worktrees live in a temp directory and are removed on every exit path, including Ctrl-C.

## What it checks and what it doesn't

**Checked:** return values, raised exceptions, changes a call makes to its arguments, and one-sided timeouts, crashes and blocked side effects.

**Not checked:**
- **It doesn't prove equivalence.** It searches for a counterexample. "No difference found in 200 examples" is evidence, not proof, and every report says so.
- Async functions, generators and properties (reported as skipped).
- Functions that need files, a network, a database or a service. Workers block network access, subprocesses and writes outside a temp folder; a function that tries is reported as `side-effects`, never checked through mocks.
- Dependents in other modules, renamed functions and moved modules (a move shows up as `removed` plus `new`).
- Running your test suite. That's the test suite's job.

**It isn't a sandbox for hostile code.** The worker guard is an audit hook: a detector, not a security boundary. C extensions, `ctypes` and already-open files bypass it. The parent process also imports head modules and builds inputs (running constructors) without the guard. Run Lockstep where you'd run your test suite.

**It doesn't decide whether a change was intended.** A difference might be a deliberate fix. Emitted tests pin the old behaviour, so keeping the change means updating or deleting that test on purpose.

## Comparison rules, in brief

| | Default |
|---|---|
| Exceptions | Same qualified type (`exceptions = "type"`; also `message` and `any`) |
| Floats | `math.isclose` with `rel_tol = 1e-9`; `nan == nan`; `-0.0 == 0.0` |
| Objects | Qualified type and public attributes; dataclasses by `compare=True` fields |
| Dict key order | A separate `order-only` verdict that doesn't fail CI unless `--fail-on order` |
| `bool` vs `int`, `list` vs `tuple` | Different |
| Argument mutation | Part of the behaviour |

Design notes: [ADR 0002](docs/adr/0002-what-counts-as-the-same-behaviour.md).

## Configuration

```toml
[tool.lockstep]
paths = ["src"]          # import roots; default: "src" if it exists, else "."
exclude = ["tests/**", "**/test_*.py", "**/*_test.py", "**/conftest.py"]
tests = ["tests"]        # where literal arguments are harvested
max_examples = 200
timeout = 2.0            # seconds per call
budget = 300             # seconds for the whole run
fail_on = "changed"      # changed | order | never
exceptions = "type"      # type | message | any
float_rel_tol = 1e-9
env = []                 # extra environment variables passed to workers
ignore = []              # key globs never checked, for example "shop.legacy:*"
```

Exit codes: 0 nothing reached `--fail-on`; 1 something did; 2 usage or configuration error; 3 git or environment error; 4 internal error.

## Limitations

- Untyped parameters are checked only with values your tests pass literally.
- Inputs must pickle: local classes, lambdas and open files are rejected with a reason.
- Both versions run against the dependencies installed now. When dependency files differ between base and head, reports say so.
- Files that exist only after a build (`_version.py`, compiled extensions) are missing from the base worktree, so its import can fail; that's reported as `base-import-failed`.
- Generators aren't compared yet; they're skipped with the reason `generator`.
- A function whose result embeds something that changes on every commit (a build timestamp, a version string) is reported as changed, because it is. Add its key to `ignore`, for example `ignore = ["pyparsing:version_info.__str__"]`.
- Linux is tested; macOS probably works; Windows isn't supported.

## Measured results

Before 1.0.0, Lockstep is measured on refactor commits from 10 public Python libraries: how many functions it checks, how many differences it reports, whether every one reproduces, and how many are tool artifacts. Full numbers are in [docs/MEASUREMENT.md](docs/MEASUREMENT.md).

Latest run (Dec 13, 2026), 10 libraries:
- 96 commits picked, 53 with functions to check, and 200 functions checked.
- 15 differences reported, and every one reproduced: the same counterexample on a rerun, and an emitted test that passes on base and fails on head.
- No crashes, and no workers left behind.

None of the 15 is a tool artifact. 8 are behaviour changes, one of which (in w3lib) is still present upstream. 7 are a build timestamp pyparsing rewrites on almost every commit: real, but noise.

Five tool artifacts found along the way were fixed before these numbers: keyword calls through decorators, memory addresses in rendered calls, worktree paths and worker directories inside values, and functions deleted at import time.

**The launch gate passes**, with one caveat: the findings were labelled by Claude, at the owner's request, and haven't been reviewed by a human yet. The SPEC asks for human labels.

## License

MIT. See [LICENSE](LICENSE).

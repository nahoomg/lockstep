## What this run shows

**The gate fails on two counts:** 46 commits checked, short of 50, and the 14
findings aren't labelled yet. The third condition holds: **every finding
reproduced.** Each rerun gave the same counterexample, and every emitted test
passed on base and failed on head.

### How the selection got here
- The §9.3 starting rule (subjects starting with "refactor", topped up with
  "simplify" / "clean up") found only 29 commits across the starting ten repos.
- With the human's agreement, §9.3 was widened to three tiers (refactor subject,
  refactor wording, no test changes). Every picked commit must change an existing
  function, which keeps out version bumps and docs-only commits.
- Four low-yield repos were replaced (history in `measure/repos.toml`).
- 96 commits were picked: 46 checked, 49 with nothing checkable, 1 env-failed.

Reaching 50 now means adding repos or raising the cap of 10 commits per repo.
Both are cheap, but they're the human's call: moving the selection until the gate
passes would weaken what the gate shows.

### Tool artifacts found and fixed during the measurement
Each fix has a test named after the criterion it protects.
1. **Decorated functions were called by keyword.** A `functools.wraps` wrapper
   can name its parameters differently, so one side raised `TypeError`
   (inflect 0ceb873). They're now called positionally.
2. **Rendered calls contained memory addresses** (`<engine object at 0x7f…>`),
   so a rerun never matched its own counterexample (inflect f90d024,
   markdown-it-py df6fd36).
3. **Worktree paths inside values differed.** A value holding `__file__` or a
   captured frame differed only by `/base/` vs `/head/` (pyparsing b34efe6,
   `match_previous_expr` and `match_previous_literal`). Each worker now replaces
   its own root with `<root>`.
4. **A function deleted at import time** (dateutil's `__get_gettz`) was reported
   as an import failure. It's now `not-reachable`.

Two problems were in the measurement script, not Lockstep: parallel repos deleted
each other's worktrees, and dateutil's older commits need `six`, which HEAD dropped.

### The 14 findings
These are suggested labels. The human gives the real ones in `measure/labels.toml`.

- **Look like real behaviour changes (7):**
  - more-itertools `nth_combination_with_replacement` and `nth_permutation`:
    both commits say "Fix incorrect exception".
  - inflect `_group_thousands('', '0')`: raised `IndexError` before, returns `''` now.
  - inflect `engine.enword(num='', group=2)`: returned `''` before, raises
    `KeyError` now.
  - boltons `human_readable_list(..., delimiter='')`: the spacing changed.
  - markdown-it-py `ParserInline.__init__`: it now sets a new public attribute,
    `terminator_re`.
  - pyparsing `one_of('a b c', caseless='B', …)`: raises `KeyError` now. The
    input comes from pyparsing's own tests (`one_of("A", "B")`).
- **Real but noise (7):** pyparsing `version_info.__str__`. pyparsing rewrites a
  build-timestamp constant on almost every commit, so the string really does
  change. It isn't a comparison rule that's too strict, so it isn't an artifact by
  the §9.3 definition. Users will still see it. Ignoring the function with
  `ignore = ["pyparsing:version_info.__str__"]` is the remedy, and the README says so.

None of the real changes looks like an unintended regression that warrants an
upstream issue, except possibly pyparsing `one_of` and inflect `enword`, where
an edge input now raises. Those are worth a look before filing anything.

### Coverage gaps (documented limitations)
- **`cannot-build-inputs` (37) and `no-hints` (26)** are the largest skip
  reasons: classes Hypothesis can't build, and untyped code (boltons, dateutil).
- **Generators (16)** aren't compared yet.
- **Projects whose version file is generated at build time** (setuptools-scm or
  hatch-vcs `_version.py`, as in humanize) can't be imported from a worktree. They
  are reported as `base-import-failed`, as designed. This is the first post-1.0
  candidate.

No crash, no `error` exit, and no worker left behind across the runs.

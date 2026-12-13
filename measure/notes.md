## What this run shows

**The gate passes, with labels by Claude that a human hasn't reviewed yet.**
- 53 commits checked (at least 50 needed).
- Every finding reproduced: the rerun gave the same counterexample, and every
  emitted test passed on base and failed on head.
- None of the 15 findings is a tool artifact.

SPEC §9.3 asks a human to label the findings. The project owner asked Claude to
finish, so Claude gave the labels, and the gate line says so until a human
reviews them in `measure/labels.toml`.

### How the selection got here
- The §9.3 starting rule (subjects starting with "refactor", topped up with
  "simplify" / "clean up") found only 29 commits across the starting ten repos.
- With the owner's agreement, §9.3 was widened to three tiers: a refactor
  subject, refactor wording, or no test changes. Every picked commit must change
  an existing function.
- Five low-yield repos were replaced. `measure/repos.toml` has the history; w3lib
  was chosen before it was measured.
- 96 commits were picked: 53 checked, 42 with nothing checkable, 1 env-failed
  (dateutil, a Windows-only import).

### Tool artifacts found and fixed during the measurement
Each fix has a test named after the criterion it protects.
1. **Decorated functions were called by keyword.** A `functools.wraps` wrapper
   can name its parameters differently, so one side raised `TypeError`
   (inflect 0ceb873). They're now called positionally.
2. **Rendered calls contained memory addresses** (`<engine object at 0x7f…>`), so
   a rerun never matched its own counterexample (inflect f90d024,
   markdown-it-py df6fd36).
3. **Worktree paths inside values differed.** A value holding `__file__` or a
   captured frame differed only by `/base/` vs `/head/` (pyparsing b34efe6).
   Each worker now replaces its root with `<root>`.
4. **Worker working directories inside values differed.** A path resolved
   against the cwd differed by worker directory (w3lib 7efcb39, `any_to_uri('')`).
   Each worker now replaces its cwd with `<cwd>`.
5. **A function deleted at import time** (dateutil's `__get_gettz`) was reported
   as an import failure. It's now `not-reachable`.

Two problems were in the measurement script, not Lockstep: parallel repos deleted
each other's worktrees, and dateutil's older commits need `six`, which HEAD dropped.

### The 15 findings
All are labelled `real`; the reason for each is in `measure/labels.toml`.
- **8 behaviour changes:**
  - more-itertools: 2 exception-type fixes the commits announce.
  - inflect: 2 empty-input edge cases.
  - boltons: delimiter spacing.
  - markdown-it-py: a new public attribute set in `__init__`.
  - w3lib: `url_query_parameter` now raises on a non-UTF-8 bytes URL.
  - pyparsing: `one_of` raised `KeyError` for an input from its own tests, fixed
    upstream since.
- **7 real but noise:** pyparsing `version_info.__str__` embeds a build timestamp
  that changes on almost every commit. That isn't a comparison rule that's too
  strict, so it isn't an artifact by §9.3's definition, but users will see it.
  The README documents `ignore` for it.

**Upstream issues:** one draft, for w3lib's `url_query_parameter`, which still
raises on main. It's in `measure/out/issues/`, for the human to review and file.
inflect's `enword` still raises at HEAD, but it's internal and the public
`number_to_words('')` rejects empty input, so there's no draft. pyparsing's
`one_of` is fixed upstream.

### Coverage gaps (documented limitations)
- **`signature-changed` (36)** is the largest skip reason, mostly w3lib, whose
  commits changed parameter lists.
- **`cannot-build-inputs` (30) and `no-hints` (26):** classes Hypothesis can't
  build, and untyped code (boltons, dateutil).
- **Generators (17)** aren't compared yet.
- **Projects whose version file is generated at build time** (setuptools-scm or
  hatch-vcs `_version.py`, as in humanize) can't be imported from a worktree, and
  are reported as `base-import-failed`. This is the first post-1.0 candidate.

No crash, no `error` exit, and no worker left behind across the runs.

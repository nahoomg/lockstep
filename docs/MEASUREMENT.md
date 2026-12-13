# False-alarm measurement

Run on 2026-12-13 with Python 3.13.18 by `measure/measure.py` (SPEC §9.3), with default settings.

**Gate: PASS** (labels by Claude, not reviewed by a human).

## Repositories and commits

| Repo | HEAD | Commits | Checked | Env-failed | Nothing to check | Errors |
|---|---|---|---|---|---|---|
| packaging | `08c75d0` | 10 | 5 | 0 | 5 | 0 |
| more-itertools | `a54fa18` | 10 | 9 | 0 | 1 | 0 |
| idna | `afd11ea` | 10 | 9 | 0 | 1 | 0 |
| inflect | `2084a52` | 7 | 4 | 0 | 3 | 0 |
| boltons | `d31d821` | 10 | 4 | 0 | 6 | 0 |
| markdown-it-py | `d504583` | 10 | 2 | 0 | 8 | 0 |
| dateutil | `261e291` | 9 | 1 | 1 | 7 | 0 |
| w3lib | `54f6222` | 10 | 8 | 0 | 2 | 0 |
| pyparsing | `2b41a32` | 10 | 10 | 0 | 0 | 0 |
| pyjwt | `0d231bf` | 10 | 1 | 0 | 9 | 0 |
| **total** | | 96 | 53 | 1 | 42 | 0 |

## Functions (checked commits only)

- Found: 351
- Checked: 200 (185 with no difference found, 15 changed, 0 dict key order only)
- Skipped: 151
  - `signature-changed`: 36
  - `cannot-build-inputs`: 30
  - `no-hints`: 26
  - `generator`: 17
  - `new`: 13
  - `unpicklable-input`: 10
  - `unresolvable-hints`: 6
  - `removed`: 5
  - `nested`: 4
  - `property`: 2
  - `nondeterministic`: 2

## Findings

| Finding | Reproduced | Label |
|---|---|---|
| `more-itertools/06f3181/more_itertools.more:nth_combination_with_replacement` | yes | real |
| `more-itertools/def2d82/more_itertools.more:nth_permutation` | yes | real |
| `inflect/f90d024/inflect:engine.enword` | yes | real |
| `inflect/0ceb873/inflect:_group_thousands` | yes | real |
| `boltons/ce7c7d2/boltons.strutils:human_readable_list` | yes | real |
| `markdown-it-py/df6fd36/markdown_it.parser_inline:ParserInline.__init__` | yes | real |
| `w3lib/1dc698b/w3lib.url:url_query_parameter` | yes | real |
| `pyparsing/b4175cf/pyparsing:version_info.__str__` | yes | real |
| `pyparsing/0a030b4/pyparsing.helpers:one_of` | yes | real |
| `pyparsing/0a030b4/pyparsing:version_info.__str__` | yes | real |
| `pyparsing/67d3078/pyparsing:version_info.__str__` | yes | real |
| `pyparsing/4bb24ba/pyparsing:version_info.__str__` | yes | real |
| `pyparsing/d43ae3a/pyparsing:version_info.__str__` | yes | real |
| `pyparsing/90c3025/pyparsing:version_info.__str__` | yes | real |
| `pyparsing/dd391e8/pyparsing:version_info.__str__` | yes | real |

## By selection tier

| Tier | Picked | Checked | Findings |
|---|---|---|---|
| subject | 11 | 6 | 0 |
| wording | 37 | 27 | 10 |
| source-only | 48 | 20 | 5 |

## Every commit

- packaging `7ca67dc` [subject] refactor(metadata): make `_Validator` covariant (#1617): **checked**
- packaging `425291b` [subject] refactor: simplify SPDX suffix and Linux prefix parsing (#1614): **checked** (generator 1)
- packaging `1a62128` [subject] refactor(specifiers): cache the spec Version without a key (#1539): **nothing-checked** (cannot-build-inputs 4, property 1, signature-changed 2, unresolvable-hints 1)
- packaging `2d57ce2` [subject] refactor(dependency-groups): validate includes before resolving (#1439): **checked** (signature-changed 1, new 1)
- packaging `332d716` [subject] refactor(version): use explicit keywords in __replace__ (#1378): **checked** (signature-changed 1, property 1)
- packaging `f8630ea` [subject] refactor(tags): make _generic_abi and _cpython_abis iterators (#1347): **nothing-checked** (generator 5)
- packaging `ef91ddb` [subject] refactor(parser): replace the last typing.Union with PEP 604 syntax (#1369): **nothing-checked** (unresolvable-hints 5)
- packaging `4794f1c` [subject] refactor: use dataclass slots=True instead of manual __slots__ (#1368): **nothing-checked** (unresolvable-hints 1, cannot-build-inputs 3, generator 1)
- packaging `c567583` [subject] refactor(tags): use match statement for platform dispatch (#1365): **checked** (generator 3)
- packaging `d1ebe59` [subject] refactor: add slots=True to frozen dataclasses (#1366): **nothing-checked** (unpicklable-input 1, unresolvable-hints 3, cannot-build-inputs 2, generator 1)
- more-itertools `1b74b56` [wording] Fix/simplify `combination_with_replacement_index`: **checked**
- more-itertools `237388c` [wording] Simplify and speed up nth_permutation: **checked** (no-hints 4, generator 5)
- more-itertools `06f3181` [wording] Simplify nth_combination_with_replacement. Fix incorrect exception.: **checked**
- more-itertools `def2d82` [wording] Simplify nth_permutation. Fix incorrect exception.: **checked**
- more-itertools `fa3b62e` [wording] Simplify nth_combination with math.comb(): **checked**
- more-itertools `2af32e1` [wording] Add monotonic option to extract(): **nothing-checked** (new 1, generator 1)
- more-itertools `aebf56c` [wording] Simplify with a conditional expression: **checked** (generator 1)
- more-itertools `0709a37` [wording] General cleanups: **checked** (generator 5, no-hints 1)
- more-itertools `cd08f8d` [wording] Stick with the inline computation to be closer to the paper.: **checked** (no-hints 2)
- more-itertools `bc8c7ac` [wording] Simplify and speed-up only(). Harmonize the code with one().: **checked**
- idna `8c34ffc` [subject] Refactor uts46data into parallel arrays: **checked**
- idna `c532bae` [wording] Rename decode() lenient= option to display= (issue #248): **nothing-checked** (signature-changed 1)
- idna `ab7d46c` [wording] Tidy core helpers: hoist bidi sets, simplify length checks, dedupe codec regex: **checked** (cannot-build-inputs 1, signature-changed 1)
- idna `4367172` [source-only] Skip full validation for plain lowercase LDH labels in check_label: **checked**
- idna `ad116d3` [source-only] Accept memoryview in encode and decode so the codec path still works.: **checked** (signature-changed 4)
- idna `3914b75` [source-only] Split the STD3 disallowed-character range so uppercase is explicit: **checked**
- idna `1189629` [source-only] Range-encode joining_types for compact representation: **checked** (new 1, removed 1)
- idna `f90b87a` [source-only] Generic length limit for functions: **checked**
- idna `641e13d` [source-only] Apply PLR1714 and TRY300 refinements in alabel/valid_contexto: **checked**
- idna `9d86ba6` [source-only] Expand ruff lint set and apply surfaced fixes: **checked** (cannot-build-inputs 1)
- inflect `640741e` [wording] Simplify the get_count hint per Ruff PYI041 (int \| float -> float).: **nothing-checked** (signature-changed 1)
- inflect `f90d024` [source-only] Model grouping concerns: reuse _grouped_from_right, render per group: **checked** (removed 1, new 1)
- inflect `0ceb873` [source-only] Address review feedback on custom comma separator: **checked** (new 3, unpicklable-input 1, nondeterministic 1, cannot-build-inputs 1)
- inflect `6c265da` [source-only] Remove the compatibility shims for Python 3.8, unneeded since Python 3.10 is required.: **checked** (cannot-build-inputs 9, no-hints 2, unpicklable-input 8, nondeterministic 1)
- inflect `19de3d1` [source-only] fix: catch OverflowError in num() alongside ValueError: **checked**
- inflect `8e2f1cf` [source-only] _plequal: marginally reduce cyclomatic complexity (#223): **nothing-checked** (no-hints 1)
- inflect `0bf9533` [source-only] engine: migrate from py3.14-removed `ast` classes: **nothing-checked** (no-hints 1)
- boltons `922e7b2` [wording] fileutils, pathutils, namedutils: fix FilePerms bits, find depth, AtomicSaver cleanup, root-home shrinkuser, non-identifier names; include docs in sdist (#484, #518, #485, #539, #504, #573, #557): **checked** (no-hints 2, generator 1)
- boltons `d12d86a` [source-only] Fix Unicode line separators in iter_splitlines: **nothing-checked** (generator 1)
- boltons `bba729b` [source-only] Speed up MultiReplace match lookup: **nothing-checked** (no-hints 1)
- boltons `471dad1` [source-only] remove unused len(self) call in BarrelList._balance_list: **checked**
- boltons `ce60604` [source-only] bit more info in docstring: **nothing-checked** (no-hints 1)
- boltons `c0d580d` [source-only] backwards compatible once decorator (and test). doesn't rely on functools.cache (added in 3.9), just uses a nonlocal sentinel.: **nothing-checked** (no-hints 1, nested 1)
- boltons `ce7c7d2` [source-only] fix(human_readable_list): altering f-string syntax to have backwards compatibility with Python <3.12: **checked**
- boltons `b471712` [source-only] fix strutils: **nothing-checked** (syntax-error 41)
- boltons `c8c442b` [source-only] fix html2text: **nothing-checked** (syntax-error 41)
- boltons `0c88f25` [source-only] Fix Table.to_text() sizing: **checked**
- markdown-it-py `4d7bf9e` [wording] 🐛 FIX: Keep inline and image child edits in SyntaxTreeNode.to_tokens (#453): **checked** (nested 1)
- markdown-it-py `be6367a` [wording] 👌 Reject unterminated inline HTML in constant time (#428): **nothing-checked** (cannot-build-inputs 1, unresolvable-hints 1, new 1)
- markdown-it-py `8501cf3` [wording] 🐛 FIX: render hardbreak and inline HTML in image alt text (#409): **nothing-checked** (cannot-build-inputs 1)
- markdown-it-py `997232e` [wording] 👌 Fix quadratic inline tokenization on runs of special characters (#423): **nothing-checked** (cannot-build-inputs 5, new 3, unresolvable-hints 1)
- markdown-it-py `df6fd36` [wording] ✨Allow plugins to register inline terminator characters (#391): **checked** (new 2, removed 1, cannot-build-inputs 1)
- markdown-it-py `87b16e2` [wording] 🔧 simplify logic in scanDelims (#365): **nothing-checked** (cannot-build-inputs 1)
- markdown-it-py `c5161b5` [wording] 👌 Improve performance of "text" inline rule (#347): **nothing-checked** (new 1, cannot-build-inputs 1)
- markdown-it-py `95a215e` [source-only] 🔧 Build the docs on Python 3.13 and Sphinx 9, add Python 3.14 (#462): **nothing-checked** (no-hints 2)
- markdown-it-py `8933147` [source-only] 🔧 Add typing to Scanner (#382): **nothing-checked** (unresolvable-hints 1, cannot-build-inputs 2)
- markdown-it-py `e400964` [source-only] 👌 limit the number of autocompleted cells in a table (#364): **nothing-checked** (cannot-build-inputs 1)
- dateutil `2e87730` [source-only] Support PyPy 3.11 in the test matrix: **env-failed** (head-import-failed 2)
- dateutil `6c1a11f` [source-only] Use native TZ string parsing primitives: **nothing-checked** (removed 2, no-hints 5)
- dateutil `173b680` [source-only] Use functools.lru_cache for timezone offsets: **nothing-checked** (no-hints 4)
- dateutil `eff1c5c` [source-only] Use standard context managers and path checks: **nothing-checked** (no-hints 2, not-reachable 1, nested 1)
- dateutil `8c11dcf` [source-only] Use importlib.resources for time zone data: **checked** (signature-changed 2, no-hints 1, new 2)
- dateutil `0e91aa6` [source-only] Fix typo in the lazy import AttributeError message: **nothing-checked** (no-hints 1)
- dateutil `9e07c44` [source-only] Return None from gettz for names containing NUL bytes: **nothing-checked** (not-reachable 1, nested 1)
- dateutil `5fc0c18` [source-only] Documentation for the new tzfile: **nothing-checked** (not-reachable 1)
- dateutil `650e3f4` [source-only] Add backport for a bug in os.path.isfile: **nothing-checked** (not-reachable 1, nested 1)
- w3lib `cb7e28c` [wording] Fix base URL extraction after script end tags: **checked**
- w3lib `1dc698b` [wording] Decode byte URLs before extracting query parameters (#325): **checked**
- w3lib `08250ec` [wording] Extract _normalize_ipv6_host to satisfy pylint and cover its branches: **nothing-checked** (new 1, cannot-build-inputs 1)
- w3lib `7efcb39` [wording] extract _safe_url_split to avoid the extra unsplit/split in canonicalize_url: **checked** (new 2, cannot-build-inputs 2)
- w3lib `eb8eca6` [wording] cleanup: **checked** (signature-changed 1, unresolvable-hints 1)
- w3lib `644d75a` [wording] up coverage, add comments and docstrings, minor code refactoring: **checked** (cannot-build-inputs 1, unresolvable-hints 1)
- w3lib `0cdb179` [wording] rename local variables: **checked** (signature-changed 1)
- w3lib `ff9ac4b` [wording] fix typos, simplify imports: **nothing-checked** (unresolvable-hints 1)
- w3lib `c2878b7` [wording] Update tool versions, add pyupgrade, cleanup pylint (#234): **checked** (signature-changed 22, nested 2, generator 1, cannot-build-inputs 1)
- w3lib `33c3889` [source-only] avoid the is_url benchmark regression: **checked**
- pyparsing `b4175cf` [wording] Simplified ParseResults.deepcopy, replaced calls to copy_value with memo.get: **checked** (no-hints 4, removed 1)
- pyparsing `cc03a3d` [wording] Add DeprecationWarnings in indentedBlock and locatedExpr; clean up pre-PEP8 method references in test_unit.py: **checked** (no-hints 1)
- pyparsing `b34efe6` [wording] Add unit tests to verify DeprecationWarnings are emitted for helpers.py methods; clean up deprecated argument usages in helpers.py: **checked** (nested 1)
- pyparsing `0a030b4` [wording] Some code cleanup, black: **checked**
- pyparsing `67d3078` [wording] Some code cleanup in Forward._generateDefaultName and srange: **checked** (unpicklable-input 1, new 1)
- pyparsing `4bb24ba` [wording] Removed cached_property definition of mayReturnEmpty (conflicted with attribute defined in ParserElement.__init__), moved to computation of cached_property re; added check in Regex parseImpl* methods to raise ParseException if expr.mayReturnEmpty and matching beyond the end of the input string; added tests for deferred re compile in Regex, and refactored repetitive code in testParseUsingRegex: **checked** (removed 1, no-hints 3, property 1)
- pyparsing `d43ae3a` [wording] Code cleanup in And handling of Ellipsis terms: **checked** (signature-changed 1)
- pyparsing `90c3025` [source-only] Blackening: **checked**
- pyparsing `25a1f95` [source-only] Optimized version of ParseResults.__delitem__ - delete items in reverse index order, and break when at end of index range: **checked** (no-hints 6)
- pyparsing `dd391e8` [source-only] Redo regex for builtin quoted string expressions: **checked** (cannot-build-inputs 1)
- pyjwt `30b7ca1` [source-only] Use correct type annotation for PyJWK.from_json(algorithm=…) arg (#1198): **nothing-checked** (signature-changed 1)
- pyjwt `cff1ac5` [source-only] Fix redirect handler return annotation: **nothing-checked** (cannot-build-inputs 1)
- pyjwt `1451d70` [source-only] fix: do not store reference to algorithms dict on PyJWK (#1143): **nothing-checked** (cannot-build-inputs 1)
- pyjwt `99a8728` [source-only] chore: remove superfluous constants (#1136): **nothing-checked** (cannot-build-inputs 8)
- pyjwt `53e9381` [source-only] Annotate PyJWKSet.keys for pyright (#1134): **nothing-checked** (cannot-build-inputs 1)
- pyjwt `407f0bd` [source-only] Thoroughly test type annotations, and resolve errors (#1112): **nothing-checked** (unresolvable-hints 5, cannot-build-inputs 17, signature-changed 1)
- pyjwt `c0eae05` [source-only] Add pyupgrade as a pre-commit hook (#1109): **checked** (cannot-build-inputs 12, unresolvable-hints 4, signature-changed 2)
- pyjwt `3dd8ce2` [source-only] Typing fix: use `float` instead of `int` for `lifespan` and `timeout` (#1068): **nothing-checked** (signature-changed 2)
- pyjwt `843893d` [source-only] Fixes #1047: Correct `PyJWKClient.get_signing_key_from_jwt` annotation  (#1048): **nothing-checked** (signature-changed 1)
- pyjwt `a3d54b0` [source-only] Fix #1022: Map `algorithm=None` to "none" (#1056): **nothing-checked** (signature-changed 2)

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

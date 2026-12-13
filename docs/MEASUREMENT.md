# False-alarm measurement

Run on 2026-12-13 with Python 3.13.18 by `measure/measure.py` (SPEC §9.3), with default settings.

**Gate: FAIL** (only 46 commits checked (need 50); 14 findings unlabelled).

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
| tomlkit | `cb9cb4c` | 10 | 1 | 0 | 9 | 0 |
| pyparsing | `2b41a32` | 10 | 10 | 0 | 0 | 0 |
| pyjwt | `0d231bf` | 10 | 1 | 0 | 9 | 0 |
| **total** | | 96 | 46 | 1 | 49 | 0 |

## Functions (checked commits only)

- Found: 287
- Checked: 159 (145 with no difference found, 14 changed, 0 dict key order only)
- Skipped: 128
  - `cannot-build-inputs`: 37
  - `no-hints`: 26
  - `generator`: 16
  - `signature-changed`: 12
  - `new`: 12
  - `unpicklable-input`: 10
  - `removed`: 5
  - `unresolvable-hints`: 4
  - `property`: 2
  - `nondeterministic`: 2
  - `nested`: 2

## Findings

| Finding | Reproduced | Label |
|---|---|---|
| `more-itertools/06f3181/more_itertools.more:nth_combination_with_replacement` | yes | unlabelled |
| `more-itertools/def2d82/more_itertools.more:nth_permutation` | yes | unlabelled |
| `inflect/f90d024/inflect:engine.enword` | yes | unlabelled |
| `inflect/0ceb873/inflect:_group_thousands` | yes | unlabelled |
| `boltons/ce7c7d2/boltons.strutils:human_readable_list` | yes | unlabelled |
| `markdown-it-py/df6fd36/markdown_it.parser_inline:ParserInline.__init__` | yes | unlabelled |
| `pyparsing/b4175cf/pyparsing:version_info.__str__` | yes | unlabelled |
| `pyparsing/0a030b4/pyparsing.helpers:one_of` | yes | unlabelled |
| `pyparsing/0a030b4/pyparsing:version_info.__str__` | yes | unlabelled |
| `pyparsing/67d3078/pyparsing:version_info.__str__` | yes | unlabelled |
| `pyparsing/4bb24ba/pyparsing:version_info.__str__` | yes | unlabelled |
| `pyparsing/d43ae3a/pyparsing:version_info.__str__` | yes | unlabelled |
| `pyparsing/90c3025/pyparsing:version_info.__str__` | yes | unlabelled |
| `pyparsing/dd391e8/pyparsing:version_info.__str__` | yes | unlabelled |

## By selection tier

| Tier | Picked | Checked | Findings |
|---|---|---|---|
| subject | 11 | 6 | 0 |
| wording | 38 | 21 | 9 |
| source-only | 47 | 19 | 5 |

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
- tomlkit `87fc86a` [wording] Fix invalid TOML after deleting a nested dotted key in an inline table (#732): **nothing-checked** (cannot-build-inputs 3, new 1)
- tomlkit `85d391e` [wording] Keep an emptied dotted key inside an inline table (#664): **nothing-checked** (cannot-build-inputs 1)
- tomlkit `a963fe1` [wording] Preserve inline table key order in item() (#546) (#552): **checked** (cannot-build-inputs 11, new 1)
- tomlkit `1e70531` [wording] Use ", " separator when appending to a spaced inline table (#595): **nothing-checked** (cannot-build-inputs 1)
- tomlkit `43668dd` [wording] fix: keep newline after dotted inline table (#533): **nothing-checked** (cannot-build-inputs 1)
- tomlkit `11e22ae` [wording] fix: reject tables inside inline tables (#532): **nothing-checked** (cannot-build-inputs 2, new 1)
- tomlkit `86f4562` [wording] Render inline tables in O(n) instead of O(n^2) (#525): **nothing-checked** (cannot-build-inputs 1)
- tomlkit `281ca00` [wording] Place inline-table separator after the value, not the comment (#514): **nothing-checked** (cannot-build-inputs 1)
- tomlkit `a076a6a` [wording] Fix corrupt output when adding to a dotted key inside an inline table (#500): **nothing-checked** (new 1, cannot-build-inputs 1)
- tomlkit `5687396` [wording] Fix duplicated comma when removing a middle inline table element (#486): **nothing-checked** (cannot-build-inputs 1)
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

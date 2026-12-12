# False-alarm measurement

Run on 2026-12-12 with Python 3.13.18 by `measure/measure.py` (SPEC §9.3), with default settings.

**Gate: FAIL** (only 15 commits checked (need 50); 2 findings unlabelled).

## Repositories and commits

| Repo | HEAD | Commits | Checked | Env-failed | Nothing to check | Errors |
|---|---|---|---|---|---|---|
| idna | `afd11ea` | 3 | 2 | 0 | 1 | 0 |
| packaging | `08c75d0` | 10 | 5 | 0 | 5 | 0 |
| more-itertools | `a54fa18` | 10 | 7 | 0 | 3 | 0 |
| humanize | `4816b46` | 2 | 0 | 1 | 1 | 0 |
| inflect | `2084a52` | 2 | 0 | 0 | 2 | 0 |
| boltons | `d31d821` | 1 | 1 | 0 | 0 | 0 |
| markdown-it-py | `d504583` | 1 | 0 | 0 | 1 | 0 |
| python-semver | `011d37a` | 0 | 0 | 0 | 0 | 0 |
| tomli | `43a86ad` | 0 | 0 | 0 | 0 | 0 |
| markupsafe | `4e11127` | 0 | 0 | 0 | 0 | 0 |
| **total** | | 29 | 15 | 1 | 13 | 0 |

## Functions (checked commits only)

- Found: 73
- Checked: 44 (42 with no difference found, 2 changed, 0 dict key order only)
- Skipped: 29
  - `generator`: 16
  - `no-hints`: 7
  - `signature-changed`: 3
  - `cannot-build-inputs`: 1
  - `new`: 1
  - `property`: 1

## Findings

| Finding | Reproduced | Label |
|---|---|---|
| `more-itertools/06f3181/more_itertools.more:nth_combination_with_replacement` | yes | unlabelled |
| `more-itertools/def2d82/more_itertools.more:nth_permutation` | yes | unlabelled |

## Every commit

- idna `8c34ffc` Refactor uts46data into parallel arrays: **checked**
- idna `7aa2ae8` Simplify README and split idna-data docs into tools/README.md: **nothing-checked**
- idna `ab7d46c` Tidy core helpers: hoist bidi sets, simplify length checks, dedupe codec regex: **checked** (cannot-build-inputs 1, signature-changed 1)
- packaging `7ca67dc` refactor(metadata): make `_Validator` covariant (#1617): **checked**
- packaging `425291b` refactor: simplify SPDX suffix and Linux prefix parsing (#1614): **checked** (generator 1)
- packaging `1a62128` refactor(specifiers): cache the spec Version without a key (#1539): **nothing-checked** (cannot-build-inputs 4, property 1, signature-changed 2, unresolvable-hints 1)
- packaging `2d57ce2` refactor(dependency-groups): validate includes before resolving (#1439): **checked** (signature-changed 1, new 1)
- packaging `332d716` refactor(version): use explicit keywords in __replace__ (#1378): **checked** (signature-changed 1, property 1)
- packaging `f8630ea` refactor(tags): make _generic_abi and _cpython_abis iterators (#1347): **nothing-checked** (generator 5)
- packaging `ef91ddb` refactor(parser): replace the last typing.Union with PEP 604 syntax (#1369): **nothing-checked** (unresolvable-hints 5)
- packaging `4794f1c` refactor: use dataclass slots=True instead of manual __slots__ (#1368): **nothing-checked** (unresolvable-hints 1, cannot-build-inputs 3, generator 1)
- packaging `c567583` refactor(tags): use match statement for platform dispatch (#1365): **checked** (generator 3)
- packaging `d1ebe59` refactor: add slots=True to frozen dataclasses (#1366): **nothing-checked** (unpicklable-input 1, unresolvable-hints 3, cannot-build-inputs 2, generator 1)
- more-itertools `98f4b51` Refactor test cases in test_recipes.py: **nothing-checked**
- more-itertools `fda709a` Simplify seekable memory regression measurement: **nothing-checked**
- more-itertools `1b74b56` Fix/simplify `combination_with_replacement_index`: **checked**
- more-itertools `237388c` Simplify and speed up nth_permutation: **checked** (no-hints 4, generator 5)
- more-itertools `06f3181` Simplify nth_combination_with_replacement. Fix incorrect exception.: **checked**
- more-itertools `def2d82` Simplify nth_permutation. Fix incorrect exception.: **checked**
- more-itertools `fa3b62e` Simplify nth_combination with math.comb(): **checked**
- more-itertools `aebf56c` Simplify with a conditional expression: **checked** (generator 1)
- more-itertools `28359e0` Ruff cleanups: **nothing-checked**
- more-itertools `0709a37` General cleanups: **checked** (generator 5, no-hints 1)
- humanize `e7c04f4` Refactor: simplify `scientific()` and extract `_SUPERSCRIPT_MAP` constant (#313): **env-failed** (head-import-failed 1, unresolvable-hints 1)
- humanize `5306d9a` Refactor test_i18n to use NOW as a fixture: **nothing-checked**
- inflect `640741e` Simplify the get_count hint per Ruff PYI041 (int \| float -> float).: **nothing-checked** (signature-changed 1)
- inflect `d9a367c` Expect modern ruff and simplify configs (jaraco/skeleton#185): **nothing-checked**
- boltons `922e7b2` fileutils, pathutils, namedutils: fix FilePerms bits, find depth, AtomicSaver cleanup, root-home shrinkuser, non-identifier names; include docs in sdist (#484, #518, #485, #539, #504, #573, #557): **checked** (no-hints 2, generator 1)
- markdown-it-py `87b16e2` 🔧 simplify logic in scanDelims (#365): **nothing-checked** (cannot-build-inputs 1)

## What this run shows

**The gate can't pass with the §9.3 selection rule as written.** Across the ten
repos, only 29 commits in the last 24 months have a subject starting with
"refactor", or mention "simplify" or "clean up" when a repo has fewer than five.
Three repos have none at all. Even with zero env failures, 29 is short of 50.
The other 13 picked commits change no function Lockstep can find: tests, docs,
type hints, or code outside a function. Reaching 50 needs a human decision
(SPEC §9.3 is the human's call), for example one of:

1. Widen the subject match to `refactor|simplify|clean ?up|tidy|extract|inline|rename`,
   and pick any commit that changes `.py` files under the package and no tests.
2. Add repos with more refactor commits (the window and the cap of 10 per repo
   both limit the yield).
3. Lower the commit floor.

Option 1 is the strongest: it keeps the gate's bar and measures the false-alarm
rate on far more code. It does add findings that are real changes, but those
get labelled `real` and don't count against the gate.

**Both findings reproduced**: the rerun gave the same counterexample, and the
emitted test passed on base and failed on head. Both commits say they change
behaviour ("Fix incorrect exception"), so they look like real behaviour changes
caught correctly. The label is still the human's to give in `measure/labels.toml`.
They're intended fixes, so there's no upstream issue to draft.

- `nth_combination_with_replacement('abcde', r=7, index=320)` raised `ValueError`
  before and returns `('c', 'd', 'e', 'e', 'e', 'e', 'e')` now.
- `nth_permutation('abc', r=5, index=0)` raised `ValueError` before and raises
  `IndexError` now.

**Coverage gaps the run exposed** (documented limitations, not artifacts):

- Generators are the largest skip reason (16 of 29), almost all in more-itertools.
  Comparing a generator means consuming it, with a bound. That's a post-1.0 feature.
- humanize's one picked function commit is `env-failed`: `humanize._version` is
  generated by hatch-vcs and isn't committed, so neither worktree imports it.
  This is the known gotcha in CLAUDE.md, and it's reported as `head-import-failed`
  with the error, as designed.
- A hint naming a type imported under `if TYPE_CHECKING:` (humanize's
  `NumberOrString`) is `unresolvable-hints`, as designed.

No crash, no `error` exit, and no worker left behind in any of the 29 runs.

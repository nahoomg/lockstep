# 0004: Emitted regression tests pin the base behaviour

- **Status:** accepted
- **Date:** 2026-12-12

## Context
A counterexample in a report is easy to dismiss and gone after the next push. A failing test in the repository is not. But Lockstep can't know whether a difference was intended: a "refactor" sometimes fixes a bug on purpose.

## Decision
- `--emit-tests DIR` writes one pytest file per module with a `changed` function. Each test calls the function with the counterexample and asserts the **base** outcome. On head it fails until someone decides.
- Assertions are as strict as Lockstep's comparison where `==` isn't: a type check before `result == v`, so `True` against `1` or `1` against `1.0` still fails. The check is `type(result) is T` where the canonical tree keeps the exact type, and an `isinstance` over the merged family where it doesn't (an int subclass, a frozenset, an `OrderedDict`), so the test still passes on base; and `type(excinfo.value) is E` after `pytest.raises(E)`, so a subclass raised by head still fails.
- A test is emitted only when it can be written faithfully: every argument and the base result are literals that round-trip through `ast.literal_eval`, or dataclasses with the default repr whose fields are; the base outcome is a return or a raise; and the difference isn't only in argument mutation, which an `assert` on the result wouldn't catch. Otherwise the report says "no test emitted" and why.
- Lockstep formats the code itself (lines up to 100 characters) and the header says how to handle an intended change: update or delete the test on purpose.

## Consequences
- Easier: the finding becomes a commit-able, reviewable artefact, and keeping an intended change is an explicit act in the diff.
- Harder: a deliberate fix needs one more edit, deleting or updating the test. Some differences get no test, mutation-only ones and non-literal values in particular.

# 0002: What counts as the same behaviour

- **Status:** accepted
- **Date:** 2026-12-12

## Context
A trust tool that cries wolf is worse than none: one false alarm in a PR comment teaches people to ignore the next one. But a lenient comparison hides real changes. Refactors legitimately change things that are observable in principle but rarely matter to callers: exception messages, private attributes, float rounding in the fifteenth digit, dict insertion order.

## Decision
These are the default rules (SPEC §6.7). Most have a setting:
- Exceptions compare by qualified type, not message (`exceptions = "type"`; `message` and `any` also exist).
- Floats compare with `rel_tol = 1e-9`. NaN equals NaN, and `-0.0` equals `0.0`.
- Objects compare by qualified type and public attributes, and dataclasses by their `compare=True` fields. Private attributes are internal state.
- A difference in dict key order alone gives `order-only`, a separate, low-severity verdict that doesn't fail CI by default (`--fail-on order` makes it fail).
- `bool` and `int` differ (`True` isn't `1`), and so do `list` and `tuple`.
- Changes a call makes to its arguments are part of its behaviour, compared by the same rules.
- A one-sided timeout, block or crash is a change, once reruns with twice the timeout confirm it.
- Every candidate difference is rerun twice on both sides. Anything that doesn't repeat is nondeterministic, not a finding.

## Consequences
- Easier: harmless rewrites raise fewer false alarms, and every finding comes with a counterexample that reproduces.
- Harder: by default, some real changes stay hidden: a changed exception message that callers parse, a private attribute that matters, float differences below 1e-9. Users can tighten the settings.
- The Phase 8 measurement tests these defaults on real refactor commits. An artifact found there changes this ADR, not just the code.

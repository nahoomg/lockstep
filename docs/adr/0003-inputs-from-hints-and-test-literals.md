# 0003: Inputs come from type hints and from literals in the project's tests

- **Status:** accepted
- **Date:** 2026-12-12

## Context
Lockstep needs inputs for functions it has never seen. Random values from type hints alone rarely reach the interesting branches: a `str` parameter of `parse_price` almost never draws `"12.34"`, so most examples hit the same error path in both versions. The project's own tests already hold realistic arguments, written by people who know the domain.

## Decision
- Strategies come from `typing.get_type_hints` on the head function, through `st.from_type`, so they follow head's classes. Pickle then sends those values to each worker by reference, and each worker rebuilds them as its own version's classes.
- The harvest reads the test files of *both* versions and takes every literal argument of every call to the function's name. A test deleted by the change still contributes its values.
- A call whose required arguments are all literal becomes an explicit `@example` (up to 50). Every literal joins its parameter's value pool (up to 100), drawn with `st.sampled_from`.
- A `str` parameter also draws short strings over the characters seen in its pool, plus `0123456789-+., ` when any of them contains a digit. That's how `-0` turns up for `parse_price`.
- Parameters without hints use only harvested values. Without those, the function is skipped as `no-hints`, never guessed at.
- Methods get `self` from `st.builds(<head class>)`; their harvested calls feed pools but not explicit examples, because `self` isn't a literal.

## Consequences
- Easier: realistic inputs with no configuration, and determinism, because the sources are files in the repo.
- Harder: untyped code is checked only as far as its tests show literal calls. Building inputs runs constructors in the parent process, outside the side-effect guard (SPEC §6.5).
- Inferring argument types from call sites in the tests is a v0.2 idea.

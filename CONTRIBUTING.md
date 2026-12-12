# Contributing

1. Install [uv](https://docs.astral.sh/uv/) and git, then run `uv sync`.
2. Run `make check` before every commit: ruff format check, ruff lint, mypy strict on `src`, and all tests.
3. Use [Conventional Commits](https://www.conventionalcommits.org/), one logical change per commit.
4. Every acceptance criterion in `docs/SPEC.md` has a test named after it, for example `test_ac4_4_one_sided_timeout_is_a_change`. Never weaken, skip or delete a test to make it pass.
5. Tests build their own git repos in `tmp_path` (see `tests/support.py`) and never use the network.

To see the demo repo by hand: `uv run lockstep demo --keep` prints where it kept it.

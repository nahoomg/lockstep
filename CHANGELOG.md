# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-13

The first release. Measured on 53 commits from 10 Python libraries: 15
differences reported, all reproduced, none a tool artifact (docs/MEASUREMENT.md).

### Added
- `lockstep check`: runs the base and head version of every changed function in
  two sandboxed worker processes on the same Hypothesis inputs, and reports what
  each returned, raised or mutated. Every difference is confirmed by rerunning it
  and then shrunk.
- `lockstep scan`: lists changed functions and why any can't be checked.
- `lockstep demo`: the two-minute demo on a built-in repo.
- Text, JSON (schema 1) and Markdown reports; `--emit-tests` writes pytest
  regression tests that pin the base behaviour.
- The pytest plugin: `pytest --lockstep --lockstep-base REF`.
- The GitHub Action, with a job summary and one sticky PR comment.
- `[tool.lockstep]` configuration.
- The false-alarm measurement script (`measure/`, development only).

### Comparison rules worth knowing
- Paths inside values are compared with each worker's own root replaced by
  `<root>` and its working directory by `<cwd>`, and memory addresses dropped
  from reprs.
- Decorated functions are called with positional arguments.
- A function deleted or rebound at import time is skipped as `not-reachable`.

# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

Prepared for 1.0.0, which waits on the launch gate (docs/MEASUREMENT.md).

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

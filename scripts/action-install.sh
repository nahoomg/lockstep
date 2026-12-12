#!/usr/bin/env bash
# Install Lockstep from the action's own checkout into the workflow's Python (SPEC §4.7).
set -euo pipefail
"$PYTHON" -m pip install --quiet "$GITHUB_ACTION_PATH"
"$PYTHON" -m pytest_lockstep --version

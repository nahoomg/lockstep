#!/usr/bin/env bash
# Run Lockstep for a pull request, write the job summary and the sticky comment (SPEC §4.7).
# Every input arrives through the environment; none is interpolated into this script.
set -euo pipefail

if [[ "${EVENT_NAME:-}" == "pull_request_target" ]]; then
  echo "::error::Lockstep runs the pull request's code. Use it on pull_request, never on pull_request_target."
  exit 2
fi
if [[ -z "${BASE_SHA:-}" || -z "${HEAD_SHA:-}" ]]; then
  echo "::error::Lockstep needs a pull_request event, or base and head inputs."
  exit 2
fi

# pull_request.base.sha is the base branch's tip; compare against where head branched off.
if merge_base="$(git merge-base "$BASE_SHA" "$HEAD_SHA" 2>/dev/null)" && [[ -n "$merge_base" ]]; then
  BASE_SHA="$merge_base"
fi

report_json="$RUNNER_TEMP/lockstep.json"
report_md="$RUNNER_TEMP/lockstep.md"
rm -f "$report_json" "$report_md"

set +e
# EXTRA_ARGS is deliberately unquoted: it's the workflow author's input, split into words.
# shellcheck disable=SC2086
"$PYTHON" -m pytest_lockstep check --base "$BASE_SHA" --head "$HEAD_SHA" --fail-on "${FAIL_ON:-changed}" \
  --write json="$report_json" --write markdown="$report_md" ${EXTRA_ARGS:-}
status=$?
set -e

if [[ -f "$report_json" ]]; then
  if [[ -f "$report_md" ]]; then
    cat "$report_md" >> "$GITHUB_STEP_SUMMARY"
  fi
  echo "verdict=$(jq -r .verdict "$report_json")" >> "$GITHUB_OUTPUT"
fi

if [[ "${COMMENT:-true}" == "true" && -n "${PR_NUMBER:-}" && -f "$report_md" ]]; then
  repo="${GITHUB_REPOSITORY:?}"
  if ! listing="$(gh api --paginate "repos/$repo/issues/$PR_NUMBER/comments" \
      --jq '.[] | select(.body | startswith("<!-- lockstep-report -->")) | .id' 2>&1)"; then
    echo "::warning::Lockstep couldn't read the pull request's comments: $listing"
  else
    existing="$(printf '%s\n' "$listing" | tail -n 1)"
    if [[ "$existing" =~ ^[0-9]+$ ]]; then
      method=PATCH
      endpoint="repos/$repo/issues/comments/$existing"
    else
      method=POST
      endpoint="repos/$repo/issues/$PR_NUMBER/comments"
    fi
    if ! out="$(gh api -X "$method" "$endpoint" -F body=@"$report_md" 2>&1)"; then
      echo "::warning::Lockstep couldn't post its comment (a read-only token, as on pull requests from forks?): $out"
    fi
  fi
fi

exit "$status"

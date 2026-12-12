#!/usr/bin/env bash
# Build the demo repo (SPEC §12.1) in DEST: common + base, commit, then head, commit.
# For manual verification until `lockstep demo` exists.
set -euo pipefail
dest="${1:?usage: dev-demo-repo.sh DEST}"
here="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$here/src/pytest_lockstep/demo_fixture"
rm -rf "$dest"
mkdir -p "$dest"
export GIT_AUTHOR_NAME="Lockstep demo" GIT_AUTHOR_EMAIL="demo@lockstep.invalid"
export GIT_COMMITTER_NAME="Lockstep demo" GIT_COMMITTER_EMAIL="demo@lockstep.invalid"
copy() {
  (cd "$fixture/$1" && find . -type f -name '*.txt') | while read -r f; do
    mkdir -p "$dest/$(dirname "$f")"
    cp "$fixture/$1/$f" "$dest/${f%.txt}"
  done
}
git -C "$dest" init -q -b main
git -C "$dest" config commit.gpgsign false
copy common
copy base
git -C "$dest" add -A
GIT_AUTHOR_DATE=2027-01-01T00:00:00Z GIT_COMMITTER_DATE=2027-01-01T00:00:00Z \
  git -C "$dest" commit -q -m "feat: prices and cart totals"
copy head
git -C "$dest" add -A
GIT_AUTHOR_DATE=2027-01-01T00:01:00Z GIT_COMMITTER_DATE=2027-01-01T00:01:00Z \
  git -C "$dest" commit -q -m "refactor: simplify price parsing and cart total (no behaviour change)"

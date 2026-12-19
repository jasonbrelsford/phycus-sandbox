#!/usr/bin/env bash
# Open a pull request that brings the sandbox replica up to date with upstream phycus.
#
#   scripts/replica/sync.sh
#
# Run from a clone of the replica (origin = the replica) with `gh` logged in as an account that can
# push to it. It never touches main directly: it merges upstream/main into a new branch, checks the
# drift rules, pushes the branch and opens a PR for a human to review and merge.
# Needs a token with the `workflow` scope because upstream changes may include workflow files.
set -euo pipefail

UPSTREAM_URL="${UPSTREAM_URL:-https://github.com/societyforimmunepolymorphism/phycus.git}"
cd "$(git rev-parse --show-toplevel)"

[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "Working tree has uncommitted changes; stop." >&2; exit 1; }
git remote get-url upstream >/dev/null 2>&1 || git remote add upstream "$UPSTREAM_URL"
git fetch -q origin main
git fetch -q upstream main

behind="$(git rev-list --count origin/main..upstream/main)"
if [ "$behind" -eq 0 ]; then
  echo "Replica main is up to date with upstream main ($(git rev-parse --short upstream/main))."
  exit 0
fi

sha="$(git rev-parse --short upstream/main)"
branch="sync/upstream-$sha"
if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
  echo "Branch $branch already exists on origin; review or close that sync PR first." >&2
  exit 1
fi

git switch -q -C "$branch" origin/main
if ! git merge --no-ff -q -m "Sync with upstream main @ $sha" upstream/main; then
  echo "Merge conflicts with upstream. Files:" >&2
  git diff --name-only --diff-filter=U >&2
  git merge --abort
  git switch -q - || true
  echo "Resolve by hand: the replica changed a file that upstream also changed." >&2
  exit 2
fi

scripts/replica/drift.sh HEAD

git push -q -u origin "$branch"
commits="$(git log --no-merges --format='- %h %s' origin/main..upstream/main | head -40)"
gh pr create --base main --head "$branch" \
  --title "Sync with upstream main @ $sha" \
  --body "Brings the replica up to date with upstream main (${behind} commit(s)).

${commits}

Checked with scripts/replica/drift.sh: no files outside replica-allowlist.txt differ.
Merge needs a human review by the other account (researcher and curator are different people)."

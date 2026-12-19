#!/usr/bin/env bash
# Report how far the sandbox replica has strayed from upstream phycus.
#
#   scripts/replica/drift.sh [REF]      (REF defaults to HEAD)
#
# - behind: upstream commits the replica does not have yet (informational).
# - drift:  files the replica changed since it diverged from upstream that are NOT listed in
#           replica-allowlist.txt. Any such file is a failure (exit 1).
# Writes behind/ahead/drift to $GITHUB_OUTPUT and a summary to $GITHUB_STEP_SUMMARY when set.
set -euo pipefail

UPSTREAM_URL="${UPSTREAM_URL:-https://github.com/societyforimmunepolymorphism/phycus.git}"
REF="${1:-HEAD}"
ALLOWLIST="$(git rev-parse --show-toplevel)/replica-allowlist.txt"

git remote get-url upstream >/dev/null 2>&1 || git remote add upstream "$UPSTREAM_URL"
git fetch -q upstream main

base="$(git merge-base "$REF" upstream/main)"
behind="$(git rev-list --count "$REF"..upstream/main)"
ahead="$(git rev-list --count upstream/main.."$REF")"

patterns=()
while IFS= read -r line; do
  case "$line" in ''|\#*) continue ;; esac
  patterns+=("$line")
done < "$ALLOWLIST"

drift=()
allowed=0
while IFS= read -r f; do
  [ -z "$f" ] && continue
  ok=0
  for p in "${patterns[@]}"; do
    # shellcheck disable=SC2053  # glob match against the allowlist pattern is intended
    if [[ "$f" == $p ]]; then ok=1; break; fi
  done
  if [ "$ok" = 1 ]; then allowed=$((allowed + 1)); else drift+=("$f"); fi
done < <(git diff --name-only "$base" "$REF")

echo "upstream main: $(git rev-parse --short upstream/main)   replica ($REF): $(git rev-parse --short "$REF")"
echo "merge-base:    ${base:0:7}"
echo "behind=$behind ahead=$ahead allowed-changes=$allowed drift=${#drift[@]}"
if [ "${#drift[@]}" -gt 0 ]; then
  echo "Files changed in the replica that are not in replica-allowlist.txt:"
  printf '  %s\n' "${drift[@]}"
fi

if [ -n "${GITHUB_OUTPUT:-}" ]; then
  { echo "behind=$behind"; echo "ahead=$ahead"; echo "drift=${#drift[@]}"; } >> "$GITHUB_OUTPUT"
fi
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  {
    echo "### Replica vs upstream"
    echo "- behind upstream: **$behind** commit(s)"
    echo "- ahead of upstream: **$ahead** commit(s) (allowed changes: $allowed)"
    echo "- files outside the allowlist: **${#drift[@]}**"
    for f in "${drift[@]}"; do echo "  - \`$f\`"; done
  } >> "$GITHUB_STEP_SUMMARY"
fi

[ "${#drift[@]}" -eq 0 ]

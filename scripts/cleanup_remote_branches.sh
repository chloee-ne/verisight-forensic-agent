#!/usr/bin/env bash
# Safely clean up stale remote branches on origin (keeps main).
# Usage:
#   bash scripts/cleanup_remote_branches.sh            # dry-run (default)
#   bash scripts/cleanup_remote_branches.sh --execute  # actually delete remote branches

set -euo pipefail

EXECUTE=false
if [[ "${1:-}" == "--execute" ]]; then
  EXECUTE=true
fi

git fetch --prune origin

PROTECTED_REGEX='^(main|HEAD)$'
BRANCHES=$(git branch -r --format='%(refname:short)' \
  | sed 's|^origin/||' \
  | grep -Ev "$PROTECTED_REGEX" || true)

if [[ -z "$BRANCHES" ]]; then
  echo "No stale remote branches found."
  exit 0
fi

COUNT=$(echo "$BRANCHES" | wc -l | tr -d ' ')
echo "Found $COUNT non-main remote branch(es):"
echo "$BRANCHES" | sed 's/^/  - /'
echo

if [[ "$EXECUTE" == "false" ]]; then
  echo "DRY RUN: No branches were deleted."
  echo "Run with --execute to delete these branches from origin:"
  echo "  bash scripts/cleanup_remote_branches.sh --execute"
  exit 0
fi

while IFS= read -r branch; do
  [[ -z "$branch" ]] && continue
  echo "Deleting origin/$branch ..."
  git push origin --delete "$branch"
done <<< "$BRANCHES"

echo "Done. Remote branches cleaned."

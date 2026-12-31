#!/bin/bash

# Commit files and push them to a branch that other CI jobs may be pushing to.
# Usage: commit-and-push.sh BRANCH MESSAGE FILE...

set -euo pipefail

branch=$1
message=$2
shift 2

git config user.name "stackhpc-ci"
git config user.email "22933334+stackhpc-ci@users.noreply.github.com"
git add "$@"
if git diff --cached --quiet; then
  echo "::notice::$* on $branch is already up to date"
  exit 0
fi
git commit -m "$message"
for attempt in $(seq 1 5); do
  if git fetch origin "$branch" &&
      git rebase "origin/$branch" &&
      git push origin "HEAD:refs/heads/$branch"; then
    exit 0
  fi
  git rebase --abort 2>/dev/null || true
  echo "Attempt $attempt to push to $branch failed"
  sleep $((attempt * 10))
done
echo "::error::Failed to push to $branch: $message"
exit 1

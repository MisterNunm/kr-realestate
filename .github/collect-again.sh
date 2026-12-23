#!/bin/sh
# Start the collect workflow again on a new machine, but not forever.
if [ "$ATTEMPT" -ge 15 ]; then
  echo "::error::Still not finished after $ATTEMPT runs"
  exit 1
fi
echo "::notice::Run $ATTEMPT did not finish, starting another one"
gh workflow run collect.yml --ref "$GITHUB_REF_NAME" -f type="${TYPE:-all}" -f attempt=$((ATTEMPT + 1)) -f smoke_only="${SMOKE_ONLY:-false}"

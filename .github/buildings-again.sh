#!/bin/sh
# Some GitHub runners cannot reach the Korean sites. Start again on another one, ten times at most.
if [ "$ATTEMPT" -ge 10 ]; then
  echo "::error::No runner reached the sources in $ATTEMPT attempts"
  exit 1
fi
gh workflow run buildings.yml --ref main -f attempt=$((ATTEMPT + 1))

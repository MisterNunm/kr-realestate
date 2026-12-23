#!/bin/sh
# Many GitHub machines cannot reach the Korean sites. That is not a failure: on main, start again
# on another machine, ten times at most. The later steps only run when ok=true is set here.
code=0
python3 -m buildings check || code=$?
if [ "$code" = 0 ]; then
  echo "ok=true" >> "$GITHUB_OUTPUT"
elif [ "$code" != 75 ]; then # 75 means that the sites do not answer, anything else is a real error
  exit "$code"
elif [ "$ON_MAIN" != true ]; then
  echo "::warning::NOT TESTED: this machine cannot reach the Korean sites. Re-run the job."
elif [ "$ATTEMPT" -ge 10 ]; then
  echo "::error::No machine reached the sources in $ATTEMPT attempts"
  exit 1
else
  echo "::notice::This machine cannot reach the Korean sites. Starting again on another one."
  gh workflow run buildings.yml --ref main -f attempt=$((ATTEMPT + 1))
fi

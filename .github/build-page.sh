#!/bin/sh
# Build site/data from the raw files in the GitHub Release. Used to publish and to check a change.
set -e
mkdir -p raw
count=$(gh api "repos/$GITHUB_REPOSITORY/releases?per_page=100" --jq '[.[] | select(.tag_name == "raw-data") | .assets[]] | length')
if [ "$count" != 0 ]; then
  gh release download raw-data --dir raw --pattern "*.jsonl.gz"
  gh release download raw-data --dir raw --pattern "commute-*.json.gz" || echo "::notice::No commute data yet"
  gh release download raw-data --dir raw --pattern "rates.json" || echo "::notice::No newer average rates yet"
fi
python3 -m collector build
[ -f site/data/meta.json ] || exit 0
if [ -f raw/rates.json ]; then cp raw/rates.json site/data/rates.json; fi
echo "Adding coordinates, 주차 and 배정 초등학교"
python3 -m buildings enrich
if [ -f raw/commute-rail.json.gz ] && [ -f raw/commute-roads.json.gz ]; then
  echo "Adding commute and driving times"
  python3 -m venv /tmp/commute
  /tmp/commute/bin/pip install -q -r pipeline/commute/requirements.txt
  mkdir -p site/data/commute
  gunzip -c raw/commute-rail.json.gz > site/data/commute/rail.json
  /tmp/commute/bin/python -m pipeline.commute.enrich site/data raw/commute-roads.json.gz $(ls raw/commute-bus.json.gz raw/commute-stops.json.gz 2>/dev/null)
fi

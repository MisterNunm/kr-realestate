#!/bin/sh
# Save the named files of raw/ in the raw-data release and rebuild the page.
for name in "$@"; do
  [ ! -f "raw/$name.jsonl.gz" ] || gh release upload raw-data "raw/$name.jsonl.gz" --clobber
done
gh workflow run publish.yml --ref main

#!/bin/sh
# Get the API answers collected so far from the raw-data release.
# apt-* and offi-* are the deals, for buildings that no 단지 list has.
mkdir -p raw
for name in $(gh release view raw-data --json assets --jq '.assets[].name' |
    grep -E '^(kapt|kapt-11|kapt-list|kapt-base|register|register-11|supply|juso|shop-points)[.]jsonl[.]gz$|^offi-|^apt-trade-|^apt-rent-.*-'"$(TZ=Asia/Seoul date +%Y)"); do
  gh release download raw-data --dir raw --pattern "$name" --clobber
done

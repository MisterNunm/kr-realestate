#!/bin/sh
# Get the API answers collected so far from the raw-data release.
# address* is the 도로명주소 위치정보요약DB, added by hand when there is one.
mkdir -p raw
for name in $(gh release view raw-data --json assets --jq '.assets[].name' |
    grep -E '^(kapt|kapt-11|kapt-list|kapt-base|register|register-11|supply|shop-points)[.]jsonl[.]gz$|^address'); do
  gh release download raw-data --dir raw --pattern "$name" --clobber
done

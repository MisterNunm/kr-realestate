#!/bin/sh
# Get the API answers collected so far from the raw-data release.
# offi-* are the 오피스텔 deals, which stand in for a 단지 list.
mkdir -p raw
for name in $(gh release view raw-data --json assets --jq '.assets[].name' |
    grep -E '^(kapt|kapt-11|kapt-list|kapt-base|register|register-11|supply|shop-points)[.]jsonl[.]gz$|^offi-'); do
  gh release download raw-data --dir raw --pattern "$name" --clobber
done

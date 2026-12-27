#!/bin/sh
# Get the API answers collected so far from the raw-data release.
# AL_* are the GIS건물통합정보 files, added by hand. apt-* and offi-* are the deals, for buildings that no 단지 list has.
mkdir -p raw
year=$(TZ=Asia/Seoul date +%Y)
prev=$((year - 1))
for name in $(gh release view raw-data --json assets --jq '.assets[] | select(.state == "uploaded") | .name' |
    grep -E '^(kapt|kapt-11|kapt-list|kapt-base|register|register-11|supply|shop-points|facility-points)[.]jsonl[.]gz$|^offi-|^AL_|^apt-trade-|^apt-rent-.*-('"$year"'|'"$prev"')[.]jsonl[.]gz$'); do
  gh release download raw-data --dir raw --pattern "$name" --clobber
done

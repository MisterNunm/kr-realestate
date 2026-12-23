# 실거래가 data

How the collector works, and the exact format behind section 6 of the build plan.

## Running it

The `Collect 실거래가` workflow runs daily at 03:17 Korea time. It needs the Actions secret `DATA_GO_KR_KEY`.

1. `python3 -m collector smoke` checks the key and both APIs with one 구 and month.
2. `python3 -m collector collect` fetches missing months, 아파트 before 오피스텔 and 빌라, 서울 before 경기 and 인천, newest year first, and re-reads the latest 3 months (12 on the 1st). It saves after every year and continues where it stopped.
3. `python3 -m collector build` writes `site/data/`.
4. `python3 -m buildings enrich` adds coordinates, 주차 and 배정 초등학교. See [BUILDINGS.md](BUILDINGS.md).

- Many GitHub machines cannot reach data.go.kr. A run that lands on one starts itself again on another. It does the same when time runs out, at most 15 times.
- Each month is checked against the API's own `totalCount`. A month that does not match is not stored.
- Raw rows are kept exactly as returned, as assets of the GitHub Release `raw-data`.
- 오피스텔 (`offi`) and 연립다세대 (`villa`) need their own approval on data.go.kr. Until then a run skips them without failing. The API files old deals under today's 시군구 codes, so `merged` in `regions.json` stays empty. More regions go in `collector/regions.py`, more APIs in `collector/api.py`.
- Tests: `python3 -m unittest tests.test_collector`. All rows in them are made up.

The `Publish page` workflow does steps 3 and 4 and puts `site/` on GitHub Pages after every collection and every change to the page on `main`.

## Files in `site/data/`

Money is in 만원, area is 전용면적 in square metres (2 decimals), dates are contract dates. Missing values are `null`. All files come from one build and must be used together.

| File | Format |
|---|---|
| `regions.json` | `{"regions": [{"code", "name", "sido", "center", "merged"}]}`. `center` is null until coordinates exist |
| `complexes/{code}.json` for 아파트, `complexes/{type}/{code}.json` for `offi` and `villa` | `{"complexes": [{"id", "type", "name", "dong", "jibun", "lat", "lng", "built", "areas", "parking", "school", "commute", "road"}]}` |
| `summary/{type}/{sido}.json`, sido is `11`, `41` or `28` | `{"cols": [...], "rows": [[...]]}`. Medians and counts cover the last 12 months and leave out cancelled deals. `summary/apt.json` holds all 시도 until nothing reads it any more |
| `deals/{type}/{trade or rent}/{code}/{year}.json` | Columns of equal length, see below |
| `meta.json` | `{"built_at", "fixture", "coverage": {type: {code: {"from", "to", "trade", "rent"}}}}`. A 시군구 is listed once it has data, and its counts include cancelled deals |

Deal columns:

| Column | Meaning |
|---|---|
| `b` | Position of the building in `complexes` |
| `a` | Position of the area in that building's `areas` |
| `d` | Day of the year, 1 January is 1 |
| `f` | Floor |
| `p` | Price, or deposit |
| `r` | Monthly rent, 0 for 전세. Rent files only |
| `x` | Flags added together: 1 cancelled, 2 직거래, 4 갱신 계약 |

## Building ids

- `id` is the 단지일련번호 (`aptSeq`) of the 매매 API, such as `11110-2212`.
- Both APIs return `aptSeq`, seen on 2026-12-23. A rent without one is matched by 동, 지번 and name, then by 동, 지번 and build year when only one building fits.
- 오피스텔 and 빌라 have no `aptSeq`, so their id comes from 동, 지번 and name and has an `o` or `v`. A 빌라 without a name has `name: null`.
- An 아파트 that still has no match gets an id with an `x`, such as `11110-x1a2b3c4d5e`. Its id changes if a 매매 is reported later.

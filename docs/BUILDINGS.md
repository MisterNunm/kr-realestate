# 단지 정보: 주차, coordinates, 배정 초등학교, 공급면적

`python3 -m buildings collect` writes `raw/buildings.jsonl.gz`, one record per 단지 in 서울, 경기 and 인천.
`python3 -m buildings enrich` copies it into `site/data/complexes/**/*.json` and fills `center` in `regions.json`. Run it right after the 실거래가 build. It needs only the standard library.

## Sources

| Data | Source | Key |
|---|---|---|
| 단지 list, 지번, 도로명주소, 세대수, 사용승인일 | [한국부동산원 단지 식별정보](https://www.data.go.kr/data/15106861/fileData.do) | No |
| 주차, coordinates (서울) | [서울시 공동주택 아파트 정보](https://data.seoul.go.kr/dataList/OA-15818/S/1/datasetView.do) | No |
| Coordinates of other 단지 | [소상공인시장진흥공단 상가(상권)정보](https://www.data.go.kr/data/15083033/fileData.do): the point of a shop on the same lot or road address | No |
| Coordinates of the rest | Worked out from the known buildings on the same road, see below | No |
| 통학구역 | [초등학교통학구역](https://www.data.go.kr/data/15159265/fileData.do) and [학교학구도연계정보](https://www.data.go.kr/data/15021158/standard.do) | No |
| 주차 with 지상/지하 | K-apt [단지 목록](https://www.data.go.kr/data/15057332/openapi.do) and [기본 정보](https://www.data.go.kr/data/15058453/openapi.do) APIs | `DATA_GO_KR_KEY` |
| 주차 of other 아파트, 공급면적 | [건축물대장 API](https://www.data.go.kr/data/15134735/openapi.do) | `DATA_GO_KR_KEY` |

K-apt's own Excel file is not used, because the site refuses automated downloads. K-apt answers with error 04 when it is called too fast, so it gets two calls at a time.

## The workflow

"Collect 단지 정보" runs every day at 00:23 in Korea. The `files` job publishes the public files and all answers so far within minutes. The `lookups` job then asks the APIs for what is still missing, and publishes again. Answers are cached in the `raw-data` release, so each run continues where the last one stopped. A run ends at the daily API limit or after about five hours. 서울 comes first, then the biggest 단지.

## Estimated coordinates

Building numbers in Korea follow the distance along the road: two numbers are 20 m. A 단지 without a known point is placed between the known buildings on both sides of it on its road, or at a neighbour at most two numbers away. It is left empty if there is no such neighbour. The complex then has `approx: true`.

Compared with the points of the Seoul list, the median error is 45 m for 단지 with 50-149 세대, 55 m for 150-299 and 110 m for 300 or more, where the site itself is large. 90% are within 126, 135 and 263 m. Below 50 세대, the size that most often needs an estimate, the list has too few 단지 to tell (12). A school is given to an estimated point only if the 통학구역 is the same 100 m around it.

The 도로명주소 coordinate file and API would be exact, but they are only for businesses. If the file ever becomes available, `python -m buildings locate FILE...` keeps only the coordinates of our 단지 in `buildings/address-points.jsonl.gz`. Commit that file, never the source file.

## Fields added to a complex

- `parking`: `{"total", "above", "below", "units", "source"}`. `above`, `below` and `units` can be null.
- `approx`: `true` if the coordinate is estimated, else absent.
- `school`: `{"names", "basis"}`. More than one name means a 공동통학구역. The zone is found from the 단지's coordinate, so confirm the school with the 교육지원청 before relying on it.
- `lat`, `lng`: WGS84.
- `supply`: 공급면적 in ㎡ in the order of `areas`, null where unknown, absent when none is known. It is our own sum: 전용면적 plus the shared parts named 계단, 복도, 승강기, 벽체 and similar. 주차장, 기계실, 관리사무소 and similar rooms are left out. It is dropped when 전용률 falls outside 60-88%.
- Anything unknown stays `null`. A parking count of 0 is treated as unknown, and so is one below 0.1 or above 5 per household, because the Seoul list contains placeholders such as 1 space for 834 households.

## Matching

- Seoul list to 단지: road address, then 동 and name, then 동, build year and exact 세대수 if only one fits. A row for a separate 임대 block or for a rebuilt site is not attached.
- K-apt to 단지 in 경기 and 인천: 동 and name. A name inside the other name counts if the numbers agree and only one 단지 fits.
- 실거래가 to 단지: same 지번 plus name or build year, then same 동 and name. If two fit, neither is used.
- 화성 and parts of 인천 got new 시군구 codes in 2026. `buildings/regions.py` treats old and new codes as one place, and the 동 name tells them apart.
- 오피스텔 have no public 단지 list. Their records come from the deals: one per lot, with the 주차 total of the whole lot from 건축물대장 and no household count.
- 아파트 with deals that the 단지 식별정보 file does not have, mostly new 단지, also get a record from the deals.
- 연립 and 다세대 are not covered.
- Some records cover several joined 단지. `parking.units` is then the household count of the whole group, so spaces per household stay correct.

## Known limits

- Coordinates taken from the shop file are the median of shops registered at the 단지's own address. Compared with the Seoul list, half are within 52 m and 90% within 174 m, so treat them as approximate.
- 공급면적 stays empty where the register mixes shared area into the private area (for example 은마, "아파트(일부공유면적포함)") or where the result falls outside a 전용률 of 60-88%.

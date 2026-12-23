# 단지 정보: 주차, coordinates, 배정 초등학교, 공급면적

`python3 -m buildings collect` writes `raw/buildings.jsonl.gz`, one record per 단지 in 서울, 경기 and 인천.
`python3 -m buildings enrich` copies it into `site/data/complexes/**/*.json` and fills `center` in `regions.json`. Run it right after the 실거래가 build. It needs only the standard library.

## Sources

| Data | Source | Key |
|---|---|---|
| 단지 list, 지번, 도로명주소, 세대수, 사용승인일 | [한국부동산원 단지 식별정보](https://www.data.go.kr/data/15106861/fileData.do) | No |
| 주차, coordinates (서울) | [서울시 공동주택 아파트 정보](https://data.seoul.go.kr/dataList/OA-15818/S/1/datasetView.do) | No |
| Coordinates of other 단지 | [소상공인시장진흥공단 상가(상권)정보](https://www.data.go.kr/data/15083033/fileData.do): the point of a shop on the same lot or road address | No |
| Better coordinates of 단지 with a deal | [주소별 좌표정보 API](https://www.data.go.kr/data/15056663/openapi.do): the entrance of the road address in the deal | `JUSO_COORD_KEY` |
| 통학구역 | [초등학교통학구역](https://www.data.go.kr/data/15159265/fileData.do) and [학교학구도연계정보](https://www.data.go.kr/data/15021158/standard.do) | No |
| 주차 with 지상/지하 | K-apt [단지 목록](https://www.data.go.kr/data/15057332/openapi.do) and [기본 정보](https://www.data.go.kr/data/15058453/openapi.do) APIs | `DATA_GO_KR_KEY` |
| 주차 of other 아파트, 공급면적 | [건축물대장 API](https://www.data.go.kr/data/15134735/openapi.do) | `DATA_GO_KR_KEY` |

K-apt's own Excel file is not used, because the site refuses automated downloads. K-apt answers with error 04 when it is called too fast, so it gets two calls at a time.

## The workflow

"Collect 단지 정보" runs every day at 00:23 in Korea. The `files` job publishes the public files and all answers so far within minutes. The `lookups` job then asks the APIs for what is still missing, and publishes again. Answers are cached in the `raw-data` release, so each run continues where the last one stopped. A run ends at the daily API limit or after about five hours. 서울 comes first, then the biggest 단지.

## Adding the address coordinates file

The 도로명주소 [위치정보요약DB](https://www.data.go.kr/data/15050410/fileData.do) would locate nearly every 단지. It is only needed if the 좌표정보 API is not enough.

The file is given out after an application on juso.go.kr, so do not add it to this public repo or its releases. Only the coordinates of our 단지 are published.

1. Get the full file (전체분) for 서울, 경기 and 인천, zip or txt. The monthly changes (변동분) are not needed.
2. On a private machine, with `buildings.jsonl.gz` from the raw-data release in `raw/`, run `python -m buildings locate FILE...`. It needs `buildings/requirements.txt`.
3. Commit the small `buildings/address-points.jsonl.gz` it writes. The next run uses it.

The reader follows the layout PDF of 2024-03-31 and is not yet tested with a real file. If the layout differs, it stops with a message that names the file.

## Fields added to a complex

- `parking`: `{"total", "above", "below", "units", "source"}`. `above`, `below` and `units` can be null.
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

# 단지 정보: 주차, coordinates, 배정 초등학교

`python3 -m buildings collect` writes `raw/buildings-11.jsonl.gz`, one record per 단지 in 서울.
`python3 -m buildings enrich` copies it into `site/data/complexes/*.json` and fills `center` in `regions.json`. Run it right after the 실거래가 build. It needs only the standard library.

## Sources

| Data | Source | Key |
|---|---|---|
| 단지 list, 지번, 도로명주소, 세대수, 사용승인일 | [한국부동산원 단지 식별정보](https://www.data.go.kr/data/15106861/fileData.do) | No |
| 주차, coordinates (서울) | [서울시 공동주택 아파트 정보](https://data.seoul.go.kr/dataList/OA-15818/S/1/datasetView.do) | No |
| 통학구역 | [초등학교통학구역](https://www.data.go.kr/data/15159265/fileData.do) and [학교학구도연계정보](https://www.data.go.kr/data/15021158/standard.do) | No |
| 주차 지상/지하 split and gaps | [K-apt 기본 정보 API](https://www.data.go.kr/data/15058453/openapi.do) | `DATA_GO_KR_KEY` |
| 주차 of small 아파트 | [건축물대장 API](https://www.data.go.kr/data/15134735/openapi.do) | `DATA_GO_KR_KEY` |

Without the key the first three still run. Lookups are cached in the `raw-data` release, and each run continues where the last one stopped. K-apt answers with error 04 when it is called too fast, so it gets two calls at a time. K-apt's own Excel file is not used, because the site refuses automated downloads.

## Fields added to a complex

- `parking`: `{"total", "above", "below", "units", "source"}`. `above`, `below` and `units` can be null.
- `school`: `{"names", "basis"}`. More than one name means a 공동통학구역. The zone is found from the 단지's coordinate, so confirm the school with the 교육지원청 before relying on it.
- `lat`, `lng`: WGS84.
- Anything unknown stays `null`. A parking count of 0 is treated as unknown, and so is one below 0.1 or above 5 per household, because the Seoul list contains placeholders such as 1 space for 834 households.

## Matching

- Seoul list to 단지: road address, then 동 and name, then 동, build year and exact 세대수 if only one fits. A row for a separate 임대 block or for a rebuilt site is not attached.
- 실거래가 to 단지: same 지번 plus name or build year, then same 동 and name. If two fit, neither is used.
- Some records cover several joined 단지. `parking.units` is then the household count of the whole group, so spaces per household stay correct.

## Gaps

- Coordinates, and so schools, are missing for most 아파트 under 150 세대. The 도로명주소 위치정보요약DB would fill them.
- 공급면적 (평형) is not collected yet. It has to be added up unit by unit from the 건축물대장.
- 경기, 인천, 오피스텔 and 빌라 are later phases.

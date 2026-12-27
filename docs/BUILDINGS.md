# 단지 정보: 주차, coordinates, 배정 초등학교, 공급면적

`python3 -m buildings collect` writes `raw/buildings.jsonl.gz`, one record per 단지 in 서울, 경기 and 인천.
`python3 -m buildings enrich` copies it into `site/data/complexes/**/*.json` and fills `center` in `regions.json`. Run it right after the 실거래가 build. It needs only the standard library.

## Sources

| Data | Source | Key |
|---|---|---|
| 단지 list, 지번, 도로명주소, 세대수, 사용승인일 | [한국부동산원 단지 식별정보](https://www.data.go.kr/data/15106861/fileData.do) | No |
| 주차, coordinates (서울) | [서울시 공동주택 아파트 정보](https://data.seoul.go.kr/dataList/OA-15818/S/1/datasetView.do) | No |
| Coordinates of other 단지, by road address | [행정안전부 어린이놀이시설](https://www.data.go.kr/data/15124519/openapi.do) in 주택단지 and [한국환경공단 전기차 충전소](https://www.data.go.kr/data/15076352/openapi.do) (공공누리 type 1: name 한국환경공단 and 행정안전부) | `DATA_GO_KR_KEY` |
| Coordinates of other 단지 | [소상공인시장진흥공단 상가(상권)정보](https://www.data.go.kr/data/15083033/fileData.do): the point of a shop on the same lot or road address | No |
| 통학구역 | [초등학교통학구역](https://www.data.go.kr/data/15159265/fileData.do) and [학교학구도연계정보](https://www.data.go.kr/data/15021158/standard.do) | No |
| 주차 with 지상/지하 | K-apt [단지 목록](https://www.data.go.kr/data/15057332/openapi.do) and [기본 정보](https://www.data.go.kr/data/15058453/openapi.do) APIs | `DATA_GO_KR_KEY` |
| 주차 of other 아파트, 공급면적 | [건축물대장 API](https://www.data.go.kr/data/15134735/openapi.do) | `DATA_GO_KR_KEY` |

K-apt's own Excel file is not used, because the site refuses automated downloads. K-apt answers with error 04 when it is called too fast (seen with eight calls at a time), so it gets four.

## The workflow

"Collect 단지 정보" runs every day at 00:23 in Korea. The `files` job publishes the public files and all answers so far within minutes. The `lookups` job then asks the APIs for what is still missing, and publishes again. Answers are cached in the `raw-data` release, so each run continues where the last one stopped. A run ends at the daily API limit or after about five hours. 서울 comes first, then the biggest 단지.

## No estimates

The page is used to decide on buying a home, so a missing value stays empty. The building shapes come first, because the Seoul list has wrong points for some 단지 (잠실엘스 is 641 m off, 도림청구 19 km). A shop point more than 500 m from a point of the list replaces it. A coordinate is either from an official source (`point: "official"`) or the registered point of a shop at the 단지's own address (`point: "shop"`).

Some small 단지 stand on several lots, and the building file has only one of them. Such a 단지 gets the middle of the buildings with its name, if they share its main lot number, were approved within a year of its 건축년도 and are within 100 m of each other. A 단지 with the same road address as another one in its 동 gets that one's point.

The [GIS건물통합정보](https://www.data.go.kr/data/15083092/fileData.do) of 국토교통부 has the official shape of every building with its lot number (공공누리 type 1: name the source). V-World gives it out after a free personal login:

1. Log in at [V-World](https://www.vworld.kr/dtmk/dtmk_ntads_s002.do?svcCde=NA&dsId=18) and download the SHP zip of 서울, 경기 and 인천. Keep the file names (`AL_..D010_...zip`).
2. Add them to the [raw-data release](https://github.com/MisterNunm/kr-realestate/releases/edit/raw-data).
3. Start "Collect 단지 정보" under Actions, or wait for the next night. Each 단지 then gets the centre of its homes as an official point.

Tested with the files of 2026-12-09. Against the points known before, half of the centres are within 4 to 24 m in 서울. The file still has the old lot numbers for some new 단지, which then keep a shop point or stay empty.

The 도로명주소 coordinate file and API would be exact, but they are only for businesses. If the file ever becomes available, `python -m buildings locate FILE...` keeps only the coordinates of our 단지 in `buildings/address-points.jsonl.gz`. Commit that file, never the source file.

## Fields added to a complex

- `parking`: `{"total", "above", "below", "units", "source"}`. `above`, `below` and `units` can be null.
- `units`: `{"total", "source", "date"}`, 세대수 as the source states it. Absent if unknown. `other` holds the count of the Seoul list if it differs by more than 5%, because one of them then covers joined 단지 or 임대 blocks as well.
- `point`: `official`, `shop` or `facility` (a 놀이시설 or 충전소 at the 단지's road address, only where nothing else locates it), where `lat` and `lng` come from. Absent without a coordinate.
- `school`: `{"names", "basis"}`. More than one name means a 공동통학구역. Every residential building of the 단지's lot is tested against the zones. When they are in different zones, `names` has all the schools, `split` is `true`, and `by` lists `{"names", "count", "buildings"}` per zone, with the 동 names of the official building file and the number of buildings. The building file lacks many 단지 built since about 2010. Those are tested at their one coordinate, and `near` lists the schools of other zones that begin within 200 m of it (50 m under 300 세대). Buildings on a second lot can be missed, so confirm the school with the 교육지원청 before relying on it.
- `lat`, `lng`: WGS84.
- `supply`: 공급면적 in ㎡ in the order of `areas`, null where unknown, absent when none is known. It is our own sum: 전용면적 plus the shared parts named 계단, 복도, 승강기, 벽체 and similar. 주차장, 기계실, 관리사무소 and similar rooms are left out. It is dropped when 전용률 falls outside 60-88%.
- Anything unknown stays `null`. A parking count of 0 is treated as unknown, and so is one below 0.1 or above 5 per household, because the Seoul list contains placeholders such as 1 space for 834 households. When a 1990s `표제부` repeats the exact same site parking count on every residential building row so the sum exceeds 5 per household, that single value is used as the site total.

## Matching

- Seoul list to 단지: road address, then 동 and name, then 동, build year and exact 세대수 if only one fits. A row for a separate 임대 block or for a rebuilt site is not attached.
- K-apt to 단지 in 경기 and 인천: 동 and name. A name inside the other name counts if the numbers agree and only one 단지 fits.
- K-apt basic info (`kapt-base`) supplies `kaptdaCnt` when a 단지 has no 세대수 or shares a lot with another 아파트, and updates `parking.units` so spaces per household reflect the K-apt scope.
- 실거래가 to 단지: same 지번 plus name or build year, then same 동 and name. On shared lots with multiple candidates, a unique substring match against the primary name or a unique parenthesized builder/block token breaks the tie; otherwise neither is used.
- 화성 and parts of 인천 got new 시군구 codes in 2026. `buildings/regions.py` treats old and new codes as one place, the 동 name tells them apart, and `deals.update_bjd` updates pre-2026 `bjd` codes from 2025-2026 trade deals and K-apt list codes before calling 건축물대장.
- 아파트 with deals that the 단지 식별정보 file does not have, mostly new 단지, also get a record from the deals.
- 연립, 다세대 and 오피스텔 are not covered.
- Some records cover several joined 단지. `parking.units` is then the household count of the whole group, so spaces per household stay correct. Co-located 아파트 records on one lot share a single peer's combined K-apt/Seoul parking (when its unit count matches their sum) or share 건축물대장 parking (when `hhldCnt` matches their sum).

## Known limits

- 놀이시설 and 충전소 points, compared with the Seoul list (9,597 단지): half within 28 m, 90% within 87 m, 59 over 500 m. A road address whose places lie more than 150 m apart is dropped.
- A shop can stand at the edge of a large 단지. Compared with the Seoul list, half of the shop points are within 52 m and 90% within 174 m. On 5,583 단지 with an official point, the shop point gave the same school in 99.2% of cases under 300 세대 and in 97.6% above.
- 공급면적 stays empty where the register mixes shared area into the private area (for example 은마, "아파트(일부공유면적포함)") or where the result falls outside a 전용률 of 60-88%.

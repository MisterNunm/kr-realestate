# 주차, school, commute and road data sources

Checked 2026-12-23. Feeds "Plan 수도권 부동산 web page build".

How far this was checked: I read each source's public documentation page (some were cached copies from Oct-Dec 2026). I made no live API calls and opened no data files, because this workspace cannot reach the Korean hosts. "Confirmed" means the page says so. "Inferred" means it still needs a test with real data.

## Summary

| Need | Best source | Verdict |
|---|---|---|
| 아파트 주차, 세대수 | K-apt file + API | Ready. Larger 단지 only |
| 주차 for the rest (오피스텔, 빌라, small 아파트) | 건축물대장 | Usable, coverage needs testing |
| 평형 | 전용면적 from 실거래가, plus 건축물대장 | Usable. 공급면적 must be calculated |
| 배정 초등학교 | 초등학교통학구역 SHP + 학교 link table | Ready, nationwide |
| Metro and train | 국가철도공단 timetable API, 서울교통공사 files | Usable, line coverage needs testing |
| Bus | KTDB GTFS, or TAGO/city APIs | Blocked on permission (KTDB) or on Seoul coverage (APIs) |
| Driving | 표준노드링크 + average taxi speeds | Usable, needs our own calculation |
| Coordinates | 도로명주소 위치정보요약DB | Needs an application by the repo owner |

## 1. 단지 list, 평형, 주차

| Source | Confirmed | Access and licence |
|---|---|---|
| [공동주택 단지 기본 정보 file](https://www.data.go.kr/data/15073271/fileData.do) | 18,403 rows nationwide. 단지코드, 법정동주소, 도로명주소, 세대수, 총/지상/지하 주차대수. XLSX | Free, no usage restriction. File dated 2024-09-13 |
| [공동주택 단지 목록 API](https://www.data.go.kr/data/15057332/openapi.do) | Current list of K-apt 단지 by region | 5,000 calls on a development account, auto-approved, no usage restriction |
| [공동주택 기본 정보 API](https://www.data.go.kr/data/15058453/openapi.do?format=md) | 세대수 by 전용면적 band, 지상/지하 주차, nearest subway, bus stop distance. JSON | 5,000 calls on a development account, auto-approved, no usage restriction |
| [건축물대장 API](https://www.data.go.kr/data/15134735/openapi.do) | 표제부, 총괄표제부, 전유공용면적 and others, looked up by 법정동 code + 번지. Updated monthly | 10,000 calls on a development account, auto-approved, no usage restriction |
| [건축물대장 총괄표제부 file](https://www.data.go.kr/data/15044719/fileData.do) | 608,043 rows. 총주차수 plus 옥내/옥외 x 자주식/기계식 counts. XLSX, downloaded from hub.go.kr | Free, no usage restriction |

Coverage:
- 아파트: K-apt is built around 의무관리대상, [defined as](https://www.index.go.kr/unify/idx-info.do?idxCd=1233) 300+ 세대, or 150+ with an elevator, central heating or 주상복합 use. Smaller 아파트 may be missing.
- 오피스텔 and 빌라: use 건축물대장. Inferred: 총괄표제부 mostly covers sites with several buildings, so single-building 빌라 and 오피스텔 need 표제부.
- Not known: what share of 빌라 and 오피스텔 has a parking count filled in. Test one 구 before promising this.
- A blank or 0 must show as "정보 없음" unless the register clearly says 0.

평형:
- 실거래가 gives exact 전용면적, so every traded size is covered.
- 공급면적 (the basis for "34평") is not a field I found. Inferred: 전용 + 주거공용 from 전유공용면적 gives it. Until then show 전용 ㎡, not a guessed 평형.

## 2. 배정 초등학교

| Source | Confirmed | Access and licence |
|---|---|---|
| [초등학교통학구역](https://www.data.go.kr/data/15159265/fileData.do?format=md) | Boundary SHP, all 17 시도 교육청, zone names and codes, updated half-yearly, modified 2026-09-30 | Free, no usage restriction |
| [학교-학구도 연계정보](https://www.data.go.kr/data/15021158/standard.do?recommendDataYn=Y) | 학교ID to 학구ID link table. CSV, JSON, API | Free. Licence not visible on the page |
| [초중등학교 위치](https://www.data.go.kr/data/15021148/standard.do) | School names, addresses, coordinates | Licence not visible on the page |
| [초등학교통학구역 표준데이터](https://www.data.go.kr/data/15021149/standard.do?recommendDataYn=Y) | Zone attributes, including a 학구분류 code | Licence not visible on the page |

- Method: put each 단지 point inside a zone polygon, then follow 학구ID to the school. Inferred: the SHP code equals 학구ID.
- Some zones are 공동통학구역 with more than one school. Show all of them.
- Label it "통학구역 기준" with the data date. A new 단지 may not be reflected yet.

## 3. Public transport

| Source | Confirmed | Problem |
|---|---|---|
| [KTDB GTFS](https://www.ktdb.go.kr/www/selectPbldataChargerWebList.do?key=12) | One nationwide weekday timetable: city and village bus, urban rail, rail, airport bus, stops, transfers. [March 2025 basis was revised 2026-10-26](https://www.ktdb.go.kr/www/selectBbsNttList.do;jsessionid=0C4593C0D74B808C7B483639C7894FAE?bbsNo=2&key=45). Free, [individuals may apply](https://www.ktdb.go.kr/www/contents.do?key=203) | [Terms](https://www.ktdb.go.kr/www/contents.do?key=153) forbid copying, altering or passing on the data without prior consent. KTDB calls it a pilot dataset |
| [TAGO 버스노선정보](https://www.data.go.kr/data/15098529/openapi.do?format=md) | Stops with coordinates, first/last bus, headway for weekday, Saturday, Sunday. No usage restriction | No stop-to-stop times. Not confirmed that Seoul is included |
| [서울시 버스 노선](https://data.seoul.go.kr/dataList/OA-1095/S/1/datasetView.do) | Routes, first/last bus, stops-by-route files. No usage restriction | Page says new API keys cannot be issued since the 2025-09-26 data centre fire. Headway not confirmed |
| [인천 버스노선](https://www.data.go.kr/catalog/15058487/openapi.json) | Routes, stops in order, first/last bus | Attribution required. Headway not confirmed |
| [국가철도공단 열차별 운행시각표](https://www.data.go.kr/data/15041665/openapi.do) | Departures and arrivals per train, weekday/Saturday/holiday. Auto-approved, no usage restriction | Page does not list which lines are covered |
| [서울교통공사 역간거리](https://data.seoul.go.kr/dataList/OA-12034/S/1/datasetView.do) | Minutes and km between stations, 1-8호선. No usage restriction | 1-8호선 only, as of 2024-03 |
| [서울교통공사 환승 소요시간](https://www.data.go.kr/data/15044419/fileData.do) | 145 transfer stations, metres and seconds. No usage restriction | 1-8호선 only, walking at 1.2 m/s with no crowding |

경기 버스: I did not confirm a 경기-specific headway source. TAGO is the candidate.

[ODsay](https://lab.odsay.com/doc/totalPolicy) is not suitable: 30 free calls a day, and storing results needs consent.

### Any-to-any on a static page

1. A scheduled GitHub job prepares compact files. The browser does the final calculation, so no server or public key is needed.
2. Rail: precompute a station-to-station time table. As an illustration, 700 stations is 490,000 pairs, or about 0.5 MB at one byte each. Any 단지 to any destination is then walk + rail + walk.
3. Bus + rail: precompute door-to-door times from every 단지 to 삼성역, 강남역 and 종각역. This is one column per destination.
4. Full any-to-any with bus: [minotor](https://unpkg.com/minotor@11.5.0/README.md) is a transit router that runs in the browser from a prepared GTFS file. Its authors report about 20 MB a day (5 MB compressed) for Switzerland. 수도권 size is untested, and its licence must be checked.

Recommendation: build 2 first. Ask KTDB for written consent, then add 3 and 4. Without consent, bus times would be estimates from headway and distance and must be labelled "추정".

## 4. Roads and driving

| Source | Confirmed | Access and licence |
|---|---|---|
| [표준노드링크](https://www.data.go.kr/data/15025526/fileData.do) | National road network, SHP, from its.go.kr | Free, no usage restriction |
| [노드링크별 평균택시속도](https://www.data.go.kr/data/15069020/fileData.do?format=md) | Nationwide average taxi speed per road link, including by time of day. CSV, annual, 2026-06-04 | Free, no usage restriction |
| [Kakao 자동차 길찾기](https://developers.kakao.com/docs/ko/getting-started/quota) | 10,000 calls a day, 1,000 for multi-destination | Needs a key, so not callable safely from a public page. Rules on storing results not confirmed |
| [OpenStreetMap](https://osmfoundation.org/wiki/Licence_and_Legal_FAQ) | Fallback road network | Attribution, and share-alike on derived databases |

- Recommendation: join the first two and precompute peak and off-peak driving times to the three destinations. Inferred: they share link IDs, as the title suggests.
- Nearest main road and 고속도로 entry can be measured from the same network, if road class is a field. Not confirmed.
- These are typical times, not live traffic.

## 5. Matching to 실거래가

| Data | Join key | Confidence |
|---|---|---|
| 아파트 매매 | 시군구 + 법정동 + 지번. `aptSeq` groups the same 단지 | Fields seen in [a developer's write-up](https://velog.io/@darinlee/%ED%8C%8C%EC%9D%B4%EC%8D%AC-%EB%B6%80%EB%8F%99%EC%82%B0-%EC%95%84%ED%8C%8C%ED%8A%B8-%EB%A7%A4%EB%A7%A4-%EC%8B%A4%EA%B1%B0%EB%9E%98%EA%B0%80-API-%ED%99%9C%EC%9A%A9) |
| 아파트 전월세 | 시군구 + 법정동 + 지번 + name | [Early 2025 field list](https://datadoctorblog.com/2025/03/17/Py-Crawling-API-gov-APT-Rent/) has no `aptSeq` or road name |
| 연립다세대 | 시군구 + 법정동 + 지번 | `jibun` present for [매매](https://datadoctorblog.com/2025/03/17/Py-Crawling-API-gov-MUH-Trade/) and [전월세](https://datadoctorblog.com/2025/03/18/Py-Crawling-API-gov-MUH-Rent/) |
| 오피스텔 | Expected to be the same | 지번 field not confirmed |

- 실거래가 to 건축물대장: direct, since both use 법정동 + 지번.
- 실거래가 to K-apt: no shared ID found. Match on 지번 address, then check name, 사용승인 year and 세대수.
- Bridge table: [한국부동산원 단지 식별정보](https://www.data.go.kr/data/15106861/fileData.do?recommendDataYn=Y), 44,628 rows, no usage restriction. It has the 19-digit parcel number, road address and three name variants for 아파트, 연립, 다세대. [Past names](https://www.data.go.kr/data/15106867/fileData.do) help with 10 years of history.
- Expect misses where a 단지 covers several parcels, was renamed or was rebuilt. Publish the match rate, and keep unmatched trades visible.

Coordinates:
- [위치정보요약DB](https://www.data.go.kr/data/15050410/fileData.do) has entrance coordinates per road address, attribution only. It needs identity verification and approval.
- [V-World geocoder](https://www.data.go.kr/data/15101106/openapi.do) allows 40,000 a day but says results may not be stored, so it does not fit a prebuilt site.

## 6. What the repo owner needs to do

1. On data.go.kr, press 활용신청 for these APIs (all auto-approved): 15057332, 15058453, 15134735, 15098529, 15041665.
2. Apply for 위치정보요약DB at juso.go.kr.
3. Ask KTDB (listed GTFS contact 044-211-3050) for consent to publish travel times calculated from the GTFS, and separately to publish a converted timetable file.

Files without an API can be downloaded by a job or by hand. Whether GitHub's servers can reach these Korean sites is untested.

## 7. First tests for the build

1. One 구 (for example 강남구): match rate from 실거래가 to K-apt and 건축물대장, and share with parking filled in, by 아파트, 오피스텔, 빌라.
2. TAGO city list: is Seoul there?
3. 국가철도공단 API: which 수도권 lines are covered, including 9호선, 신분당선 and GTX?
4. SHP code against 학구ID.
5. Taxi speed link IDs against 표준노드링크.

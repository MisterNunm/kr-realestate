# 한국 부동산 워치 - build plan

Drafted 2026-12-23. Figures marked **(est.)** are estimates. Everything else links to its source.

## 1. Verdict

- HTML works, as a static site on GitHub Pages. One single HTML file does not.
- All three phases come to about 13 million deals (est.), about 370 MB as compact JSON or 80 MB gzipped (est.). Pages allows [1 GB per site](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits).
- The page never loads it all. It loads a small summary first, then one 시군구 and year at a time.
- The repo is public, which GitHub Pages needs on the Free plan.

## 2. Data size

Window: contracts from 2017-01 to 2026-12.

| Phase | Scope | 매매 rows (est.) | 전세/월세 rows (est.) | JSON (est.) | Gzipped (est.) |
|---|---|---|---|---|---|
| 1 | 서울 아파트 | 0.6M | 2.1M | 80 MB | 17 MB |
| 2 | 경기/인천 아파트 | 1.75M | 3.5M | 150 MB | 32 MB |
| 3 | 수도권 오피스텔, 빌라 (연립다세대) | 1.45M | 3.5M | 140 MB | 30 MB |
| Total | | 3.8M | 9.1M | 370 MB | 80 MB |

Real figures behind the estimates:

- 서울 아파트 전월세: 153,178 (2018), 162,129 (2019), 180,925 (2020), 203,566 (2021), 233,544 (2022), 249,046 (2023, Jan-Nov) - [이데일리](https://edaily.co.kr/News/Read?mediaCodeNo=257&newsId=01521926635843112). The article does not say if 2018-2022 are full years.
- 서울 아파트 매매: 93,784 (2020), 49,751 (2021), 15,384 (2022) - [디지털타임스](http://www.dt.co.kr/contents.html?article_no=2023061202109963046008). 33,659 (2023), 52,559 (2024) - [스포츠경향](https://sports.khan.co.kr/article/202502140747003).
- 아파트 매매, Jan-Oct 2026: 서울 54,642, 경기 135,246, 인천 24,379 - [아주경제](https://www.ajunews.com/view/20261103112306719).
- 서울+경기 전월세, 2025: 아파트 646,258, 연립다세대 198,835, 오피스텔 179,283 - [르데스크](https://www.ledesk.co.kr/view.php?uid=15324).
- 서울 연립다세대 매매, 2025: 33,458 - [ACROFAN](https://kr.acrofan.com/detail.php?number=423839).

How the gaps were filled (assumptions):

- Missing years are interpolated from neighbouring years. 2017-2019 서울 아파트 매매 assumes 55% of [all 서울 home sales](https://mods.go.kr/boardDownload.es?bid=11918&list_no=388839&seq=1).
- 인천 전월세 is assumed to be 15-20% of 경기 or 서울+경기, because no count was found.
- 연립다세대 and 오피스텔 매매 outside 서울 are the weakest numbers. Treat phase 3 as +/- 40%.
- Bytes per row (매매 23, 전월세 31, gzipped 5 and 7) were measured on synthetic rows in the format of section 6, not on real API data. The phase 1 collector replaces them with real sizes.

Even at double these estimates the site stays under 1 GB.

## 3. Hosting: GitHub Pages

The site is served by GitHub Pages from this public repo.

| Limit | [Value](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) | This site |
|---|---|---|
| Site size | 1 GB | About 370 MB (est.) |
| Transfer | 100 GB a month, soft limit | Ample for personal use |
| Deploy time | 10 minutes | To be measured on the first deploy |

- **Who builds.** GitHub Actions collects, builds and deploys. Standard runners are [free for public repos](https://docs.github.com/en/get-started/learning-about-github/githubs-plans).
- **Site data stays out of git.** Actions deploys the built site as a Pages artifact.
- **Keys.** The data.go.kr key lives only in the GitHub secret `DATA_GO_KR_KEY`. Workflows never print it, and the page never contains it.
- **Everything is public.** Code, plan, workflow logs, raw data in Releases and the site can be seen by anyone.

## 4. APIs to apply for on data.go.kr

One key covers them all, but each API needs its own 활용신청.

| Phase | API | Page |
|---|---|---|
| 1 | 국토교통부_아파트 매매 실거래가 상세 자료 | [15126468](https://www.data.go.kr/data/15126468/openapi.do) |
| 1 | 국토교통부_아파트 전월세 실거래가 자료 | [15126474](https://www.data.go.kr/data/15126474/openapi.do) |
| 3 | 국토교통부_오피스텔 매매 실거래가 자료 | [15126464](https://www.data.go.kr/data/15126464/openapi.do) |
| 3 | 국토교통부_오피스텔 전월세 실거래가 자료 | [15126475](https://www.data.go.kr/data/15126475/openapi.do) |
| 3 | 국토교통부_연립다세대 매매 실거래가 자료 | [15126467](https://www.data.go.kr/data/15126467/openapi.do) |
| 3 | 국토교통부_연립다세대 전월세 실거래가 자료 | [15126473](https://www.data.go.kr/data/15126473/openapi.do) |

- Phase 2 uses the phase 1 APIs.
- The pages list automatic approval and 10,000 calls a day for a development account. The pages read for 15126468 and 15126473 did not state either, so check those two when applying.
- One call covers one 시군구 and one contract month. Phase 1 needs at least 25 x 120 = 3,000 calls per API, plus extra pages, so the backfill should fit in a day or two.
- The key goes only in the GitHub Actions secret `DATA_GO_KR_KEY`.
- 단독/다가구 and 분양권 are out of scope, because the goal lists 아파트, 오피스텔 and 빌라.

For 주차, 평형 and 교통, also used from phase 1:

| API | Page |
|---|---|
| 공동주택 단지 목록 | [15057332](https://www.data.go.kr/data/15057332/openapi.do) |
| 공동주택 기본 정보 | [15058453](https://www.data.go.kr/data/15058453/openapi.do) |
| 건축물대장 | [15134735](https://www.data.go.kr/data/15134735/openapi.do) |
| TAGO 버스노선정보 | [15098529](https://www.data.go.kr/data/15098529/openapi.do) |
| 국가철도공단 열차별 운행시각표 | [15041665](https://www.data.go.kr/data/15041665/openapi.do) |

Outside data.go.kr:

- 위치정보요약DB at juso.go.kr, for building coordinates. It needs identity verification and approval.
- KTDB consent, for bus times (section 7, commute).

## 5. Architecture

```
data.go.kr APIs
   | GitHub Actions, scheduled, key from secret
   v
raw monthly files (gzip) -> GitHub Release "raw-data"
   | build step: clean, group, index
   v
static JSON + HTML -> GitHub Pages
   | browser loads only what is on screen
   v
map, list, filters, 단지 detail
```

- **Raw data in Releases, not in git.** Daily commits of data would bloat the repo. Releases have [no total size limit, under 2 GiB per file](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).
- **Refresh.** Daily: the latest 3 contract months, to catch late reports and cancellations. Monthly: the latest 12.
- **Front end.** Plain HTML, CSS and JavaScript modules with no framework. Leaflet with OpenStreetMap tiles, so no map key is needed.
- **Design.** Korean text, IBM Plex Mono, green as the primary colour, hyphens and no em-dashes. IBM Plex Mono has no Hangul, so Korean falls back to IBM Plex Sans KR.
- **Missing data** shows as "정보 없음". Nothing is guessed.

## 6. Shared data contract

Parallel work depends on this. The build fails if the site passes 900 MB. Change it only through a pull request that updates this section.

| File | Content |
|---|---|
| `data/regions.json` | 시군구 code, name, 시도, centre, old codes merged into it |
| `data/complexes/{시군구}.json` | One record per building: `id`, `type`, `name`, `dong`, `jibun`, `lat`, `lng`, `built`, `areas[]`, then nullable `parking`, `school`, `commute`, `road` |
| `data/summary/{type}.json` | One row per building and area: latest and 12-month median 매매, 전세, 월세, deal count. Drives the filters |
| `data/deals/{type}/{trade or rent}/{시군구}/{year}.json` | Deals in columns: building index, area index, day of year, floor, price or deposit and rent, flags |
| `data/commute/rail.json` | Station list and station-to-station minutes, for any-to-any |
| `data/meta.json` | Build time, coverage and row counts per 시군구 |

- `areas[]` holds 전용면적 in square metres. 공급면적 and 평형 are added only where they can be calculated from 건축물대장.
- `school` is a list, because a 공동통학구역 has more than one school.
- `parking` holds total, 지상, 지하, 세대수 and the source. Blank or 0 in the source is stored as null unless the register clearly says 0.
- `type` is `apt`, `offi` or `villa`. Money is in 만원 and area in square metres, as I expect the API to return them. The smoke test confirms this.
- Enrichment is written to separate files keyed by `id` and joined at build time, so a missing source never blocks the build.
- Test fixtures live in `tests/fixtures`, are labelled as fake and are never deployed.

## 7. Phases

**Phase 0 - Foundations**
- The owner's items in section 9.
- Smoke test: one Actions run that fetches one 구 and one month from both phase 1 APIs. It confirms the key works, that GitHub's servers can reach data.go.kr, the field names and the largest page size.

**Phase 1 - 서울 아파트, 10 years**
- 매매, 전세 and 월세 for 25 구, map, list, 단지 detail and price history.
- Filters: price band, 거래 유형, area, 구 and 동, and commute time to 삼성역, 강남역 and 종각역.
- 주차 and 배정 초등학교 where a source has them. The page shows 전용면적 until 평형 can be calculated.
- Done when row counts per 구 and month match the API's own totals, and the site is live.

**Building info (thread C), sources in [the research file](research/parking-school-commute-sources.md)**
- 주차 and 세대수: K-apt for larger 아파트, 건축물대장 for small 아파트, 오피스텔 and 빌라.
- 배정 초등학교: place each building inside the 초등학교통학구역 boundaries, then follow the link table to the school. Labelled "통학구역 기준" with the data date.
- Coordinates: 위치정보요약DB. V-World's geocoder does not fit, because its results may not be stored.
- First test, on one 구: match rate from deals to K-apt and 건축물대장, and the share with 주차 filled in, by building type.

**Commute and roads (thread D)**
- Step 1: metro and train times between all stations. Any 단지 to any destination is then walk + rail + walk.
- Step 2: door-to-door times with bus to 삼성역, 강남역 and 종각역. The best source, KTDB's GTFS timetable, forbids reuse without consent, so this waits for it. Without consent, bus times would be calculated from headway and labelled "추정".
- Driving: typical peak and off-peak times from the national road network and average taxi speeds. Not live traffic.
- First tests: which 수도권 lines the train timetable covers, whether TAGO includes 서울 buses, and whether taxi speed data shares link IDs with the road network.

**Phase 2 - 경기/인천 아파트, 10 years**
- Same code with more region codes, plus wider commute and school coverage.

**Phase 3 - 수도권 오피스텔, 빌라**
- Four more APIs. Expect weaker 주차 data and building matching for 빌라.

**Phase 4 - Extras**
No official public API was found for 호가 or resident reviews, so the page links out per 단지 instead of collecting them.

- 호가: a "매물 보기" button next to the latest 실거래가. The page cannot filter or sort by 호가.
- Reviews: "호갱노노 리뷰" and "네이버 후기 검색" buttons.
- First check the link formats, which are untested. Direct links probably need each site's own 단지 ID. The fallback is a search link by 단지 name.
- Optional: market trend charts from the [한국부동산원 API](https://www.data.go.kr/data/15134761/openapi.do), which has statistics and indices, not 호가.
- Later option: live 네이버 cafe and blog search snippets. The API bans storing results and needs a small server to hide its key, so it does not fit a static site alone.
- 호가 inside the page would need a data licence, for example from KB or 직방. No public pricing was found.

Why not collect: 네이버 부동산's terms ban crawling, and a final court ruling went against 다윈중개 for copying its listings. KB's robots.txt blocks bots by default. The terms of 직방, 아실 and 호갱노노 could not be read.

## 8. Work that can run in parallel

| Thread | Builds | Needs first |
|---|---|---|
| A. 실거래가 collector | Smoke test, 서울 아파트 backfill, daily refresh, build and Pages deploy workflow. Later phases 2 and 3 | Secret and phase 1 API approvals for the live run. Pages turned on for the deploy |
| B. Web page | Map, list, filters, charts, design and the 호가 and review link buttons, on labelled fixtures until A delivers | Nothing |
| C. Building info | Coordinates, 주차, 배정 초등학교 | API approvals and 위치정보요약DB. Matching needs A's building list |
| D. Commute and roads | Station-to-station times, frequency, driving times, then bus | API approvals. Per-building times need C's coordinates |

## 9. Open items

For the repo owner:

- [ ] Add the secret `DATA_GO_KR_KEY`.
- [ ] 활용신청 for the APIs in section 4.
- [ ] Apply for 위치정보요약DB at juso.go.kr.
- [ ] Ask KTDB (044-211-3050) for consent to publish travel times calculated from its GTFS, and separately to publish a converted timetable file.
- [ ] Turn on GitHub Pages with GitHub Actions as the source.

For the build:

- [ ] Smoke test: can GitHub's servers reach the Korean sites?
- [ ] Check the 호가 and review link formats.
- [ ] The first tests listed for threads C and D in section 7.

Settled: 호가 and reviews are linked, not collected (phase 4).

## 10. Risks

- **Changed region codes.** On 2026-07-01, 인천 중구, 동구 and 서구 were [replaced by 제물포구, 영종구, 서해구 and 검단구](https://devtalk.kakao.com/t/2026-7-api/150364). 화성 now also reports by 구, such as 동탄구. Ten years of deals need an old-to-new code map, checked against the official code list.
- **Two counting methods.** 한국부동산원 counts by report date and 서울시 by contract date, so [their totals differ](http://www.dt.co.kr/contents.html?article_no=2023061202109963046008). This site uses contract date.
- **Cancelled deals** must be flagged and left out of medians.
- **Building matching.** No shared ID was found between deals and K-apt, so records join on 지번, then name, year and 세대수. Some will be missed. Matches need a logged hit rate, and misses show "정보 없음".
- **Public site.** Anything published is visible to anyone, so only data whose licence allows republishing goes in. The same applies to raw data in Releases. The [아파트 매매 상세](https://www.data.go.kr/data/15126468/openapi.do) API is listed with no usage restrictions.

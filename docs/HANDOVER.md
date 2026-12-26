# Handover note

Written 2026-12-26. State below was checked against GitHub on that date. Anything marked **unverified** could not be checked.

## What this is

한국 부동산 워치: a Korean-language static web page for deciding on a home purchase in 수도권. It shows 실거래가 (매매, 전세, 월세) for 아파트 in 서울, 경기 and 인천, and 오피스텔 in 서울 only, with 세대수, 주차, 배정 초등학교, nearest station and bus stop, commute and driving times, a 가격별 검색 tab by area and price band, and a 예산 검토 tab (loan and tax calculator). 연립다세대 (빌라) was dropped on purpose. Font is IBM Plex Mono, primary colour green. Do not use em-dashes; use hyphens. No estimated values are shown as fact: where no real data exists the page shows 정보 없음, and calculated values (commute, driving) are labelled 추정.

Live page: https://misternunm.github.io/kr-realestate/

## Architecture

There is no server and no database. GitHub Actions collect and build data, GitHub Pages serves static files.

1. Collectors fetch public APIs and files and store raw results as assets of the GitHub Release `raw-data` (about 100 assets, 0.9 GB).
2. `Publish page` downloads the raw assets (`.github/build-page.sh`), builds `site/data/` and deploys `site/` to Pages.
3. The browser loads a small summary per 시도 first, then one 시군구 and year of deals on demand.

| Path | Role |
|---|---|
| `collector/` | 실거래가 collector and `build` step. Format: [DATA.md](DATA.md) |
| `buildings/` | 단지 info: coordinates, 세대수, 주차, 공급면적, 배정 초등학교. See [BUILDINGS.md](BUILDINGS.md) |
| `pipeline/commute/` | Rail, bus, road and driving times. See [COMMUTE.md](COMMUTE.md) |
| `pipeline/areas/` | Builds `site/map/areas.json` (area outlines) |
| `site/` | The page: plain HTML, ES modules in `site/js`, vendored libraries in `site/vendor` |
| `tests/` | Python unit tests and `page.test.mjs`. `node tests/serve.mjs` runs the page on fake data |
| `docs/PLAN.md` | Original plan and data contract (section 6) |

Key page files: `site/js/groups.js` (areas and price bands), `loan.js`, `costs.js`, `didimdol.js`, `budget.js` (예산 검토).

## Hosting

- GitHub Pages, build type Actions, from the public repo `MisterNunm/kr-realestate` (Pages needs a public repo on the Free plan; limit 1 GB per site).
- Branch `main` only is published. Other branches run `Check page data`, which builds without publishing.
- The repo was recreated clean on 2026-12-23 because the old repo's first commit held a personal email. Never push history from the old repo. Keep personal names, emails and personal figures out of commits (the repo is public).
- The only secret is the Actions secret `DATA_GO_KR_KEY` (a data.go.kr key). Never put key values in code, issues or chat.

## Workflows

| Workflow | Schedule | Does |
|---|---|---|
| Collect 실거래가 | daily 03:17 KST | Fetches missing months, re-reads the last 3 months (12 on the 1st). Restarts itself on another runner when one cannot reach data.go.kr |
| Collect 단지 정보 | daily 00:23 KST | Rebuilds 단지 files, then API lookups (K-apt 주차, 건축물대장, 공급면적). Resumes after the daily API limit |
| Collect bus routes | daily 03:10 KST | 인천/경기 routes from TAGO. Only what is new or older than 25 days |
| Build commute data | monthly, 3rd, 02:40 KST | Rail times and road/driving data |
| Publish page | after each collection, and on pushes to `main` touching the page | Builds and deploys |
| Tests, Check page data | on push | Tests and a real-data build check |
| Others (probes, diagnostics, "Check ..." ) | manual | One-off checks, safe to ignore |

Restart a collection: `gh api -X POST repos/MisterNunm/kr-realestate/actions/workflows/collect.yml/dispatches -f ref=main -F 'inputs[type]=apt'`.

## Data and sources

| Data | Source | Notes |
|---|---|---|
| 아파트 매매, 전월세 | 국토교통부 실거래가 APIs on data.go.kr | 2017-01 to now, 서울/경기/인천 |
| 오피스텔 매매, 전월세 | same, 오피스텔 APIs | 서울 only (a decision). The 매매 API is flaky: 1-2% of months fail and are fetched next run |
| 단지 list, 세대수 | 한국부동산원 단지 식별정보 (file, 2026-08-31) | Contains no 오피스텔 세대수 |
| 주차 | K-apt APIs, 건축물대장 API, Seoul 공동주택 list | |
| Coordinates | V-World GIS건물통합정보 (manual download), Seoul list, shop points, 놀이시설 and EV-charger addresses | Must credit 국토교통부 GIS건물통합정보, 한국환경공단, 행정안전부 |
| 배정 초등학교 | 초등학교통학구역 and 학교학구도연계정보 | Tested per 동. `split` or `near` where a 단지 spans zones |
| Rail times | 서울교통공사 timetables (lines 1-9), 국가철도공단 (12 other lines) | 인천2호선 is estimated |
| Buses | 서울 open data, TAGO (인천/경기) | No bus-to-bus transfers |
| Driving | 표준노드링크 and 평균택시속도, road file from a public copy `mapsmithlab/durumap` (checksum pinned) | its.go.kr blocks GitHub. Not live traffic. Never compared with a map app |
| Loan rules, taxes, 디딤돌 | Official pages quoted in the code comments | Several official sites could not be opened; some values come from pages quoting them |
| 호가, resident reviews | Not collected. Buttons link out to Naver searches | See below |

## Is data being updated?

Checked 2026-12-26 from Actions history:

- Collect 실거래가: scheduled runs succeeded on 12-23, 12-24 and 12-25. Latest 2026 raw files written 12-25 22:59-23:09 UTC. 2017-2025 are complete and unchanged since 12-23.
- Collect 단지 정보: scheduled 12-25 succeeded; a run was in progress on 12-26.
- Collect bus routes: succeeded 12-23, 12-24, 12-25.
- Build commute data: **no monthly run yet** (runs came from pushes on 12-23). The first schedule is 2027-01-03. Rail, road and stops files date from 2026-12-23.
- Publish page: last success 12-26 16:35 UTC.

Coverage in `raw/buildings.jsonl.gz` on 12-26 (share of 단지 with the value):

| | count | 세대수 | location | 주차 | school | 공급면적 |
|---|---|---|---|---|---|---|
| 서울 아파트 | 10,073 | 98% | 98% | 83% | 98% | 36% |
| 경기 아파트 | 8,938 | 95% | 98% | 85% | 97% | 0% |
| 인천 아파트 | 2,452 | 92% | 98% | 76% | 97% | 0% |
| 서울 오피스텔 | 5,448 | 0% | 95% | 43% | 94% | 6% |

So 경기/인천 주차 did fill in. 공급면적 (평형) is thin outside 서울 아파트: the 건축물대장 lookup is slow and some registers mix shared area into 전용 (e.g. 은마). Treat 평형 as incomplete. About 2% of 단지 have no location and 467 아파트 (as of 12-23) had no further source.

Known data facts: low 2022 매매 in 서울 is a real slow market. 인천 옹진군 has no deals. 서울 매매 cancelled deals are often re-reported contracts, not duplicates. Cancelled deals are excluded from medians.

## What needs checking, and when

Automatic but can stop:
- **Scheduled workflows pause after 60 days without a commit** on a public repo (earliest about 2027-02-21). Fix: Actions page, press Enable workflow, or push any commit.
- **data.go.kr approvals** have expiry dates. From the owner's list of 2026-12-23, these expire **2028-12-23**: 국토교통부 버스노선, TAGO 버스노선정보, 경기도 버스노선 조회, 건축HUB 건축물대장정보, 공동주택 기본 정보제공, LH 분양임대공고별 상세정보, 공동주택 단지 목록제공, 아파트 분양권전매, 아파트 매매 실거래가 (and 상세), 아파트 전월세 실거래가. **Unverified:** 한국부동산원 단지 식별정보 (no expiry shown in the list) and the later approvals for 오피스텔, 어린이놀이시설 and EV chargers. Check those in the data.go.kr My Page. A failing key shows as repeated red runs of the collectors.
- Watch for runs that end green with a notice that no runner reached data.go.kr: nothing was fetched.
- 2027-01-03: first scheduled commute build. Check it succeeds.

Manual, by hand:
- **Average mortgage rates**: edit `AVERAGE` in `site/js/loan.js` each month. It currently shows 2026년 10월 (4.98% all, 5.13 fixed, 4.90 variable). Source: 한국은행 ECOS table 121Y006 or news. The owner chose hand updates over an ECOS key; do not probe ECOS with its shared sample key.
- **채권 할인율** in `site/js/costs.js` (`defaults.discount` 13.8, dated 2026-11-24): it changes daily; editable on the page.
- Loan rules checked 2026-12-23: LTV 40% in 규제지역, 70% elsewhere in 수도권, 생애최초 70%, 서민·실수요자 60%, caps 6억/4억/2억, stress rate 3% x share. Recheck: 은행연합회 stress rate for 2027 H1 (end of Dec 2026), DSR income averaging from 2027-01-01 (not in the calculator), 현실화율 and 법무사 보수표 yearly, 생애최초 and birth tax relief end 2028-12-31. The 오피스텔 view deliberately shows no loan or tax figures.
- **규제지역 list** and 디딤돌 terms in `loan.js` and `didimdol.js`: recheck against official notices.
- **V-World building file**: the three `AL_D010_*_20261209.zip` files in the release were downloaded by hand (V-World blocks GitHub). Refresh by logging in at V-World, downloading 서울/경기/인천 SHP zips with the original file names, adding them to the release, and re-running Collect 단지 정보. Never work around the block.
- **단지 식별정보 file** is dated 2026-08-31; newer 단지 are missing from it, so they lack 세대수.
- **Road file** does not update itself: change address and checksum in `pipeline/commute/national_roads.py`.
- Rail timetables: 우이신설선 (2022-05) and 의정부경전철 (2023-09) are old. GTX-A 서울역-수서 is not connected yet; update `pipeline/commute/regular.py` when it opens.
- When `site/js/groups.js` changes an area, rebuild outlines with `pipeline/areas/build.py`. A new 단지 in a partly included 동 stays in its 시/구 until its name is added to `groups.js`.
- Check the live page after any change: open 단지 찾기, 가격별 검색 and 예산 검토. Page tests run in the `Tests` workflow.

## Area decisions (가격별 검색)

Areas are by 법정동. Partly included 동 are split by 단지 name, checked against 도로명 in the raw deals.
- 서울: 강남권 (강남, 서초, 송파), 동북권 (동대문, 성북, 성동), 북부권 (노원, 도봉, 강북), 동부권 (광진, 중랑), 동작·관악 together, plus 강서, 서남, 강동, 시내, 서북 groups as in `groups.js`.
- 경기/인천 named areas: 동판교 (삼평동, 백현동), 서판교 (판교동, 운중동, 하산운동), 판교대장 (대장동), 분당 (rest of 분당구), 복정동, 상현지구, 광교, 평촌신도시, 운정신도시, 죽전, 검단, 검암, 구리, 별내, 미사, 일산, 김포, 과천, 동탄, 중동(부천), 청라, 송도, 작전, and 위례 (shown whole under both 서울 and 경기). The rest of 경기 is by 시, labelled "... 제외".
- Price bands: under 5억, 5-7, 7-8, 8-10, 10-15, 15억 and up. Medians cover the last 12 months, 전세 includes renewals. 아파트 / 오피스텔 and 매매 / 전세 switches exist.

## Rules and limits to respect

- 호가 and resident reviews: no official API and scraping is not allowed, so the page only links out. Direct 호갱노노 and 네이버 부동산 link formats are unchecked.
- Juso (도로명주소 coordinates) is for businesses only, so it is out. Never store a 도로명주소 raw file in the repo or release.
- K-apt's Excel download refuses automation: do not work around it. K-apt answers error 04 when called too fast (4 parallel workers now).
- KTDB GTFS cannot be used without its consent (terms bar redistributing it).
- Daily API limit is 10,000 calls per API; runs end at the limit and continue the next day.
- Cloud sessions here could not reach Korean hosts or the live site. Workflow artifacts are not downloadable there, so print results in logs.
- Personal inputs typed in 예산 검토 stay in the browser's localStorage, never in the link or the repo.

## Merging

Own PRs have been merged once checks pass (the owner said "Yes keep merging" on 2026-12-23). Merge commits were made locally with the Claude identity so that no personal email is exposed.

## Not in this repo

Project notes from earlier sessions lived outside GitHub; the useful parts are copied above. Unverified items: expiry of the 단지 식별정보, 오피스텔, 놀이시설 and EV charger approvals, the Pages settings page, direct 호가 link formats, driving times against a map app.

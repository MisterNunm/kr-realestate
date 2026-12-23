# Commute and driving times

The `Build commute data` workflow runs monthly and keeps `commute-rail.json.gz` and `commute-roads.json.gz` in the `raw-data` release. `Publish page` then writes `data/commute/rail.json` and fills `commute` and `road` on each building. No key is needed.

## Sources, all listed without usage restrictions

| Data | Source |
|---|---|
| Trains on lines 1 to 9 | [서울교통공사 열차운행시각표](https://data.seoul.go.kr/dataList/OA-22522/S/1/datasetView.do) |
| Trains on 12 other lines | [국가철도공단 도시광역철도 운행정보](https://www.data.go.kr/data/15093878/fileData.do), downloaded from the rail portal |
| Transfer walks | [서울교통공사 환승 데이터](https://data.seoul.go.kr/dataList/OA-22521/S/1/datasetView.do) |
| Station coordinates | [서울시 역사마스터](https://data.seoul.go.kr/dataList/OA-21232/S/1/datasetView.do) |
| Roads | 국토교통부 [표준노드링크](https://www.data.go.kr/data/15025526/fileData.do), 2026-12-17 file, from a [public copy](https://github.com/mapsmithlab/durumap/releases/tag/nodelink-20261221) because its.go.kr does not answer GitHub. The build checks its checksum |
| 서울 buses | [OA-1095](https://data.seoul.go.kr/dataList/OA-1095/F/1/datasetView.do) stops per route, [OA-15066](https://data.seoul.go.kr/dataList/OA-15066/F/1/datasetView.do) minutes between buses and running time. Newest monthly file |
| Bus stops | [국토교통부 전국 버스정류장 위치정보](https://www.data.go.kr/data/15067528/fileData.do), yearly |
| 인천 and 경기 buses | [TAGO 버스노선정보](https://www.data.go.kr/data/15098529/openapi.do), with the project's key. Collected by the "Collect bus routes" workflow |
| Hourly average taxi speed per link | [국토교통부 평균택시속도](https://www.data.go.kr/data/15069020/fileData.do) |

## What the numbers mean

- `rail.json` `minutes[i][j]`: average weekday trip starting between 07:00 and 08:50, including the wait for the first train and transfers. Not included: walking to and from the station.
- `peak` and `offpeak` on a line: minutes between trains in the busier direction, 07:00-09:00 and 10:00-16:00.
- `commute.stations`: up to 4 stations within 2 km. Walking minutes are estimated as straight line x 1.3 at 4.8 km/h.
- `estimated` in `rail.json`: per station, the stations whose time rests on 인천2호선 or GTX-A, so the page can mark it 추정.
- `road.note`: set in 부천 and 용인, where no road has its own speed.
- `commute.nearest_stations`: the 3 nearest stations as `{"name", "line", "lines", "m"}`. `m` is measured in a straight line to the listed point of `line`, the closest line there. It is not the distance to an exit. Left out when the 단지 has `approx: true`.
- `commute.bus.stops`: the nearest stops of the official list as `{"name", "no", "m", "walk", "routes"}`: up to 3 names within 500 m, or the single closest one within 3 km. `no` and `m` are those of the closer side of the road. `routes` is null while some routes are still being collected and none is known there. `stops` is null for `approx: true`. Points where buses do not stop (미정차, 가상, 경유) are left out. 시외 and airport buses of 인천 and 경기 are not listed as routes.
- `commute.bus.stations`: rail stations one bus ride away, as `[station, minutes, route]`. Minutes include the walk, half the time between buses and the ride. The ride is an estimate: the route's published running time shared out over the distance between stops. The 8 quickest stations are kept, plus 삼성역, 강남역 and 종각역. Night, airport, tour and part-day buses are left out.
- `road.near`: main roads within 2 km, in a straight line: 고속국도, 도시고속국도, 일반국도, and roads with 3 or more lanes in one direction.
- `road.drive`: minutes at average taxi speed, peak 17:00-19:00 and off-peak 10:00-16:00, towards the destination. The source averages all days of the week, so weekday rush hours are worse than shown. Not live traffic.

## Gaps

- 인천2호선 is an estimate: straight-line distance between stations at the published average speed (32.5 km/h), with the operator's intervals. GTX-A uses the running times and morning intervals announced by 국토교통부; its midday interval is left empty, and 서울역-수서 is not connected yet. 에버라인 uses its published station times and intervals; the file has no weekday trains before 17:00, so those intervals come from the city's July 2020 announcement, which matches the train numbers the file skips.
- 공항철도 직통 is left out on purpose.
- Some timetables are old: 우이신설선 is from 2022-05 and 의정부경전철 from 2023-09.
- Transfers without a published walking time use the median of the others, about 4 minutes. The build log lists them.
- Two stations with different names are never joined by a walk.
- Links without a published taxi speed, mostly short pieces inside junctions, use the median speed of the same road in the same district, or else of their road rank in 수도권. The speed file has nothing for 부천 and 용인, so times there rest on road rank only. The build log says how much of the network that is.
- Banned turns are not modelled.
- The road file does not update by itself. To replace it, change the address and checksum in `pipeline/commute/national_roads.py`.
- No bus-to-bus transfers. 인천 and 경기 routes have no published running times, so their rides use the usual straight-line speed of 서울 buses of the same kind (마을, 광역 or other). The KTDB timetable cannot be used without its consent.

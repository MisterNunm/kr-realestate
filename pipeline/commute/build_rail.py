"""Writes data/commute/rail.json: python -m pipeline.commute.build_rail <download folder> <output file>"""

import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from . import national, regular, seoul
from .rail import build_trips, rail_json

BASIS = (
    "서울교통공사 열차운행시각표(2025-09-30)와 국가철도공단 도시철도운행정보(2026-06-30) 기준, "
    "평일 07:00-08:50 출발 평균. 승강장 대기와 환승 시간 포함. "
    "환승 시간 자료가 없는 역은 다른 역의 중앙값(약 4분) 적용. "
    "인천2호선은 배차간격과 표정속도(32.5km/h), GTX-A는 국토교통부 발표 소요 시간과 출근시간 배차간격으로 계산한 추정. "
    "에버라인은 역별 시각과 배차간격 기준."
)

STATIONS_BASIS = "역 위치: 서울시 역사마스터 정보({} 기준). 거리는 단지 좌표에서 가장 가까운 노선의 역 좌표까지 잰 직선거리이며 출입구 기준이 아님."


def main(folder, output):
    folder, output = Path(folder), Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    if not all((folder / name).exists() for name in seoul.DOWNLOADS):
        seoul.download(folder)
    if not (folder / "national.xlsx").exists():
        national.download(folder / "national.xlsx")
    rows = list(national.sheet_rows(folder / "national.xlsx"))
    trips = build_trips([
        *seoul.weekday_rows(folder / "timetable.csv"),
        *national.weekday_rows(rows),
    ])
    incheon2 = {(seoul.station_name(name, "인천2호선"), "인천2호선") for name in regular.incheon2_stations(rows)[0]}
    trips += [
        *regular.everline(rows), *regular.gtx(),
        *regular.incheon2(rows, seoul.station_coordinates(folder / "stations.csv", incheon2)),
    ]
    platforms = {(station, trip.line) for trip in trips for station, _, _ in trip.stops}
    walks, usual = seoul.transfer_minutes(folder / "transfers.csv")
    result = rail_json(BASIS, trips, walks, usual, seoul.station_coordinates(folder / "stations.csv", platforms),
                       regular.ESTIMATED_LINES)

    points = seoul.line_points(folder / "stations.csv")
    for station in result["stations"]:
        for line in station["lines"]:
            if (station["name"], line["name"]) in points:
                line["lat"], line["lng"] = points[station["name"], line["name"]]
    result["stations_basis"] = STATIONS_BASIS.format(date.today())
    result = regular.without_unknown_intervals(result)

    lines_at = {}
    for station, line in platforms:
        lines_at.setdefault(station, set()).add(line)
    pairs = [(s, a, b) for s, lines in lines_at.items() for a in lines for b in lines if a != b]
    assumed = sorted(p for p in pairs if p not in walks)
    for line, count in sorted(Counter(trip.line for trip in trips).items()):
        print(f"{line}: {count} trains, {sum(l == line for _, l in platforms)} stations")
    print(f"{len(trips)} weekday trains, {len(result['stations'])} stations")
    print(f"{sum(map(len, result['estimated']))} of {len(result['stations']) ** 2} trips rest on an estimated line")
    print(f"{len(assumed)} of {len(pairs)} transfers use the median of {usual:.1f} min: {assumed}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    print(f"{output}: {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])

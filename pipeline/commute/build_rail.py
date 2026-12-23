"""Writes data/commute/rail.json: python -m pipeline.commute.build_rail <download folder> <output file>"""

import json
import sys
from collections import Counter
from pathlib import Path

from . import national, seoul
from .rail import build_trips, rail_json

BASIS = (
    "서울교통공사 열차운행시각표(2025-09-30)와 국가철도공단 도시철도운행정보(2026-06-30) 기준, "
    "평일 07:00-08:50 출발 평균. 승강장 대기와 환승 시간 포함. "
    "환승 시간 자료가 없는 역은 다른 역의 중앙값(약 4분) 적용. "
    "GTX-A, 인천2호선, 에버라인은 시각표가 없어 반영되지 않음."
)


def main(folder, output):
    folder, output = Path(folder), Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    if not all((folder / name).exists() for name in seoul.DOWNLOADS):
        seoul.download(folder)
    if not (folder / "national.xlsx").exists():
        national.download(folder / "national.xlsx")
    trips = build_trips([
        *seoul.weekday_rows(folder / "timetable.csv"),
        *national.weekday_rows(national.sheet_rows(folder / "national.xlsx")),
    ])
    platforms = {(station, trip.line) for trip in trips for station, _, _ in trip.stops}
    walks, usual = seoul.transfer_minutes(folder / "transfers.csv")
    result = rail_json(BASIS, trips, walks, usual, seoul.station_coordinates(folder / "stations.csv", platforms))

    lines_at = {}
    for station, line in platforms:
        lines_at.setdefault(station, set()).add(line)
    pairs = [(s, a, b) for s, lines in lines_at.items() for a in lines for b in lines if a != b]
    assumed = sorted(p for p in pairs if p not in walks)
    for line, count in sorted(Counter(trip.line for trip in trips).items()):
        print(f"{line}: {count} trains, {sum(l == line for _, l in platforms)} stations")
    print(f"{len(trips)} weekday trains, {len(result['stations'])} stations")
    print(f"{len(assumed)} of {len(pairs)} transfers use the median of {usual:.1f} min: {assumed}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    print(f"{output}: {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])

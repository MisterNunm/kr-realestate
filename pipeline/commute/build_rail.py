"""Writes data/commute/rail.json: python -m pipeline.commute.build_rail <download folder> <output file>"""

import json
import sys
from pathlib import Path

from . import seoul
from .rail import build_trips, rail_json

BASIS = (
    "서울교통공사 열차운행시각표(2025-09-30) 기준, 평일 07:00-08:50 출발 평균. 승강장 대기와 환승 시간 포함. "
    "1-9호선만 포함하며 수인분당선, 신분당선, 경의중앙선, 공항철도, GTX-A 등 다른 노선은 아직 반영되지 않아 "
    "실제보다 길게 나올 수 있음."
)


def main(folder, output):
    folder, output = Path(folder), Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    if not all((folder / name).exists() for name in seoul.DOWNLOADS):
        seoul.download(folder)
    trips = build_trips(seoul.weekday_rows(folder / "timetable.csv"))
    platforms = {(station, trip.line) for trip in trips for station, _, _ in trip.stops}
    walks, usual = seoul.transfer_minutes(folder / "transfers.csv")
    result = rail_json(BASIS, trips, walks, usual, seoul.station_coordinates(folder / "stations.csv", platforms))

    lines_at = {}
    for station, line in platforms:
        lines_at.setdefault(station, set()).add(line)
    pairs = [(s, a, b) for s, lines in lines_at.items() for a in lines for b in lines if a != b]
    assumed = sorted(p for p in pairs if p not in walks)
    print(f"{len(trips)} weekday trains, {len(result['stations'])} stations")
    print(f"{len(assumed)} of {len(pairs)} transfers use the median of {usual:.1f} min: {assumed}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    print(f"{output}: {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])

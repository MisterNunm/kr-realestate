"""Writes the 수도권 road network with speeds: python -m pipeline.commute.build_roads <download folder> <output .json.gz>"""

import gzip
import json
import sys
from pathlib import Path

from . import national_roads


def main(folder, output):
    folder, output = Path(folder), Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    for name, download in (("speeds.csv.gz", national_roads.download_speeds), ("roads.zip", national_roads.download_roads)):
        if not (folder / name).exists():
            download(folder / name)
    speeds = national_roads.read_speeds(folder / "speeds.csv.gz")
    found = national_roads.load(national_roads.road_records(folder / "roads.zip"), speeds)
    links = national_roads.largest_connected(found)
    print(f"{len(speeds)} links with speeds, {len(found)} of them on the road map, {len(links)} connected, "
          f"{sum(link.main for link in links)} on main roads, {sum(link.metres for link in links) / 1000:,.0f} km")
    if len(found) < len(speeds) * 0.8 or len(links) < len(found) * 0.8:
        raise RuntimeError("the speeds and the road map do not fit together")
    rows = [
        [link.id, link.name, link.main, link.points, link.start, link.end, link.open,
         *(round(speeds[link.id][p], 1) for p in ("peak", "offpeak"))]
        for link in links
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, "wt", encoding="utf-8") as file:
        json.dump(rows, file, ensure_ascii=False, separators=(",", ":"))
    print(f"{output}: {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])

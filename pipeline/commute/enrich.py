"""Adds the nearest stations to every building with a coordinate.

python -m pipeline.commute.enrich <site/data folder>
Run after buildings enrich, which fills lat and lng, and after build_rail.
"""

import json
import sys
from pathlib import Path

from .nearby import nearest_stations


def main(data):
    data = Path(data)
    stations = json.loads((data / "commute" / "rail.json").read_text(encoding="utf-8"))["stations"]
    total = placed = near = 0
    for path in sorted((data / "complexes").glob("*.json")):
        content = json.loads(path.read_text(encoding="utf-8"))
        for building in content["complexes"]:
            total += 1
            building["commute"] = None
            if building["lat"] is None or building["lng"] is None:
                continue
            placed += 1
            found = nearest_stations(building["lat"], building["lng"], stations)
            near += bool(found)
            building["commute"] = {"stations": found}
        path.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{total} buildings, {placed} with a coordinate, {near} with a station within 2 km")


if __name__ == "__main__":
    main(*sys.argv[1:])

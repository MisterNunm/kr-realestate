"""The official list of bus stops: 국토교통부 전국 버스정류장 위치정보 (data.go.kr 15067528), without usage restrictions.

python -m pipeline.commute.stops <output .json.gz>

서울, 인천 and 경기 report the same stop under the same number with their own letters in front
(SEB, ICB, GGB), so the digits identify a stop. Files of the bus routes use them too.
"""

import gzip
import json
import re
import sys
from collections import Counter

from .bus import Grid

DATASET = "15067528"
SYSTEMS = ("SEB", "ICB", "GGB")  # in order of preference
# Points on a route where buses do not stop, and river boat piers.
NOT_A_STOP = re.compile(r"미정차|가상|\(경유\)|좌회전전용|^한강버스")
SAME_STOP_METRES = 100  # two entries with one stop number this close are one stop


def digits(id_):
    return re.sub(r"\D", "", str(id_))


def load(rows, log=print):
    """[[id, name, stop number or None, lat, lng]] for 서울, 인천 and 경기."""
    found, dropped = {}, Counter()
    ranked = sorted((r for r in rows if r["정류장번호"][:3] in SYSTEMS), key=lambda r: SYSTEMS.index(r["정류장번호"][:3]))
    for row in ranked:
        id_, name, number = digits(row["정류장번호"]), row["정류장명"], row["모바일단축번호"]
        if NOT_A_STOP.search(name):
            dropped["not a stop"] += 1
        elif id_ in found:
            dropped["listed twice"] += 1
        elif not row["위도"] or not row["경도"]:
            dropped["no position"] += 1
        else:
            number = number.zfill(5) if number.strip("0") else None
            found[id_] = [id_, name, number, round(float(row["위도"]), 6), round(float(row["경도"]), 6)]
    stops = list(found.values())
    grid, gone = Grid([(s[3], s[4]) for s in stops]), set()
    for i, (_, _, number, lat, lng) in enumerate(stops):
        if number and i not in gone:
            gone.update(j for _, j in grid.within(lat, lng, SAME_STOP_METRES) if j > i and stops[j][2] == number)
    dropped["same number close by"] = len(gone)
    log(f"{len(ranked)} listed bus stops, {len(stops) - len(gone)} kept, dropped: {dict(dropped)}")
    return [s for i, s in enumerate(stops) if i not in gone]


def main(output):
    from buildings.sources import portal_file, rows

    name, raw = portal_file(DATASET)
    table = rows(raw)
    dates = Counter(r["정보수집일"] for r in table if r["정류장번호"][:3] in SYSTEMS)
    stops = load(table)
    if len(stops) < 40000:
        raise RuntimeError("too few bus stops, so the file may have changed")
    date = dates.most_common(1)[0][0]
    print(f"{name}: collected {date}")
    with gzip.open(output, "wt", encoding="utf-8") as file:
        json.dump({"date": date, "stops": stops}, file, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main(*sys.argv[1:])

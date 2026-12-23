"""Loads the 서울 bus files. Both allow use without restriction.

OA-1095 서울시버스노선별정류소정보: stops of every route, in order, with coordinates
OA-15066 서울시버스노선기본정보: minutes between buses, length and running time per route
"""

import re
import urllib.parse
import urllib.request
from collections import defaultdict
from statistics import median

from .nearby import metres
from .rail import parse_time
from .stops import NOT_A_STOP

PAGE = "https://data.seoul.go.kr/dataList/{}/F/1/datasetView.do"
FILE = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false"
FILES = {"bus_stops.xlsx": ("OA-1095", "2"), "bus_routes.xlsx": ("OA-15066", "1")}
LEFT_OUT = {"공항", "관광", "한강"}  # not normal commuter buses


def commuter(name):
    """False for night buses and those that run only a few times a day."""
    return not (name.startswith("N") or name.startswith("TOUR") or "출근" in name or "퇴근" in name)


def runs_all_day(first, last):
    """False for routes that run less than 12 hours, such as the dawn buses."""
    if not first or not last:
        return True
    first, last = parse_time(str(first)), parse_time(str(last))
    return last - first >= 12 * 60


def download(folder):
    """Takes the newest monthly file of each dataset."""
    for name, (dataset, part) in FILES.items():
        with urllib.request.urlopen(PAGE.format(dataset), timeout=60) as response:
            page = response.read().decode("utf-8")
        files = re.findall(r"downloadFile\('(\d+)'\);\" title=\"[^\"]*\((\d{8})\)\.xlsx\"", page)
        number, date = max(files, key=lambda item: item[1])
        print(f"{name}: {date}")
        form = {"infId": dataset, "seqNo": "", "seq": number, "infSeq": part}
        with urllib.request.urlopen(FILE, urllib.parse.urlencode(form).encode(), timeout=110) as response:
            (folder / name).write_bytes(response.read())


def sheet(path):
    import openpyxl

    rows = openpyxl.load_workbook(path, read_only=True).worksheets[0].iter_rows(values_only=True)
    header = next(rows)
    return [dict(zip(header, row)) for row in rows if row[1] is not None]


SPEED_KINDS = {"마을": ["마을"], "광역": ["광역"], "일반": ["간선", "지선"]}


def usual_speeds(data, types):
    """Median km/h along the straight lines between stops, for routes with a running time.

    types gives the 유형 of each route in data.
    """
    found = defaultdict(list)
    for (_, _, order, times), type_ in zip(data["routes"], types):
        points = [tuple(data["stops"][s][1:3]) for s in order]
        found[type_].append(sum(metres(*a, *b) for a, b in zip(points, points[1:])) / 1000 / times[-1] * 60)
    return {kind: median(v for t in wanted for v in found[t]) for kind, wanted in SPEED_KINDS.items()}


def minutes_along(points, total):
    """Minutes from the first stop, with total shared out over the distance."""
    along = [0.0]
    for a, b in zip(points, points[1:]):
        along.append(along[-1] + metres(*a, *b))
    return [round(d / along[-1] * total, 1) for d in along] if along[-1] else [0.0] * len(along)


def load(folder, log=print):
    """(the data for bus.Buses, usual speeds)"""
    details = {}
    for row in sheet(folder / "bus_routes.xlsx"):  # the first sheet is weekdays
        known = details.setdefault(str(row["노선번호"]), dict(row))
        for key, value in row.items():  # shared routes have a row per operator, some with gaps
            if not known[key]:
                known[key] = value
    speeds = defaultdict(list)
    for row in details.values():
        if row["거리"] and row["운행시간"]:
            speeds[row["유형"]].append(row["거리"] / row["운행시간"])

    stops, index, orders, others = [], {}, defaultdict(list), defaultdict(dict)
    for row in sheet(folder / "bus_stops.xlsx"):
        name, id_ = str(row["노선명"]), str(row["NODE_ID"])
        if NOT_A_STOP.search(row["정류소명"]):
            continue
        about = details.get(name, {})
        if not commuter(name) or about.get("유형") in LEFT_OUT or not runs_all_day(about.get("첫차시간"), about.get("막차시간")):
            others[id_][name] = about.get("배차간격") or None
            continue
        if id_ not in index:
            index[id_] = len(stops)
            stops.append([row["정류소명"], round(float(row["Y좌표"]), 6), round(float(row["X좌표"]), 6), id_])
        orders[name].append((int(row["순번"]), index[id_]))

    routes, types, estimated = [], [], 0
    for name, order in orders.items():
        row = details.get(name, {})
        total = row.get("운행시간")
        if not total and row.get("거리") and speeds[row["유형"]]:
            total = row["거리"] / median(speeds[row["유형"]])
            estimated += 1
        if not total or len(order) < 2:
            continue
        order = [stop for _, stop in sorted(order)]
        routes.append([name, row.get("배차간격") or None, order,
                       minutes_along([tuple(stops[s][1:3]) for s in order], total)])
        types.append(row["유형"])
    log(f"{len(routes)} of {len(orders)} routes with a running time, {estimated} of them from the usual speed of "
        f"their type, {len(stops)} stops")
    data = {"stops": stops, "routes": routes, "others": {id_: list(found.items()) for id_, found in others.items()}}
    return data, usual_speeds(data, types)

"""Collects 인천 and 경기 bus routes from 국토교통부 TAGO 버스노선정보 (data.go.kr 15098529).

python -m pipeline.commute.tago_bus <raw folder> [<city,city> <most routes to look up>]

Answers are kept in raw/ and used for REFRESH_DAYS, so a run that stops half way goes on later.
The key comes from DATA_GO_KR_KEY and is never printed. The API gives no running times.
"""

import os
import re
import sys
import time
from datetime import date

from buildings.api import ApiError, Client, fill, read_cache, write_cache

from .nearby import metres
from .stops import NOT_A_STOP, digits

SERVICE = "BusRouteInfoInqireService"
CITIES = ["23"] + [str(31000 + n) for n in (*range(10, 280, 10), 320, 350, 370, 380)]
REFRESH_DAYS = 25
COMPLETE = 0.98  # a few routes never answer
DAILY_LIMIT = 9000  # lookups per kind; the API allows 10,000 a day
MINUTES = 20  # per kind of lookup. The API answers about 15 lookups a minute by day, so the workflow starts itself again
WORKERS = 8  # the API refuses more than 30 callers at once, all its users together
SEOUL_ROUTE = re.compile(r"[A-Z]+1001")  # already in the 서울 files
LEFT_OUT = re.compile("공항|시외|리무진|고속|심야|관광")
PART_DAY = re.compile("출근|퇴근|심야|맞춤|^N")
FAST = re.compile("직행|광역|급행|좌석")
LOST_METRES = 10_000  # a stop this far off the line between its neighbours has a wrong position


class PatientClient(Client):
    """Waits when the API has no free session left (result 99)."""

    def body(self, path, params):
        for attempt in range(8):
            try:
                return super().body(path, params)
            except ApiError as error:
                if not str(error).endswith("result 99"):
                    raise
                problem = error
                time.sleep(2 + 2 * attempt)
        raise problem


def route_list(client):
    """{key: list item}, with "city/route id" as key. A route is listed in one city only."""
    found, seen = {}, set()
    for city in CITIES:
        for item in client.items(f"{SERVICE}/getRouteNoList", {"cityCode": city}, size=1000):
            id_ = item["routeid"]
            if id_ not in seen and not SEOUL_ROUTE.match(id_) and wanted(item):
                seen.add(id_)
                found[f"{city}/{id_}"] = item
    return found


def wanted(item):
    return not LEFT_OUT.search(str(item.get("routetp"))) and not PART_DAY.search(str(item["routeno"]))


def params(key):
    city, route = key.split("/")
    return {"cityCode": city, "routeId": route}


def info(client, key):
    item = client.body(f"{SERVICE}/getRouteInfoIem", params(key))["items"]["item"]
    item = item[0] if isinstance(item, list) else item
    return {"on": str(date.today()), "name": str(item["routeno"]), "type": item.get("routetp"),
            "every": item.get("intervaltime"), "first": item.get("startvehicletime"), "last": item.get("endvehicletime")}


def stops(client, key):
    items = client.items(f"{SERVICE}/getRouteAcctoThrghSttnList", params(key), size=500)
    items.sort(key=lambda item: int(item["nodeord"]))
    return {"on": str(date.today()), "stops": [
        [item["nodeid"], item["nodenm"], round(float(item["gpslati"]), 6), round(float(item["gpslong"]), 6)]
        for item in items if item.get("gpslati") and item.get("gpslong")
    ]}


def forget_old(path):
    kept = {key: value for key, value in read_cache(path).items()
            if (date.today() - date.fromisoformat(value["on"])).days < REFRESH_DAYS}
    write_cache(path, kept)


def collect(client, raw, limit=DAILY_LIMIT):
    """(answers added, answers still missing). (0, None) when this machine gets no route list."""
    try:
        routes = route_list(client) if client.reachable() else {}
    except ApiError as error:
        print(error)
        routes = {}
    if not routes:
        print("No route list from here, another machine has to try")
        return 0, None
    print(f"{len(routes)} routes in {len(CITIES)} cities")
    write_cache(f"{raw}/tago-bus-list.jsonl.gz", dict.fromkeys(routes, 1))
    missing = added = 0
    for name, get in (("info", info), ("stops", stops)):
        path = f"{raw}/tago-bus-{name}.jsonl.gz"
        forget_old(path)
        before = len(read_cache(path).keys() & routes.keys())
        deadline = time.monotonic() + MINUTES * 60
        cache = fill(path, routes, lambda key, get=get: get(client, key), limit, deadline, WORKERS)
        after = len(cache.keys() & routes.keys())
        added, missing = added + after - before, missing + len(routes) - after
    print(f"{added} answers added, {missing} still missing")
    return added, missing


def outcome(added, missing):
    """For the workflow: is there something to publish, and is another run useful?"""
    return {"added": bool(added), "more": missing is None or bool(added and missing)}


def without_lost_stops(stops):
    """Drops stops whose position is far away from the route."""
    kept = []
    for i, stop in enumerate(stops):
        before, after = kept[-1] if kept else None, stops[i + 1] if i + 1 < len(stops) else None
        if before and after:
            lost = (metres(*before[2:], *stop[2:]) + metres(*stop[2:], *after[2:])
                    - metres(*before[2:], *after[2:])) > 2 * LOST_METRES
        else:
            other = before or after
            lost = bool(other) and metres(*other[2:], *stop[2:]) > LOST_METRES and len(stops) > 2
        if not lost:
            kept.append(stop)
    return kept


def speed_kind(type_):
    type_ = str(type_)
    return "마을" if "마을" in type_ else "광역" if FAST.search(type_) else "일반"


def load(raw, speeds, log=print):
    """The data for bus.Buses. speeds: km/h along the straight lines between stops, per speed_kind."""
    details, orders = read_cache(f"{raw}/tago-bus-info.jsonl.gz"), read_cache(f"{raw}/tago-bus-stops.jsonl.gz")
    wanted_keys = read_cache(f"{raw}/tago-bus-list.jsonl.gz").keys()
    complete = bool(wanted_keys) and len(wanted_keys & details.keys() & orders.keys()) >= COMPLETE * len(wanted_keys)
    stops, index, routes = [], {}, []
    for key, detail in details.items():
        order = without_lost_stops(orders.get(key, {}).get("stops", []))
        order = [stop for stop in order if not NOT_A_STOP.search(stop[1])]
        if len(order) < 2:
            continue
        for id_, name, lat, lng in order:
            if id_ not in index:
                index[id_] = len(stops)
                stops.append([name, lat, lng, digits(id_)])
        along = [0.0]
        for a, b in zip(order, order[1:]):
            along.append(along[-1] + metres(*a[2:], *b[2:]))
        pace = speeds[speed_kind(detail["type"])] * 1000 / 60
        every = int(detail["every"]) if str(detail["every"] or "").isdigit() else 0
        routes.append([detail["name"], every or None, [index[stop[0]] for stop in order],
                       [round(metres_ / pace, 1) for metres_ in along]])
    log(f"{len(routes)} routes in 인천 and 경기, {sum(r[1] is not None for r in routes)} with an interval, {len(stops)} stops, complete: {complete}")
    return {"stops": stops, "routes": routes, "complete": complete}


if __name__ == "__main__":
    if len(sys.argv) > 2:
        CITIES = sys.argv[2].split(",")
    result = outcome(*collect(PatientClient(os.environ["DATA_GO_KR_KEY"]), sys.argv[1], *map(int, sys.argv[3:4])))
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(*(f"{name}={str(value).lower()}" for name, value in result.items()), sep="\n", file=out)

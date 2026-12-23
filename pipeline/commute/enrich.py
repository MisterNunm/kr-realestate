"""Adds commute and road to every building with a coordinate.

python -m pipeline.commute.enrich <site/data folder> [<roads .json.gz> [<bus .json.gz> [<stops .json.gz>]]]
Run after buildings enrich, which fills lat and lng, and after build_rail.
"""

import gzip
import json
import sys
from pathlib import Path

from pyproj import Transformer

from .bus import Buses
from .nearby import closest_stations, nearest_stations
from .national_roads import NO_SPEEDS
from .roads import Link, Network

DESTINATIONS = ("삼성역", "강남역", "종각역")
ROAD_BASIS = (
    "표준노드링크(2026-12) 도로망과 국토교통부 링크별 평균 택시속도(2025년) 기준 추정. 혼잡 17-19시, 낮 10-16시의 요일 구분 없는 평균이며 "
    "속도 자료가 없는 도로(부천·용인 전체 포함)는 같은 이름이나 같은 등급 도로의 중앙값 적용. "
    "실시간 교통 상황, 회전 제한, 주차 시간은 반영되지 않음. 도로 거리는 직선거리."
)
NO_SPEEDS_NOTE = "이 지역은 도로별 속도 자료가 없어 도로 등급별 중앙값으로 추정한 시간입니다."
BUS_BASIS = (
    "서울시 버스노선 자료와 국토교통부 TAGO 버스노선정보 기준. 배차간격은 평일. 버스 이용 시간은 추정이며 걷기와 평균 대기를 포함. "
    "서울 노선은 전체 운행시간을 정류소 사이 거리로 나누고, 운행시간 자료가 없는 인천·경기 노선은 같은 종류의 서울 버스 평균 속도 적용."
)
COLLECTING = " 인천·경기 버스 노선은 아직 수집 중이라 일부 노선이 빠져 있음."
STOPS_BASIS = (
    "정류장: 국토교통부 전국 버스정류장 위치정보({} 수집). 거리는 단지 좌표에서 잰 직선거리. "
    "이름이 같은 양방향 정류장은 하나로 묶고 가까운 쪽의 번호와 거리를 표시."
)


class Roads:
    def __init__(self, path, stations):
        with gzip.open(path, "rt", encoding="utf-8") as file:
            rows = json.load(file)
        self.project = Transformer.from_crs(4326, 5186, always_xy=True).transform
        self.network = Network([Link(*row[:7]) for row in rows])
        self.costs = {
            period: self.network.link_minutes({row[0]: row[column] for row in rows})
            for period, column in (("peak", 7), ("offpeak", 8))
        }
        places = {s["name"]: self.project(s["lng"], s["lat"]) for s in stations if s["name"] in DESTINATIONS}
        self.times = {
            (name, period): self.network.times_to(*places[name], costs)
            for name in DESTINATIONS for period, costs in self.costs.items()
        }

    def describe(self, lat, lng):
        """The road field, or None outside the network."""
        x, y = self.project(lng, lat)
        near = self.network.near(x, y)
        drive = [
            {"to": name, **{p: self.network.drive(x, y, self.costs[p], self.times[name, p]) for p in self.costs}}
            for name in DESTINATIONS
        ]
        if not near and all(d["peak"] is None and d["offpeak"] is None for d in drive):
            return None
        road = {"near": near, "drive": drive, "basis": ROAD_BASIS}
        if any(self.network.links[i].id[:3] in NO_SPEEDS for i in self.network.access(x, y)):
            road["note"] = NO_SPEEDS_NOTE
        return road


def bus_for(buses, building, walking, stops_basis=None):
    """The commute.bus field, without stations that are as quick to reach on foot."""
    found = buses.describe(building["lat"], building["lng"])
    if not found:
        return None
    on_foot = dict(walking)
    if building.get("approx"):
        found["stops"] = None  # an estimated location cannot tell which stop is the nearest
    found["stations"] = [s for s in found["stations"] if s[1] < on_foot.get(s[0], float("inf"))]
    return {**found, "basis": BUS_BASIS + ("" if buses.complete else COLLECTING), "stops_basis": stops_basis}


def read(path):
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return json.load(file)


def main(data, roads=None, bus=None, stops=None):
    data = Path(data)
    stations = json.loads((data / "commute" / "rail.json").read_text(encoding="utf-8"))["stations"]
    roads = Roads(roads, stations) if roads else None
    listed = read(stops) if stops else {}
    basis = STOPS_BASIS.format(listed["date"]) if listed else None
    if bus:
        bus = Buses(read(bus), stations, DESTINATIONS, listed.get("stops"))
    total = placed = near = driven = bused = 0
    for path in sorted((data / "complexes").rglob("*.json")):
        content = json.loads(path.read_text(encoding="utf-8"))
        for building in content["complexes"]:
            total += 1
            building["commute"] = building["road"] = None
            if building["lat"] is None or building["lng"] is None:
                continue
            placed += 1
            found = nearest_stations(building["lat"], building["lng"], stations)
            near += bool(found)
            building["commute"] = {"stations": found}
            if not building.get("approx"):
                building["commute"]["nearest_stations"] = closest_stations(building["lat"], building["lng"], stations)
            if bus:
                building["commute"]["bus"] = bus_for(bus, building, found, basis)
                bused += building["commute"]["bus"] is not None
            if roads:
                building["road"] = roads.describe(building["lat"], building["lng"])
                driven += bool(building["road"] and building["road"]["drive"][0]["peak"])
        path.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{total} buildings, {placed} with a coordinate, {near} with a station within 2 km, {driven} with driving times, "
          f"{bused} with a listed bus stop within 3 km")


if __name__ == "__main__":
    main(*sys.argv[1:])

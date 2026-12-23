"""All stations, trains and roads here are made up."""

import gzip
import json
from datetime import time

import pytest

from buildings.api import write_cache
from pipeline.commute import build_bus, bus, enrich, national, national_roads, regular, seoul, seoul_bus, stops, tago_bus
from pipeline.commute.nearby import closest_stations, nearest_stations
from pipeline.commute.rail import Trip, build_trips, headways, parse_time, rail_json, travel_minutes
from pipeline.commute.roads import Link, Network


def line(name, stations, first, every, count, hop=5):
    rows = []
    for n in range(count):
        for i, station in enumerate(stations):
            at = first + n * every + i * hop
            rows.append((("out", n), name, station, at if i else None, at if i < len(stations) - 1 else None))
    return rows


def test_parse_time():
    assert parse_time("07:05:30") == 425.5
    assert parse_time("0705") == 425
    assert parse_time("00:10:00") == 24 * 60 + 10
    assert parse_time(" ") is None


def test_direct_trip_includes_average_first_wait():
    trips = build_trips(line("A", ["a", "b", "c"], 420, 10, 30))
    stations, minutes = travel_minutes(trips, {}, 4, starts=[420, 425])
    a, c = stations.index("a"), stations.index("c")
    assert minutes[a][c] == 12  # 10 riding, waits of 0 and 5
    assert minutes[c][a] == -1
    assert minutes[a][a] == 0


def test_transfer_walk_can_miss_a_train():
    rows = line("A", ["a", "b"], 420, 10, 30) + line("B", ["b", "c"], 428, 10, 30)
    trips = build_trips(rows)
    for walk, expected in ((3, 13), (4, 23)):  # B leaves b 3 minutes after A arrives
        stations, minutes = travel_minutes(trips, {("b", "A", "B"): walk}, 9, starts=[420])
        assert minutes[stations.index("a")][stations.index("c")] == expected


def test_staying_aboard_needs_no_transfer_time():
    rows = [(("out", 1), "A", "a", None, 420), (("out", 1), "A", "b", 425, 425), (("out", 1), "A", "c", 425, 426), (("out", 1), "A", "d", 430, None)]
    stations, minutes = travel_minutes(build_trips(rows), {}, 9, starts=[420])
    assert minutes[stations.index("a")][stations.index("d")] == 10


def test_headways_and_terminus():
    result = headways(build_trips(line("A", ["a", "b"], 360, 10, 60)))
    assert result["a", "A"] == {"peak": 10.0, "offpeak": 10.0}
    assert result["b", "A"] == {"peak": None, "offpeak": None}


def test_headway_counts_express_and_local_together():
    local = line("A", ["a", "b", "c"], 360, 10, 60)
    express = [((d, n + 100), l, s, x, y) for (d, n), l, s, x, y in line("A", ["a", "c"], 365, 10, 60)]
    assert headways(build_trips(local + express))["a", "A"]["peak"] == 5.0


def test_seoul_loader(tmp_path):
    timetable = tmp_path / "timetable.csv"
    head = "ROWNUM,LINE,SI_ID,STATION_NM,WEEKTAG,INOUTTAG,GUBHANG,TRAIN_NO,STT,EDT,ST_STT_NM,ED_STT_NM"
    timetable.write_text("\n".join([
        head,
        "1,4,1,총신대입구,DAY,UP,0,T1,00:00:00,08:00:00,x,x",
        "2,4,2,서울역,DAY,UP,0,T1,24:05:00,,x,x",
        "3,4,2,서울역,SAT,UP,0,T1,08:05:00,,x,x",
    ]), encoding="utf-8-sig")
    assert list(seoul.weekday_rows(timetable)) == [
        (("UP", "T1"), "4호선", "총신대입구(이수)역", None, 480),
        (("UP", "T1"), "4호선", "서울역", 1445, None),
    ]
    transfers = tmp_path / "transfers.csv"
    transfers.write_text("환승시작역,환승시작 호선,환승종료역,환승종료 호선,소요시간\n이수,7,총신대입구,4,03:30\n"
                         "이수,7,총신대입구,4,04:30\n이수,7,총신대입구,4,\n", encoding="cp949")
    assert seoul.transfer_minutes(transfers) == (
        {("총신대입구(이수)역", "7호선", "4호선"): 4, ("총신대입구(이수)역", "4호선", "7호선"): 4}, 4)
    stations = tmp_path / "stations.csv"
    stations.write_text("역사명,호선,위도,경도\n양평,5호선,37.5,126.8\n양평,중앙선,37.4,127.4\n회기,중앙선,37.6,127.0\n"
                        "뚝섬유원지,7호선,37.53,127.06\n", encoding="cp949")
    platforms = {("양평역", "5호선"), ("회기역", "1호선"), ("자양역", "7호선")}
    assert seoul.station_coordinates(stations, platforms) == {
        "양평역": (37.5, 126.8), "회기역": (37.6, 127.0), "자양역": (37.53, 127.06)}


def test_rail_json_shape_and_missing_coordinates():
    trips = build_trips(line("A", ["a", "b"], 360, 10, 60))
    out = rail_json("test", trips, {}, 4, {"a": (37.5, 127.0), "b": (37.6, 127.1)})
    assert [s["name"] for s in out["stations"]] == ["a", "b"]
    assert out["minutes"][1][0] is None
    with pytest.raises(ValueError):
        rail_json("test", trips, {}, 4, {"a": (37.5, 127.0)})


def test_nearest_stations():
    stations = [{"lat": 37.51, "lng": 127.0}, {"lat": 37.501, "lng": 127.0}, {"lat": 38.0, "lng": 127.0}]
    assert nearest_stations(37.5, 127.0, stations) == [[1, 2], [0, 19]]


def test_driving_respects_direction_and_missing_speeds():
    network = Network([
        Link("1", "큰길", True, [(0, 0), (1000, 0)], "a", "b"),
        Link("2", "작은길", False, [(1000, 0), (2000, 0)], "b", "c"),
        Link("3", "작은길", False, [(2000, 10), (1000, 10)], "c", "b"),
        Link("4", "고속도로", True, [(0, 100), (2000, 100)], "x", "y", False),
    ])
    costs = network.link_minutes({"1": 30, "2": 60, "4": 100})
    to_east = network.times_to(2000, 0, costs)
    assert network.drive(0, 0, costs, to_east) == 3
    assert network.drive(500, 0, costs, to_east) == 2
    assert network.drive(0, 90, costs, to_east) == 3  # never joins the highway from beside it
    to_west = network.times_to(0, 0, costs)
    assert network.drive(2000, 0, costs, to_west) is None
    assert network.drive(0, 5000, costs, to_east) is None
    assert [n["name"] for n in network.near(500, 0)] == ["큰길", "고속도로"]
    assert abs(network.near(500, 0)[1]["m"] - 100) <= 10
    assert network.near(500, 5000) == []


def test_road_map_loading():
    def record(id_, start, end, rank="107", lanes=1, name="길"):
        fields = {"LINK_ID": id_, "F_NODE": start, "T_NODE": end, "ROAD_RANK": rank, "LANES": lanes, "ROAD_NAME": name}
        return fields, lambda: [(0.4, 0), (99.6, 0)]

    speeds = {"1001": {"peak": 20, "offpeak": 30}, "1002": {"peak": 40, "offpeak": 60}, "9": {"peak": 1, "offpeak": 1},
              "1689": {"peak": 50, "offpeak": 70}}
    links, filled, known = national_roads.load([
        record("1001", "a", "b", rank="101"), record("1002", "b", "a", lanes=3, name="-"),
        record("1003", "a", "z"), record("9001", "a", "b"),
        record("1731", "z", "c", name="서쪽길"),
    ], speeds, {"1689": "서쪽길"})
    assert filled["1731"] == speeds["1689"]  # renumbered district, found by road name
    assert [(l.id, l.name, l.main, l.open) for l in links] == [
        ("1001", "길", True, False), ("1002", "", True, True), ("1003", "길", False, True),
        ("1731", "서쪽길", False, True)]
    assert links[0].points == [(0, 0), (100, 0)]
    assert filled["1001"]["peak"] == 20 and filled["1003"]["peak"] == 40  # the usual speed of rank 107
    assert known == {"1001", "1002"}
    assert [l.id for l in national_roads.largest_connected(links)] == ["1001", "1002"]


def test_enrich_leaves_buildings_without_a_coordinate_empty(tmp_path):
    (tmp_path / "commute").mkdir()
    (tmp_path / "complexes").mkdir()
    (tmp_path / "commute" / "rail.json").write_text(json.dumps({"stations": [{"name": "가역", "lat": 37.501, "lng": 127.0, "lines": [{"name": "1호선"}]}]}))
    file = tmp_path / "complexes" / "11680.json"
    file.write_text(json.dumps({"complexes": [{"lat": 37.5, "lng": 127.0}, {"lat": None, "lng": None}]}))
    enrich.main(tmp_path)
    near, unknown = json.loads(file.read_text())["complexes"]
    assert near["commute"] == {"stations": [[0, 2]], "nearest_stations": [
        {"name": "가역", "line": "1호선", "lines": ["1호선"], "m": 111}]}
    assert unknown["commute"] is None


def test_national_timetable_formats():
    def row(number, line, stop, arrives, departs, day="평일", kind="일반"):
        return number, "", line, "x", "y", kind, day, stop, arrives, departs, None, None, None

    rows = national.weekday_rows([
        row("K1", "수인분당선", "신인천", time(5, 30), time(5, 30)),
        row("K1", "수인분당선", "숭의", time(5, 32), time(5, 32, 30)),
        row("K1", "수인분당선", "숭의", time(6, 32), time(6, 32), day="휴일"),
        row("B1", "신분당선", "D04-신사+D05-논현", "D04-23:48+D05-00:01", "D04-23:49+D05-  :  "),
        row("A1", "인천국제공항선", "001-서울+002-공덕", None, "001+15:02+002+15:07"),
        row("A2", "인천국제공항선", "001-서울+002-공덕", None, "001+15:02+002+15:07", kind="직통"),
        row("U1", "의정부", "001-발곡+002-회룡", None, "001-05:00/002-:"),
        row("U2", "의정부", "002-회룡+001-발곡", "002-05:10/001-05:13", "002-05:10/001-:"),
        row("1", "인천지하철 1호선", "3139-송도,3138-국제", None, "운행시격 3분"),
    ], log=lambda text: None)
    assert [r[1:] for r in rows] == [
        ("수인분당선", "인천역", 330, 330),
        ("수인분당선", "숭의역", 332, 332.5),
        ("신분당선", "신사역", 1428, 1429),
        ("신분당선", "논현역", 1441, None),
        ("공항철도", "서울역", None, 902),
        ("공항철도", "공덕역", None, 907),
        ("의정부경전철", "발곡역", None, 300),
        ("의정부경전철", "회룡역", 303, None),
        ("의정부경전철", "회룡역", 310, 310),
        ("의정부경전철", "발곡역", 313, None),
    ]
    assert rows[8][0][0] == "descending"


def test_roads_on_a_building(tmp_path):
    stations = [{"name": n, "lat": 37.5, "lng": 127.0 + i / 100} for i, n in enumerate(enrich.DESTINATIONS)]
    project = enrich.Transformer.from_crs(4326, 5186, always_xy=True).transform
    west, east = project(126.99, 37.5), project(127.03, 37.5)
    path = tmp_path / "roads.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as file:
        json.dump([["1", "큰길", True, [west, east], "a", "b", True, 20, 40],
                   ["2", "큰길", True, [east, west], "b", "a", True, 20, 40]], file)
    road = enrich.Roads(path, stations).describe(37.5, 126.995)
    assert road["near"][0]["name"] == "큰길" and road["near"][0]["m"] <= 20
    first = road["drive"][0]
    assert (first["to"], first["peak"], first["offpeak"]) == ("삼성역", 1, 1)
    assert enrich.Roads(path, stations).describe(37.9, 127.0) is None


def test_bus_to_station_and_grouped_stops():
    stations = [{"name": n, "lat": 37.5, "lng": lng} for n, lng in (("가역", 127.03), ("나역", 127.06))]
    data = {
        "stops": [["집앞", 37.5, 127.0], ["집앞", 37.5003, 127.0], ["가역앞", 37.5, 127.03], ["나역앞", 37.5, 127.06]],
        "routes": [["1", 10, [0, 2, 3], [0, 12, 60]], ["2", None, [1, 0], [0, 1]], ["3", 4, [3, 2, 1], [0, 5, 10]]],
    }
    found = bus.Buses(data, stations, {"나역"}).describe(37.5, 127.0)
    assert found["stops"] == [{"name": "집앞", "no": None, "m": 0, "walk": 1, "routes": [
        {"name": "3", "every": 4}, {"name": "1", "every": 10}, {"name": "2", "every": None}]}]
    assert found["stations"] == [[0, 1 + 5 + 12 + 1, "1"]]  # 나역 is more than 45 minutes away
    assert bus.Buses(data, stations, set()).describe(37.6, 127.0) is None


def test_seoul_bus_filters_and_times():
    assert seoul_bus.minutes_along([(37.5, 127.0), (37.5, 127.01), (37.5, 127.03)], 30) == [0, 10, 30]
    assert seoul_bus.commuter("143") and not seoul_bus.commuter("N16") and not seoul_bus.commuter("8762퇴근")
    assert seoul_bus.runs_all_day("04:00", "00:10") and not seoul_bus.runs_all_day("03:50", "05:00")


def test_lines_with_intervals_only():
    down, up = (regular.trains("GTX-A", d, s, [("07:00", "07:20", 10)])
                for d, s in (("down", regular.GTX_NORTH), ("up", regular.reverse(regular.GTX_NORTH))))
    assert len(down) == 2 and down[1].stops[0] == ("운정중앙역", 430, 430)
    assert up[0].stops[1] == ("연신내역", 425.5, 426.25) and up[0].stops[-1][0] == "운정중앙역"

    names = [f"가{i}" for i in range(15)]
    def train(order, interval=None):
        listed = "+".join(f"{i:03}-{n}" for i, n in enumerate(order, 1))
        text = interval or "/".join(f"{i:03}-05:{30 + 2 * i}" for i in range(1, 15)) + "/015-:"
        arrives = interval or "001-:/" + "/".join(f"{i:03}-05:{30 + 2 * i:02}" for i in range(2, 15)) + "/015-06:00"
        return "Y1", "", "에버라인", "a", "b", "일반", "평일", listed, arrives, text, None, None, None
    trips = regular.everline([train(names), train(names[::-1]),
                              train(names, "운영시간 - 7:00 ~ 7:10  운행간격 - 5분")])
    assert len(trips) == 4 and trips[0].stops[0] == ("가0역", 420, 420) and trips[0].stops[-1] == ("가14역", 448, 448)
    evening = regular.everline([train(names), train(names[::-1]), train(names, "운영시간 - 17:00 ~ 17:08  운행간격 - 4분")])
    assert min(t.stops[0][1] for t in evening) == 340 and len(evening) == 2 * (8 + 40 + 80 + 2)


def test_incheon2_times_follow_the_average_speed():
    names = [f"나{i}" for i in range(27)]
    row = ("1", "", "인천지하철 2호선", "a", "b", "일반", "평일", ",".join(f"{i}-{n}" for i, n in enumerate(names)),
           "운행시격 2분30초~10분", "", "30", None, None)
    places = {f"나{i}역": (37 + i * 0.01, 127) for i in range(27)}
    first = regular.incheon2([row], places)[0]
    assert abs(first.stops[1][1] - 390 - 2.22) < 0.01


def test_incheon_and_gyeonggi_buses(tmp_path):
    route = {"on": "2026-12-23", "name": "7", "type": "일반버스", "every": 15}
    write_cache(f"{tmp_path}/tago-bus-info.jsonl.gz", {"23/A": route, "23/B": {**route, "every": None}})
    line = [["s1", "가", 37.9, 126.5], ["s2", "나", 37.5, 126.7], ["s3", "다", 37.51, 126.7], ["s4", "라", 37.53, 126.7]]
    write_cache(f"{tmp_path}/tago-bus-stops.jsonl.gz", {"23/A": {"on": "", "stops": line}})
    data = tago_bus.load(tmp_path, {"마을": 8, "광역": 20, "일반": 12})
    assert [s[0] for s in data["stops"]] == ["나", "다", "라"]  # 가 is 45 km away from the next stop
    (name, every, order, times), = data["routes"]
    assert (name, every, order) == ("7", 15, [0, 1, 2]) and abs(times[1] - 5.6) < 0.1
    assert data["complete"] is False
    both = build_bus.joined({**data, "others": {}}, data)
    assert both["routes"][1][2] == [3, 4, 5]
    assert tago_bus.speed_kind("직행좌석버스") == "광역" and tago_bus.speed_kind("마을버스") == "마을"
    assert not tago_bus.wanted({"routeno": "7000", "routetp": "공항리무진"})


def test_bus_routes_go_on_when_a_machine_cannot_reach_the_api(tmp_path):
    class Offline:
        def reachable(self):
            return True

        def items(self, *args, **kwargs):
            raise tago_bus.ApiError("no connection")

    result = tago_bus.collect(Offline(), tmp_path)
    assert tago_bus.outcome(*result) == {"added": False, "more": True}
    assert not list(tmp_path.iterdir())
    assert tago_bus.outcome(5, 3) == {"added": True, "more": True}
    assert tago_bus.outcome(5, 0) == {"added": True, "more": False}
    assert tago_bus.outcome(0, 3) == {"added": False, "more": False}


def test_trips_on_estimated_lines_are_marked():
    def line(name, *stops):
        return [Trip(("d", str(at)), name, "d", [(s, at + m, at + m) for s, m in stops]) for at in range(420, 900, 5)]

    trips = line("진짜", ("a", 0), ("b", 10)) + line("추정선", ("b", 0), ("c", 7)) + line("느린", ("b", 0), ("d", 5))
    out = rail_json("test", trips, {}, 1, dict.fromkeys("abcd", (37.5, 127.0)), {"추정선"})
    assert out["estimated"] == [[2], [2], [], []]


def stop_row(id_, name, number, lat, lng):
    return {"정류장번호": id_, "정류장명": name, "모바일단축번호": number, "위도": str(lat), "경도": str(lng)}


def test_official_stop_list():
    listed = stops.load([
        stop_row("GGB101", "집앞", "1002", 37.5, 127.001), stop_row("SEB101", "집앞", "01002", 37.5, 127.001),
        stop_row("SEB102", "다리(미정차)", "0", 37.5, 127.0), stop_row("GGB900", "집 앞", "1002", 37.5003, 127.001),
        stop_row("GGB103", "먼곳", "0", 37.52, 127.0), stop_row("ADB1", "안동", "1", 36.5, 128.8),
    ], log=lambda *_: None)
    assert listed == [["101", "집앞", "01002", 37.5, 127.001], ["103", "먼곳", None, 37.52, 127.0]]

    data = {"stops": [["집앞", 37.5, 127.001, "101"]], "routes": [["1", 10, [0], [0]]], "others": {"101": [["N1", 30]]}}
    buses = bus.Buses(data, [], set(), listed)
    assert buses.describe(37.5, 127.0)["stops"] == [{"name": "집앞", "no": "01002", "m": 88, "walk": 2, "routes": [
        {"name": "1", "every": 10}, {"name": "N1", "every": 30}]}]
    (far,) = buses.describe(37.51, 127.0)["stops"]  # none within 500 m, so the closest one at any rate
    assert far["name"] == "먼곳" and far["m"] == 1112 and far["routes"] is None
    assert buses.describe(37.7, 127.0) is None


def test_closest_station_uses_the_point_of_each_line():
    stations = [
        {"name": "가역", "lat": 37.5, "lng": 127.002, "lines": [
            {"name": "1호선", "lat": 37.5, "lng": 127.001}, {"name": "2호선", "lat": 37.5, "lng": 127.003}]},
        {"name": "나역", "lat": 37.6, "lng": 127.0, "lines": [{"name": "3호선"}]},
    ]
    near = closest_stations(37.5, 127.0, stations)
    assert near[0] == {"name": "가역", "line": "1호선", "lines": ["1호선", "2호선"], "m": 88}
    assert near[1]["name"] == "나역" and near[1]["m"] == 11119
    assert closest_stations(37.5, 127.0, [{**stations[1], "lines": []}])[0]["line"] is None


def test_stations_without_trains_by_day_keep_their_line():
    trips = build_trips(line("A", ["a", "b"], 1200, 60, 1))
    assert headways(trips)["a", "A"] == headways(trips)["b", "A"] == {"peak": None, "offpeak": None}

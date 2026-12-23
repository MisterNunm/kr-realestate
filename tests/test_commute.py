"""All stations, trains and roads here are made up."""

import gzip
import json
from datetime import time

import pytest

from pipeline.commute import enrich, national, seoul
from pipeline.commute.nearby import nearest_stations
from pipeline.commute.rail import build_trips, headways, parse_time, rail_json, travel_minutes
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
        Link("1", "큰길", True, [(0, 0), (1000, 0)]),
        Link("2", "작은길", False, [(1010, 0), (2010, 0)]),
        Link("3", "작은길", False, [(2010, 10), (1010, 10)]),
    ])
    costs = network.link_minutes({"1": 30, "2": 60})
    to_east = network.times_to(2010, 0, costs)
    assert network.drive(0, 0, costs, to_east) == 3
    assert network.drive(500, 0, costs, to_east) == 2
    to_west = network.times_to(0, 0, costs)
    assert network.drive(2010, 0, costs, to_west) is None
    assert network.drive(0, 5000, costs, to_east) is None
    assert network.near(500, 300) == [{"name": "큰길", "m": 300}]
    assert network.near(500, 5000) == []


def test_enrich_leaves_buildings_without_a_coordinate_empty(tmp_path):
    (tmp_path / "commute").mkdir()
    (tmp_path / "complexes").mkdir()
    (tmp_path / "commute" / "rail.json").write_text(json.dumps({"stations": [{"lat": 37.501, "lng": 127.0}]}))
    file = tmp_path / "complexes" / "11680.json"
    file.write_text(json.dumps({"complexes": [{"lat": 37.5, "lng": 127.0}, {"lat": None, "lng": None}]}))
    enrich.main(tmp_path)
    near, unknown = json.loads(file.read_text())["complexes"]
    assert near["commute"] == {"stations": [[0, 2]]}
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
    project = enrich.Transformer.from_crs(4326, 5181, always_xy=True).transform
    west, east = project(126.99, 37.5), project(127.03, 37.5)
    path = tmp_path / "roads.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as file:
        json.dump([["1", "큰길", True, [west, east], 20, 40], ["2", "큰길", True, [east, west], 20, None]], file)
    road = enrich.Roads(path, stations).describe(37.5, 126.995)
    assert road["near"][0]["name"] == "큰길" and road["near"][0]["m"] <= 20
    first = road["drive"][0]
    assert (first["to"], first["peak"], first["offpeak"]) == ("삼성역", 1, 1)
    assert enrich.Roads(path, stations).describe(37.9, 127.0) is None

"""All stations, trains and roads here are made up."""

import pytest

from pipeline.commute.nearby import nearest_stations
from pipeline.commute.rail import build_trips, headways, parse_time, rail_json, travel_minutes
from pipeline.commute.roads import Link, MainRoads, Network


def line(name, stations, first, every, count, hop=5):
    rows = []
    for n in range(count):
        for i, station in enumerate(stations):
            at = first + n * every + i * hop
            rows.append((f"{name}{n}", name, station, at if i else None, at if i < len(stations) - 1 else None))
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
    rows = [("x", "A", "a", None, 420), ("x", "A", "b", 425, 425), ("x", "A", "c", 425, 426), ("x", "A", "d", 430, None)]
    stations, minutes = travel_minutes(build_trips(rows), {}, 9, starts=[420])
    assert minutes[stations.index("a")][stations.index("d")] == 10


def test_headways_and_terminus():
    result = headways(build_trips(line("A", ["a", "b"], 360, 10, 60)))
    assert result["a", "A"] == {"peak": 10.0, "offpeak": 10.0}
    assert result["b", "A"] == {"peak": None, "offpeak": None}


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
    nodes = {"a": (0, 0), "b": (1000, 0), "c": (2000, 0)}
    links = [
        Link("1", "a", "b", 1000, "큰길", True, [(0, 0), (1000, 0)]),
        Link("2", "b", "c", 1000, "작은길", False, [(1000, 0), (2000, 0)]),
        Link("3", "c", "b", 1000, "작은길", False, [(2000, 0), (1000, 0)]),
    ]
    network = Network(links, nodes)
    to_c = network.minutes_to(network.index["c"], {"1": 30, "2": 60})
    assert to_c[network.index["a"]] == pytest.approx(3)
    to_b = network.minutes_to(network.index["b"], {"1": 30, "2": 60})
    assert to_b[network.index["c"]] == float("inf")
    assert network.nearest_node(0, 501) is None
    assert MainRoads(links).near(500, 300) == [{"name": "큰길", "m": 300}]

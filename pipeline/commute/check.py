"""Prints well-known trips from the built files, to compare with a map app by eye."""

import json
import sys

from .enrich import Roads

PLACES = ("잠실역", "노원역", "김포공항역", "사당역", "구파발역", "천호역", "온수역", "강남역", "삼성역", "종각역",
          "수원역", "인천역", "부평역", "동탄역", "정자역", "의정부역", "대화역", "평택역", "양평역(경의중앙선)")
RAIL = [("판교역", "강남역"), ("정자역", "강남역"), ("일산역", "종각역"), ("서현역", "삼성역"), ("검암역", "종각역"),
        ("장기역", "강남역"), ("소사역", "강남역"), ("남춘천역", "삼성역"), ("북한산우이역", "종각역"), ("잠실역", "강남역"),
        ("운정중앙역", "서울역"), ("동탄역", "강남역"), ("검단오류역", "종각역"), ("검단오류역", "운연역"),
        ("전대·에버랜드역", "강남역")]


def main(rail_path, roads_path):
    with open(rail_path, encoding="utf-8") as file:
        rail = json.load(file)
    index = {s["name"]: i for i, s in enumerate(rail["stations"])}
    for a, b in RAIL:
        print(f"rail {a} > {b}: {rail['minutes'][index[a]][index[b]]} min")
    for i, station in enumerate(rail["stations"]):
        reached = sum(m is not None for m in rail["minutes"][i])
        if reached < len(index) * 0.9:
            print(f"only {reached} stations can be reached from {station['name']}")
    roads = Roads(roads_path, rail["stations"])
    ranked = sorted({link.name for link in roads.network.links if not link.open and link.name})
    print(f"highways: {ranked[:60]}")
    for name in PLACES:
        if name not in index:
            continue
        station = rail["stations"][index[name]]
        road = roads.describe(station["lat"], station["lng"])
        if road is None:
            print(f"no road near {name}")
            continue
        times = ", ".join(f"{d['to']} {d['peak']}/{d['offpeak']}" for d in road["drive"])
        print(f"drive from {name} (peak/off-peak): {times}; near {[(n['name'], n['m']) for n in road['near']]}")


if __name__ == "__main__":
    main(*sys.argv[1:])

"""Prints the nearest stations and bus stops of a few well-known places, to compare with a map."""

import json
import re
import sys
from collections import Counter

from .bus import Buses
from .enrich import DESTINATIONS, read
from .nearby import closest_stations

PLACES = {
    "서울시청": (37.5663, 126.9779), "은마아파트": (37.4986, 127.0653), "인천시청": (37.4563, 126.7052),
    "수원시청": (37.2636, 127.0286), "성남시청": (37.4201, 127.1267), "부천시청": (37.5035, 126.7660),
    "용인시청": (37.2411, 127.1776), "일산동구청": (37.6587, 126.7730), "운천역": (37.8799, 126.7700),
}


def main(rail, bus, stops):
    with open(rail, encoding="utf-8") as file:
        rail = json.load(file)
    listed = read(stops)
    buses = Buses(read(bus), rail["stations"], DESTINATIONS, listed["stops"])
    print(rail["stations_basis"])
    known = sum(bool(buses.names.get(s[0])) for s in listed["stops"])
    print(f"stops collected {listed['date']}: {len(listed['stops'])}, {known} with a known route")
    for area, digits in (("서울", "1[0-2]"), ("인천", "1[67]"), ("경기", "2")):
        here = [s for s in listed["stops"] if re.match(digits, s[0])]
        print(f"{area}: {len(here)} stops, {sum(s[2] is None for s in here)} without a number, "
              f"{sum(bool(buses.names.get(s[0])) for s in here)} with a known route")
    print(Counter(s[0][:2] for s in listed["stops"]).most_common())
    print(f"other ids: {[s for s in listed['stops'] if not re.match('1[0-2]|1[67]|2', s[0])][::500]}")
    for name, (lat, lng) in PLACES.items():
        near = [(s["name"], s["line"], s["m"]) for s in closest_stations(lat, lng, rail["stations"])]
        found = buses.describe(lat, lng)
        print(f"place {name}: {near} | {[(s['name'], s['no'], s['m'], [r['name'] for r in s['routes'] or []][:6]) for s in found['stops']] if found else None}")


if __name__ == "__main__":
    main(*sys.argv[1:])

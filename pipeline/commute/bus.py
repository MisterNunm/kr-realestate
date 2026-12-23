"""Bus stops near a place, and rail stations reached with one bus.

Ride times are estimates: the operator's published time for the whole route, shared out
over the straight-line distance between its stops.
"""

import math
from collections import defaultdict

from .nearby import DETOUR, METRES_PER_MINUTE, metres

STOP_METRES = 500  # from a building
STATION_METRES = 250  # from a stop to a station
LONGEST_RIDE = 45
MAX_STOPS = 3
MAX_STATIONS = 8
CELL = 0.005  # degrees, about 500 m


def walk_minutes(away):
    return max(1, math.ceil(away * DETOUR / METRES_PER_MINUTE))


class Grid:
    """Finds points within a few hundred metres without looking at all of them."""

    def __init__(self, points):
        self.points = points
        self.cells = defaultdict(list)
        for i, (lat, lng) in enumerate(points):
            self.cells[int(lat / CELL), int(lng / CELL)].append(i)

    def within(self, lat, lng, limit):
        """[(metres, index)], nearest first."""
        reach = math.ceil(limit / 400)
        row, column = int(lat / CELL), int(lng / CELL)
        found = []
        for a in range(row - reach, row + reach + 1):
            for b in range(column - reach, column + reach + 1):
                for i in self.cells.get((a, b), ()):
                    away = metres(lat, lng, *self.points[i])
                    if away <= limit:
                        found.append((away, i))
        return sorted(found)


class Buses:
    """data: {"stops": [[name, lat, lng]], "routes": [[name, minutes between buses, [stop], [minutes from start]]]}"""

    def __init__(self, data, stations, always):
        """always names the stations to keep even when others are closer."""
        self.stops, self.routes = data["stops"], data["routes"]
        self.grid = Grid([(lat, lng) for _, lat, lng in self.stops])
        self.always = {i for i, s in enumerate(stations) if s["name"] in always}
        near = Grid([(s["lat"], s["lng"]) for s in stations])
        self.station_walks = [
            [(i, walk_minutes(away)) for away, i in near.within(lat, lng, STATION_METRES)] for _, lat, lng in self.stops
        ]
        self.calls = defaultdict(list)  # stop: [(route, position)]
        for r, (_, _, stops, _) in enumerate(self.routes):
            for position, stop in enumerate(stops):
                self.calls[stop].append((r, position))

    def describe(self, lat, lng):
        """{"stops", "stations"} for a place, or None without a stop within 500 m."""
        around = self.grid.within(lat, lng, STOP_METRES)
        around = [(away, stop) for away, stop in around if self.calls.get(stop)]
        if not around:
            return None
        best = {}
        for away, stop in around:
            for r, position in self.calls[stop]:
                name, every, stops, times = self.routes[r]
                if every is None:
                    continue
                boarded = walk_minutes(away) + every / 2
                for later in range(position + 1, len(stops)):
                    ride = times[later] - times[position]
                    if ride > LONGEST_RIDE:
                        break
                    for station, walk in self.station_walks[stops[later]]:
                        total = round(boarded + ride + walk)
                        if station not in best or total < best[station][0]:
                            best[station] = total, name
        ranked = sorted((minutes, station, name) for station, (minutes, name) in best.items())
        kept = ranked[:MAX_STATIONS] + [r for r in ranked[MAX_STATIONS:] if r[1] in self.always]
        return {
            "stops": self.nearest(around),
            "stations": [[station, minutes, name] for minutes, station, name in kept],
        }

    def nearest(self, around):
        """The closest stops. The two sides of a road share a name and count as one."""
        by_name = {}
        for away, stop in around:
            name = self.stops[stop][0]
            if name not in by_name and len(by_name) == MAX_STOPS:
                continue
            _, every = by_name.setdefault(name, (away, {}))
            for r, _ in self.calls[stop]:
                every.setdefault(*self.routes[r][:2])
        return [
            {"name": name, "walk": walk_minutes(away), "routes": [
                {"name": route, "every": minutes}
                for route, minutes in sorted(every.items(), key=lambda item: (item[1] is None, item[1], item[0]))
            ]} for name, (away, every) in by_name.items()
        ]

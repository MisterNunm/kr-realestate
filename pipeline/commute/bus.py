"""Bus stops near a place, and rail stations reached with one bus.

Ride times are estimates: the operator's published time for the whole route, shared out
over the straight-line distance between its stops.
"""

import math
from collections import defaultdict

from .nearby import DETOUR, METRES_PER_MINUTE, metres

STOP_METRES = 500  # from a building
FARTHER = (1000, 3000)  # searched only when there is no stop closer by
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
    """data: {"stops": [[name, lat, lng, id]], "routes": [[name, minutes between buses, [stop], [minutes from start]]],
    "others": {stop id: [[route name, minutes]]}, "complete": bool}

    others are night, airport and part-day buses, which are shown but not used for trips.
    complete is False while some routes have not been collected yet.
    listed is the official stop list, [[id, name, number, lat, lng]].
    """

    def __init__(self, data, stations, always, listed=None):
        """always names the stations to keep even when others are closer."""
        self.stops, self.routes = [(*stop, None)[:4] for stop in data["stops"]], data["routes"]
        self.complete = data.get("complete", False)
        self.grid = Grid([(lat, lng) for _, lat, lng, _ in self.stops])
        self.always = {i for i, s in enumerate(stations) if s["name"] in always}
        near = Grid([(s["lat"], s["lng"]) for s in stations])
        self.station_walks = [
            [(i, walk_minutes(away)) for away, i in near.within(lat, lng, STATION_METRES)] for _, lat, lng, _ in self.stops
        ]
        self.calls = defaultdict(list)  # stop: [(route, position)]
        self.names = defaultdict(dict)  # stop id: {route: minutes between buses}
        for r, (name, every, stops, _) in enumerate(self.routes):
            for position, stop in enumerate(stops):
                self.calls[stop].append((r, position))
                self.names[self.key(stop)].setdefault(name, every)
        for id_, others in data.get("others", {}).items():
            for name, every in others:
                self.names[id_].setdefault(name, every)
        self.listed = listed or [
            (self.key(i), name, None, lat, lng) for i, (name, lat, lng, _) in enumerate(self.stops) if i in self.calls]
        self.listed_grid = Grid([(lat, lng) for *_, lat, lng in self.listed])

    def key(self, stop):
        return self.stops[stop][3] or stop

    def describe(self, lat, lng):
        """{"stops", "stations"} for a place, or None where no stop is listed within 3 km."""
        stops = self.nearest(lat, lng)
        return {"stops": stops, "stations": self.trips(lat, lng)} if stops else None

    def trips(self, lat, lng):
        """[[station, minutes, route]] with one bus from a stop within 500 m."""
        around = [(away, stop) for away, stop in self.grid.within(lat, lng, STOP_METRES) if self.calls.get(stop)]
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
        return [[station, minutes, name] for minutes, station, name in kept]

    def nearest(self, lat, lng):
        """Up to 3 listed stops within 500 m, or the closest one if there are none.

        The two sides of a road share a name and count as one stop, with the number and the
        distance of the closer side. routes is None while it is not known whether a bus calls there.
        """
        for limit in (STOP_METRES, *FARTHER):
            around = self.listed_grid.within(lat, lng, limit)
            if around:
                break
        by_name = {}
        for away, i in around if limit == STOP_METRES else around[:1]:
            id_, name, number, *_ = self.listed[i]
            if name not in by_name and len(by_name) == MAX_STOPS:
                continue
            _, _, every = by_name.setdefault(name, (away, number, {}))
            for route, minutes in self.names.get(id_, {}).items():
                every.setdefault(route, minutes)
        return [
            {"name": name, "no": number, "m": round(away), "walk": walk_minutes(away), "routes": [
                {"name": route, "every": minutes}
                for route, minutes in sorted(every.items(), key=lambda item: (item[1] is None, item[1], item[0]))
            ] if every or self.complete else None} for name, (away, number, every) in by_name.items()
        ]

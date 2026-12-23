"""Nearest stations: measured straight-line distance, and an estimate on foot (x 1.3 at 4.8 km/h)."""

import math

DETOUR = 1.3
METRES_PER_MINUTE = 80
MAX_METRES = 2000
MAX_STATIONS = 4


def metres(lat1, lng1, lat2, lng2):
    x = math.radians(lng2 - lng1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371000 * math.hypot(x, math.radians(lat2 - lat1))


def nearest_stations(lat, lng, stations):
    """[[station index, walking minutes], ...], nearest first. Empty if none within 2 km."""
    near = []
    for i, station in enumerate(stations):
        away = metres(lat, lng, station["lat"], station["lng"])
        if away <= MAX_METRES:
            near.append((away, i))
    return [[i, max(1, math.ceil(d * DETOUR / METRES_PER_MINUTE))] for d, i in sorted(near)[:MAX_STATIONS]]


def closest_stations(lat, lng, stations, limit=3):
    """[{"name", "line", "lines", "m"}], nearest first, at any distance. m is the straight line to the
    listed point of the closest line, and line is that line."""
    found = []
    for station in stations:
        points = [(metres(lat, lng, l["lat"], l["lng"]), l["name"]) for l in station["lines"] if "lat" in l]
        first = station["lines"][0]["name"] if station["lines"] else None
        away, line = min(points, default=(metres(lat, lng, station["lat"], station["lng"]), first))
        found.append((away, station["name"], line, [l["name"] for l in station["lines"]]))
    return [{"name": name, "line": line, "lines": lines, "m": round(away)} for away, name, line, lines in sorted(found)[:limit]]

"""Nearest stations on foot. An estimate: straight line x 1.3 at 4.8 km/h."""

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

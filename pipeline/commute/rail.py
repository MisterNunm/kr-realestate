"""Station-to-station rail times from a train timetable.

Times are minutes after midnight. Trains after midnight count as 24:00 and later.
A platform is one line at one station. A trip is one train.
"""

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

SERVICE_DAY_STARTS = 3 * 60
MORNING_STARTS = range(7 * 60, 9 * 60, 10)  # 07:00 to 08:50
PEAK = (7 * 60, 9 * 60)
OFFPEAK = (10 * 60, 16 * 60)
LONGEST_JOURNEY = 240
UNREACHABLE = np.inf


@dataclass
class Trip:
    id: tuple
    line: str
    direction: str
    stops: list = field(default_factory=list)  # (station, arrival, departure)


def parse_time(text):
    """'07:05:30' or '0705' to minutes. Blank gives None."""
    text = (text or "").strip()
    if not text:
        return None
    if ":" in text:
        parts = [int(p) for p in text.split(":")]
    else:
        digits = text.zfill(6 if len(text) > 4 else 4)
        parts = [int(digits[i : i + 2]) for i in range(0, len(digits), 2)]
    minutes = parts[0] * 60 + parts[1] + (parts[2] / 60 if len(parts) > 2 else 0)
    return minutes + 24 * 60 if minutes < SERVICE_DAY_STARTS else minutes


def build_trips(rows):
    """Group ((direction, train), line, station, arrival, departure) rows into ordered trips.

    First stops have no arrival and last stops no departure. Rows with neither
    are dropped, as are trips left with fewer than two stops.
    """
    grouped = defaultdict(list)
    for trip_id, line, station, arrival, departure in rows:
        if arrival is None and departure is None:
            continue
        arrival = departure if arrival is None else arrival
        departure = arrival if departure is None else departure
        grouped[trip_id, line].append((station, arrival, max(arrival, departure)))
    trips = []
    for (trip_id, line), stops in grouped.items():
        stops.sort(key=lambda s: (s[1], s[2]))
        if len(stops) >= 2:
            trips.append(Trip(trip_id, line, trip_id[0], stops))
    return trips


def travel_minutes(trips, transfers, default_transfer, starts=MORNING_STARTS):
    """Average journey between all stations, from reaching the platform to arriving.

    The average is over the given start times, so waiting for the first train is
    included. transfers maps (station, from line, to line) to walking minutes.
    Returns (stations, whole-minute matrix with -1 where unreachable).
    """
    starts = np.array(list(starts), dtype=float)
    platforms = sorted({(s, t.line) for t in trips for s, _, _ in t.stops})
    platform_index = {p: i for i, p in enumerate(platforms)}
    stations = sorted({s for s, _ in platforms})
    station_index = {s: i for i, s in enumerate(stations)}
    lines_at = defaultdict(list)
    for station, line in platforms:
        lines_at[station].append(line)

    walks = {}
    for station, line in platforms:
        walks[platform_index[station, line]] = [
            (platform_index[station, other], transfers.get((station, line, other), default_transfer))
            for other in lines_at[station]
            if other != line
        ]

    first, last = starts.min(), starts.max() + LONGEST_JOURNEY
    connections = []
    for number, trip in enumerate(trips):
        for order, (here, there) in enumerate(zip(trip.stops, trip.stops[1:])):
            if first <= here[2] and there[1] <= last:
                connections.append((
                    here[2], there[1], number, order,
                    platform_index[here[0], trip.line], platform_index[there[0], trip.line],
                ))
    # Order within a trip breaks ties, so a zero-minute hop cannot come before the one feeding it.
    connections.sort(key=lambda c: (c[0], c[1], c[2], c[3]))

    samples = len(starts)
    best = np.full((len(platforms), len(stations) * samples), UNREACHABLE)
    for (station, _), i in platform_index.items():
        at = station_index[station] * samples
        best[i, at : at + samples] = starts

    aboard = {}
    for departs, arrives, trip, _, origin, target in connections:
        riding = best[origin] <= departs
        if trip in aboard:
            riding |= aboard[trip]
        aboard[trip] = riding
        reached = np.where(riding, arrives, UNREACHABLE)
        np.minimum(best[target], reached, out=best[target])
        for other, walk in walks[target]:
            np.minimum(best[other], reached + walk, out=best[other])

    minutes = np.full((len(stations), len(stations)), -1, dtype=int)
    begun = np.tile(starts, len(stations))
    for station, j in station_index.items():
        rows = [platform_index[station, line] for line in lines_at[station]]
        journey = (best[rows].min(axis=0) - begun).reshape(len(stations), samples)
        reachable = np.isfinite(journey).all(axis=1)
        minutes[reachable, j] = np.rint(journey[reachable].mean(axis=1))
    np.fill_diagonal(minutes, 0)
    return stations, minutes


def headways(trips):
    """Minutes between trains per (station, line): {'peak': n or None, 'offpeak': n or None}.

    The busier direction is reported. Express and local trains count together.
    """
    counts = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for trip in trips:
        for here in trip.stops:
            counts[here[0], trip.line]  # stations without trains in either period still get an entry
        for here in trip.stops[:-1]:
            for i, (begin, end) in enumerate((PEAK, OFFPEAK)):
                if begin <= here[2] < end:
                    counts[here[0], trip.line][trip.direction][i] += 1
    result = {}
    for platform, directions in counts.items():
        values = []
        for i, (begin, end) in enumerate((PEAK, OFFPEAK)):
            busiest = max((d[i] for d in directions.values()), default=0)
            values.append(round((end - begin) / busiest, 1) if busiest else None)
        result[platform] = {"peak": values[0], "offpeak": values[1]}
    return result


def beside(trips, names):
    """Each name with its line and neighbours, to help work out which station it is."""
    found = {}
    for trip in trips:
        stops = [s[0] for s in trip.stops]
        for i, name in enumerate(stops):
            if name in names and (name not in found or 0 < i < len(stops) - 1):
                found[name] = f"{trip.line}: {' > '.join(stops[max(0, i - 1):i + 2])}"
    return found


def resting_on(lines, trips, transfers, default_transfer, stations, minutes):
    """Per station, the stations whose time would be different without the given lines."""
    others, without = travel_minutes([t for t in trips if t.line not in lines], transfers, default_transfer)
    index = {station: i for i, station in enumerate(stations)}
    at = [index[station] for station in others]
    compared = np.full_like(minutes, -1)
    compared[np.ix_(at, at)] = without
    np.fill_diagonal(compared, 0)
    return [np.flatnonzero(row).tolist() for row in (compared != minutes) & (minutes >= 0)]


def rail_json(basis, trips, transfers, default_transfer, coordinates, estimated=()):
    """The data/commute/rail.json contract. Every station needs a coordinate.

    estimated names the lines whose times are not from a timetable.
    """
    stations, minutes = travel_minutes(trips, transfers, default_transfer)
    missing = [s for s in stations if s not in coordinates]
    if missing:
        raise ValueError(f"no coordinates for {len(missing)} stations: {beside(trips, missing)}")
    every = headways(trips)
    return {
        "basis": basis,
        "stations": [
            {
                "name": s,
                "lat": round(coordinates[s][0], 6),
                "lng": round(coordinates[s][1], 6),
                "lines": [{"name": line, **every[at, line]} for at, line in sorted(every) if at == s],
            }
            for s in stations
        ],
        "minutes": [[None if m < 0 else int(m) for m in row] for row in minutes],
        "estimated": resting_on(estimated, trips, transfers, default_transfer, stations, minutes),
    }

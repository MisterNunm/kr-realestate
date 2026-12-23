"""Trains of lines that publish how often they run instead of a timetable.

에버라인: station times of its timed trains and minutes between trains, both from the 국가철도공단 file.
    That file has no weekday trains before 17:00. The city announced those intervals (용인시, July 2020),
    and they add up to exactly the 256 train numbers the file skips.
인천2호선: station order and average speed including stops from the same file, minutes between trains from
    인천교통공사 (ictr.or.kr, timetable2.jsp). Times between stations are an estimate from the straight-line
    distance.
GTX-A: running times and morning intervals announced by 국토교통부 (운정중앙-서울역 in December 2024 and
    March 2025, 수서-동탄 in March and June 2024). The two sections are not connected yet.

Only trains that matter for the morning trips and the 10-16h intervals are made.
"""

import re

from .nearby import metres
from .national import listed_stations, listed_times
from .rail import Trip, parse_time
from .seoul import station_name

EVERLINE_PERIOD = re.compile(r"운영시간\s*-\s*(\d+:\d+)\s*~\s*(\d+:\d+)\s*운행간격\s*-\s*(\d+)분")
EVERLINE_BEFORE_17 = [("05:40", "07:00", 10), ("07:00", "09:00", 3), ("09:00", "17:00", 6)]
INCHEON2_PERIODS = [("06:30", "09:45", 3), ("09:45", "16:10", 6.2)]
ESTIMATED_LINES = {"인천2호선", "GTX-A"}
# Minutes from the first station: arrival, departure.
GTX_NORTH = [("운정중앙", 0, 0), ("킨텍스", 4, 4.5), ("대곡", 9, 9.5), ("연신내", 15.25, 16), ("서울역", 21.5, 21.5)]
GTX_SOUTH = [("수서", 0, 0), ("성남", 7, 7), ("구성", 14, 14), ("동탄", 21, 21)]
GTX_MORNING = ("06:30", "12:30")  # the interval outside the morning is not announced
GTX_NORTH_EVERY, GTX_SOUTH_EVERY = 6.25, 17


def trains(line, direction, stops, periods):
    """Trips that leave the first station regularly. periods: [(from, until, minutes between trains)]."""
    result = []
    for begin, end, every in periods:
        at, end = parse_time(begin), parse_time(end)
        while at < end:
            result.append(Trip((direction, f"{at:.2f}"), line, direction,
                               [(station_name(name, line), at + arrives, at + departs) for name, arrives, departs in stops]))
            at += every
    return result


def reverse(stops):
    total = stops[-1][1]
    return [(name, total - departs, total - arrives) for name, arrives, departs in reversed(stops)]


def both_ways(line, stops, periods):
    return trains(line, "down", stops, periods) + trains(line, "up", reverse(stops), periods)


def everline(rows):
    timed, periods = {}, set()
    for _, _, name, _, _, _, day, stop, arrives, departs, *_ in rows:
        if str(name).strip() != "에버라인" or not str(day).startswith("평일"):
            continue
        periods.update(EVERLINE_PERIOD.findall(str(departs)))
        stations, arrivals, departures = listed_stations(str(stop)), listed_times(arrives), listed_times(departs)
        if departures and len(stations) > len(timed.get(stations[0][1], ())):
            start = departures[stations[0][0]]
            timed[stations[0][1]] = [
                (station, arrivals.get(code, start) - start, departures.get(code, arrivals.get(code, start)) - start)
                for code, station in stations
            ]
    longest = max(map(len, timed.values()), default=0)
    ends = {name: stops for name, stops in timed.items() if len(stops) == longest}
    if len(ends) != 2 or longest < 15 or not periods:
        raise ValueError(f"에버라인 rows have changed: {[(n, len(s)) for n, s in timed.items()]}, {sorted(periods)}")
    periods = [(begin, end, int(every)) for begin, end, every in sorted(periods, key=lambda p: parse_time(p[0]))]
    if min(parse_time(begin) for begin, _, _ in periods) >= 17 * 60:
        periods = EVERLINE_BEFORE_17 + periods
    return [trip for name, stops in ends.items() for trip in trains("에버라인", name, stops, periods)]


def incheon2_stations(rows):
    """(stations in order, km/h including stops)"""
    stations, speed = [], None
    for _, _, name, _, _, _, day, stop, _, _, kmh, *_ in rows:
        if str(name).strip() == "인천지하철 2호선" and str(day).startswith("평일"):
            listed = [station for _, station in listed_stations(str(stop))]
            if len(listed) > len(stations):
                stations, speed = listed, float(kmh)
    if len(stations) != 27:
        raise ValueError(f"인천2호선 has {len(stations)} stations in the file, not 27")
    return stations, speed


def incheon2(rows, coordinates):
    stations, speed = incheon2_stations(rows)
    stops, away = [(stations[0], 0, 0)], 0
    for before, station in zip(stations, stations[1:]):
        a, b = (coordinates[station_name(n, "인천2호선")] for n in (before, station))
        away += metres(*a, *b)
        minutes = away / 1000 / speed * 60
        stops.append((station, minutes, minutes))
    return both_ways("인천2호선", stops, INCHEON2_PERIODS)


def gtx():
    return (both_ways("GTX-A", GTX_NORTH, [(*GTX_MORNING, GTX_NORTH_EVERY)])
            + both_ways("GTX-A", GTX_SOUTH, [(*GTX_MORNING, GTX_SOUTH_EVERY)]))


def without_unknown_intervals(result):
    """GTX-A trains outside the morning are not announced, so no interval is shown for them."""
    for station in result["stations"]:
        for line in station["lines"]:
            if line["name"] == "GTX-A":
                line["offpeak"] = None
    return result

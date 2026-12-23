"""Loads 전체_도시철도운행정보 from the 국가철도공단 rail portal, for lines not in the Seoul timetable.

The operators fill the same columns in different ways: one row per stop, or one row
per train with "001-05:30+002-05:32" style lists. Lines that give only a headway text
(인천2호선, most of 에버라인) have no usable times and are skipped, and GTX-A is not in the file.
"""

import re
import urllib.request
from collections import Counter, defaultdict
from statistics import median

from .rail import parse_time
from .seoul import station_name

URL = "https://data.kric.go.kr/rips/dataset/download.file?type=filedata&id=900&operation=1"

LINES = {
    "수인분당선": "수인분당선", "경의중앙선": "경의중앙선", "경춘선": "경춘선", "경강선": "경강선",
    "서해선": "서해선", "신분당선": "신분당선", "인천국제공항선": "공항철도", "김포골드라인": "김포골드라인",
    "인천지하철 1호선": "인천1호선", "의정부": "의정부경전철",
    "수도권 경량도시철도 우이신설선": "우이신설선", "수도권 경량도시철도 신림선": "신림선",
}
# 직통 runs from 서울역 to the airport with its own fare, so it is not a normal commute.
SKIP_TYPES = {"직통"}
STOP_TIME = re.compile(r"([A-Z]?\d+)[-+]\s*(\d{1,2}:\d{2}(?::\d{2})?)")


def download(path):
    with urllib.request.urlopen(URL, timeout=300) as response:
        path.write_bytes(response.read())


def sheet_rows(path):
    import openpyxl

    sheet = openpyxl.load_workbook(path, read_only=True).worksheets[0]
    yield from sheet.iter_rows(min_row=2, max_col=13, values_only=True)


def listed_times(text):
    return {code: parse_time(time) for code, time in STOP_TIME.findall(str(text or ""))}


def listed_stations(text):
    pairs = (part.split("-", 1) for part in re.split(r"[+,]", text) if "-" in part)
    return [(code.strip(), name.strip()) for code, name in pairs]


def clock(value):
    """Excel times come as time objects, a few as text."""
    return None if value is None else parse_time(str(value))


def weekday_rows(rows, log=print):
    """Rows for build_trips from every weekday train of LINES."""
    result, skipped = [], Counter()
    for number, _, name, first, last, kind, day, stop, arrives, departs, *_ in rows:
        line = LINES.get(str(name).strip())
        if not line or kind in SKIP_TYPES or not str(day).startswith("평일"):
            continue
        number, stop = str(number).strip(), str(stop)
        if "-" not in stop:
            digits = re.sub(r"\D", "", number)
            direction = "odd" if digits and int(digits[-1]) % 2 else "even"
            result.append(((direction, f"{number} {first} {last}"), line, station_name(stop, line),
                           clock(arrives), clock(departs)))
            continue
        stations = listed_stations(stop)
        arrivals, departures = listed_times(arrives), listed_times(departs)
        if not arrivals and not departures:
            skipped[line] += 1
            continue
        direction = "ascending" if stations[0][0] < stations[-1][0] else "descending"
        for code, station in stations:
            result.append(((direction, f"{number} {first} {last}"), line, station_name(station, line),
                           arrivals.get(code), departures.get(code)))
    if skipped:
        log(f"trains without times: {dict(skipped)}")
    return fill_last_stops(result)


def fill_last_stops(rows):
    """의정부경전철 gives no arrival at the last stop. Uses the opposite direction's time for that hop."""
    trains = defaultdict(list)
    for index, (train, line, *_) in enumerate(rows):
        trains[train, line].append(index)
    hops = defaultdict(list)
    for indexes in trains.values():
        for a, b in zip(indexes, indexes[1:]):
            leaves = rows[a][4] if rows[a][4] is not None else rows[a][3]
            reaches = rows[b][3] if rows[b][3] is not None else rows[b][4]
            if leaves is not None and reaches is not None:
                hops[rows[a][1], rows[a][2], rows[b][2]].append(reaches - leaves)
    for indexes in trains.values():
        if len(indexes) < 2:
            continue
        before, last = rows[indexes[-2]], rows[indexes[-1]]
        opposite = hops.get((last[1], last[2], before[2]))
        if last[3] is None and last[4] is None and before[4] is not None and opposite:
            rows[indexes[-1]] = (*last[:3], before[4] + median(opposite), None)
    return rows

"""Loads the 서울 road network and taxi speeds. All allow use without restriction.

OA-15060 서비스링크 보간점 정보: road lines
OA-15061 교통소통 표준링크 매핑정보: which national links make up each road line
OA-15059 소통 돌발 도로 분류 정보: road class by name
data.go.kr 15069020 전국 노드링크별 평균택시속도: average speed per national link and hour
"""

import csv
import gzip
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from statistics import harmonic_mean, mean

from .roads import Link

FILES = {"road_lines.xlsx": ("OA-15060", "3"), "road_links.xlsx": ("OA-15061", "4"), "road_classes.xlsx": ("OA-15059", "7")}
MAIN_CLASSES = {"도시고속도로", "주간선도로"}
# The file averages all days, and 서울 is slower in the evening than in the morning.
PEAK_HOURS = {"17", "18"}
OFFPEAK_HOURS = {"10", "11", "12", "13", "14", "15"}


def download(folder):
    for name, (dataset, number) in FILES.items():
        form = {"infId": dataset, "seqNo": "", "seq": number, "infSeq": "1"}
        request = urllib.request.Request(
            "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false",
            urllib.parse.urlencode(form).encode())
        with urllib.request.urlopen(request, timeout=110) as response:
            (folder / name).write_bytes(response.read())


def sheet(path):
    import openpyxl

    rows = openpyxl.load_workbook(path, read_only=True).worksheets[0].iter_rows(min_row=2, values_only=True)
    return [row for row in rows if row[0] is not None]


def read_speeds(path):
    """({link: {hour: km/h}}, {link: road name}) from rows of region, link, road name, hour, speed."""
    speeds, names = defaultdict(dict), {}
    with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        next(rows)
        for _, link, name, hour, speed in rows:
            speeds[link][hour] = float(speed)
            names[link] = name.strip()
    return speeds, names


def hourly_average(speeds):
    """{hour: mean km/h over links}, to check that the peak hours really are the slow ones."""
    by_hour = defaultdict(list)
    for hours in speeds.values():
        for hour, speed in hours.items():
            if speed > 0:
                by_hour[hour].append(speed)
    return {hour: round(mean(values), 1) for hour, values in sorted(by_hour.items())}


def load(folder, speeds, names):
    """(links, {"peak": {link: km/h}, "offpeak": {link: km/h}})"""
    lines = defaultdict(list)
    for link, order, x, y in sheet(folder / "road_lines.xlsx"):
        lines[str(link)].append((order, x, y))
    parts = defaultdict(list)
    for link, _, national in sheet(folder / "road_links.xlsx"):
        parts[str(link)].append(str(national))
    classes = {name: kind for _, name, _, kind in sheet(folder / "road_classes.xlsx")}

    links, by_period = [], {"peak": {}, "offpeak": {}}
    for link, points in lines.items():
        if len(points) < 2:
            continue
        found = Counter(names[p] for p in parts[link] if names.get(p))
        name = found.most_common(1)[0][0] if found else ""
        links.append(Link(link, name, classes.get(name) in MAIN_CLASSES, [(x, y) for _, x, y in sorted(points)]))
        for period, hours in (("peak", PEAK_HOURS), ("offpeak", OFFPEAK_HOURS)):
            averages = []
            for part in parts[link]:
                values = [v for hour, v in speeds.get(part, {}).items() if hour in hours and v > 0]
                if values:
                    averages.append(mean(values))
            if averages:
                by_period[period][link] = harmonic_mean(averages)
    return links, by_period

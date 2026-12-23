"""Loads the 서울 열린데이터광장 rail files. All three allow use without restriction.

OA-22522 서울교통공사 도시철도열차운행시각표: every train on lines 1 to 9
OA-22521 서울교통공사 수도권 도시철도 환승 데이터: transfer walking times
OA-21232 서울시 역사마스터 정보: station coordinates
"""

import csv
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from statistics import mean, median

from .rail import parse_time

DOWNLOADS = {
    "timetable.csv": ("https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false",
                      {"infId": "OA-22522", "seqNo": "", "seq": "1", "infSeq": "2"}),
    "transfers.csv": ("https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false",
                      {"infId": "OA-22521", "seqNo": "", "seq": "1", "infSeq": "2"}),
    "stations.csv": ("https://datafile.seoul.go.kr/bigfile/iot/sheet/csv/download.do",
                     {"srvType": "S", "infId": "OA-21232", "serviceKind": "1", "pageNo": "1",
                      "gridTotalCnt": "1000", "ssUserId": "SAMPLE_VIEW", "strWhere": "",
                      "strOrderby": "BLDN_ID DESC"}),
}

# Line names in the station file, by the line passengers know. Others are kept as they are.
SECTIONS = {
    "1호선": ["1호선", "경부선", "경원선", "경인선", "장항선"],
    "2호선": ["2호선"],
    "3호선": ["3호선", "일산선"],
    "4호선": ["4호선", "과천선", "안산선", "진접선"],
    "5호선": ["5호선"],
    "6호선": ["6호선"],
    "7호선": ["7호선", "7호선(인천)"],
    "8호선": ["8호선", "별내선"],
    "9호선": ["9호선", "9호선(연장)"],
    "경의중앙선": ["경의중앙선", "중앙선"],
    "수인분당선": ["분당선", "수인선"],
    "신분당선": ["신분당선", "신분당선(연장)", "신분당선(연장2)"],
    "공항철도": ["공항철도1호선"],
    "의정부경전철": ["의정부선"],
    "에버라인": ["에버라인선"],
    "GTX-A": ["수도권 광역급행철도"],
}
LINE_OF_SECTION = {section: line for line, sections in SECTIONS.items() for section in sections}

# One station with two names, and stations renamed since the coordinate file was made.
SAME_STATION = {
    "총신대입구": "총신대입구(이수)", "이수": "총신대입구(이수)",
}
# Shortened names in the national timetable, worked out from the stations on either side.
SHORT_NAMES = {
    "서울": "서울역", "신인천": "인천", "신판교": "판교", "신이매": "이매", "경광주": "경기광주",
    "도예촌": "신둔도예촌", "세종릉": "세종대왕릉", "항공대": "한국항공대", "디엠시": "디지털미디어시티",
    "1양원": "양원", "1양정": "양정", "효창공": "효창공원앞", "홍대입": "홍대입구", "평내호": "평내호평",
    "신김포": "김포공항", "부천종": "부천종합운동장", "신소사": "소사", "시흥대": "시흥대야",
    "신신천": "신천", "신신현": "신현", "시흥청": "시흥시청", "시흥능": "시흥능곡", "신초지": "초지",
    "센럴파크": "센트럴파크", "대모산": "대모산입구", "강남구": "강남구청", "로데오": "압구정로데오",
    "매탄권": "매탄권선", "수원시": "수원시청", "신수원": "수원", "신길온": "신길온천",
    "소래포": "소래포구", "인천논": "인천논현", "남동인": "남동인더스파크",
}
FORMER_NAMES = {"자양": "뚝섬유원지", "평택지제": "지제", "시우": "원곡", "한국항공대": "화전",
                "운정중앙": "운정", "용인중앙시장": "운동장·송담대"}
# Different stations that share a name. The key is the less central one.
SPLIT = {("양평", "경의중앙선"): "양평(경의중앙선)", ("신촌", "경의중앙선"): "신촌(경의중앙선)"}


def download(folder):
    for name, (url, form) in DOWNLOADS.items():
        request = urllib.request.Request(url, urllib.parse.urlencode(form).encode())
        with urllib.request.urlopen(request, timeout=110) as response:
            (folder / name).write_bytes(response.read())


def read(path, encoding):
    with open(path, encoding=encoding, newline="") as file:
        yield from csv.DictReader(file)


def plain(name):
    return re.sub(r"\(.*?\)", "", name).replace(".", "·").strip()


def station_name(name, line):
    name = SHORT_NAMES.get(plain(name), plain(name))
    name = SPLIT.get((name, line)) or SAME_STATION.get(name, name)
    return name if name.endswith("역") else name + "역"


def line_name(text):
    """Line names in the transfer file to the names shown on the page."""
    if text.isdigit():
        return f"{text}호선"
    return {"경의선": "경의중앙선", "인천1": "인천1호선", "우이신설경전철": "우이신설선"}.get(text, text)


def weekday_rows(path):
    """Rows for build_trips. 00:00:00 means no time: trains at midnight are written 24:00:00."""
    for row in read(path, "utf-8-sig"):
        if row["WEEKTAG"] != "DAY":
            continue
        line = line_name(row["LINE"])
        arrives, departs = (None if row[k] == "00:00:00" else parse_time(row[k]) for k in ("STT", "EDT"))
        yield (row["INOUTTAG"], row["TRAIN_NO"]), line, station_name(row["STATION_NM"], line), arrives, departs


def transfer_minutes(path):
    """Median walk per (station, from line, to line) over all car positions, and the overall median.

    A transfer listed in one direction only is used for both.
    """
    seen = defaultdict(list)
    for row in read(path, "cp949"):
        if not row["소요시간"]:
            continue
        minutes, seconds = row["소요시간"].split(":")
        origin, target = line_name(row["환승시작 호선"]), line_name(row["환승종료 호선"])
        seen[station_name(row["환승시작역"], origin), origin, target].append(int(minutes) + int(seconds) / 60)
    walks = {key: median(values) for key, values in seen.items()}
    for (station, origin, target), minutes in list(walks.items()):
        walks.setdefault((station, target, origin), minutes)
    return walks, median(walks.values())


def listed_points(path):
    """{(name, line): (lat, lng)} as in the station file, also under new names."""
    listed = {}
    for row in read(path, "cp949"):
        line = LINE_OF_SECTION.get(row["호선"], row["호선"])
        listed[plain(row["역사명"]), line] = float(row["위도"]), float(row["경도"])
    for new, old in FORMER_NAMES.items():
        for (name, line), point in list(listed.items()):
            if name == old:
                listed.setdefault((new, line), point)
    return listed


def line_points(path):
    """{(station, line): (lat, lng)}"""
    return {(station_name(name, line), line): point for (name, line), point in listed_points(path).items()}


def station_coordinates(path, platforms):
    """(lat, lng) per station, averaged over its lines. platforms is a set of (station, line)."""
    listed = listed_points(path)
    found, elsewhere = defaultdict(list), defaultdict(list)
    for (name, line), point in listed.items():
        station = station_name(name, line)
        (found if (station, line) in platforms else elsewhere)[station].append(point)
    for station, _ in platforms:
        if station not in found and station in elsewhere:  # listed under another line only, such as 회기
            found[station] = elsewhere[station]
    return {station: (mean(p[0] for p in points), mean(p[1] for p in points)) for station, points in found.items()}

"""Loads 표준노드링크 (the national road network) and average taxi speeds for 수도권.

Both are listed without usage restrictions. its.go.kr, which publishes the road network,
does not answer GitHub, so the December 2026 file comes from a copy in another public
repository. The checksum makes sure it stays the file that was checked.
Speeds: data.go.kr 15069020 전국 노드링크별 평균택시속도, per link and hour.
"""

import csv
import gzip
import hashlib
import io
import urllib.request
import zipfile
from collections import defaultdict
from statistics import mean, median

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from .roads import Link

ROADS_URL = ("https://github.com/mapsmithlab/durumap/releases/download/"
             "nodelink-20261221/2026-12-17.NODELINKDATA.zip")
ROADS_SHA256 = "bd2f74233563713b143c037eb5b948ff3e2c7763e523c025063d212946381d28"
SPEEDS = "15069020"
REGIONS = ("서울", "인천", "경기")

HIGHWAYS = {"101", "102"}  # 고속국도, 도시고속국도
NATIONAL_ROAD = "103"  # 일반국도
WIDE_LANES = 3  # in one direction
# Link ids start with a 3-digit area number: 서울, 인천 (its western districts were renumbered in
# 2026) and 경기, checked against the map.
AREAS = {str(n) for n in (*range(100, 125), *range(161, 175), *range(200, 246))}
# The speed file still has the numbers from before that.
RENUMBERED = {"161", "162", "168", "171", "172", "173", "174"}
NO_SPEEDS = {"242", "243", "244", "245"}  # 부천 and 용인, which the speed file leaves out
# 서울 is slowest from 17:00 to 19:00. The file averages all days of the week.
PERIODS = {"peak": {"17", "18"}, "offpeak": {"10", "11", "12", "13", "14", "15"}}


def download_roads(path):
    with urllib.request.urlopen(ROADS_URL, timeout=300) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != ROADS_SHA256:
        raise RuntimeError("the road file is not the one that was checked")
    path.write_bytes(raw)


def download_speeds(path):
    """Keeps the 수도권 rows of the nationwide hourly file, which is about 575 MB."""
    from buildings.sources import portal_file

    _, raw = portal_file(SPEEDS)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        # The archive repeats the same file.
        biggest = max(archive.infolist(), key=lambda item: item.file_size)
        with archive.open(biggest) as probe:
            encoding = "utf-8-sig" if probe.read(3) == b"\xef\xbb\xbf" else "cp949"
        with archive.open(biggest) as source, gzip.open(path, "wt", encoding="utf-8", newline="") as out:
            rows = csv.reader(io.TextIOWrapper(source, encoding=encoding, newline=""))
            writer = csv.writer(out)
            header = next(rows)
            if header != ["지역", "링크아이디", "도로명", "시간대별", "평균속도"]:
                raise ValueError(f"unexpected columns: {header}")
            writer.writerow(header)
            writer.writerows(row for row in rows if row[0].startswith(REGIONS))


def read_speeds(path):
    """({link: {"peak": km/h, "offpeak": km/h}} without links that miss either, {link: road name})"""
    hours, names = defaultdict(lambda: defaultdict(list)), {}
    with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        next(rows)
        for _, link, name, hour, speed in rows:
            names[link] = name.strip()
            for period, wanted in PERIODS.items():
                if hour in wanted and float(speed) > 0:
                    hours[link][period].append(float(speed))
    speeds = {link: {p: mean(v) for p, v in found.items()} for link, found in hours.items() if len(found) == len(PERIODS)}
    return speeds, names


def road_records(path):
    """(attributes, points) of every link in the zip."""
    import shapefile

    with zipfile.ZipFile(path) as archive:
        parts = {ext: io.BytesIO(archive.read(f"MOCT_LINK.{ext}")) for ext in ("shp", "shx", "dbf")}
    reader = shapefile.Reader(**parts, encoding="cp949", encodingErrors="replace")
    for number, record in enumerate(reader.iterRecords()):
        yield record, lambda number=number: reader.shape(number).points


def road_of(id_, name):
    """(district, road name), or None for a road without a name."""
    district = "인천 서부" if id_[:3] in RENUMBERED else id_[:3]
    return (district, name) if name and name != "-" else None


def usual_speeds(speeds, group):
    """Median speeds per group(link), leaving out links whose group is None."""
    found = defaultdict(list)
    for id_, speed in speeds.items():
        found[group(id_)].append(speed)
    return {key: {p: median(s[p] for s in values) for p in PERIODS} for key, values in found.items() if key is not None}


def load(records, speeds, names):
    """(links, {link: speeds}, ids that have their own speed) for 수도권.

    About half of the links, mostly the short pieces inside junctions, have no published
    speed, and without them no road connects to the next. They get the median speed of the
    same road in the same district, or else of their road rank in 수도권. The speed file
    leaves out 부천 and 용인, so everything there goes by road rank.
    """
    links, ranks = [], {}
    for record, points in records:
        id_, rank, name = record["LINK_ID"], record["ROAD_RANK"], record["ROAD_NAME"].strip()
        if id_[:3] not in AREAS:
            continue
        ranks[id_] = rank
        links.append(Link(
            id_, "" if name == "-" else name,
            main=rank in HIGHWAYS or rank == NATIONAL_ROAD or record["LANES"] >= WIDE_LANES,
            points=[(round(x), round(y)) for x, y in points()],
            start=record["F_NODE"], end=record["T_NODE"], open=rank not in HIGHWAYS,
        ))
    known = {id_ for id_ in ranks if id_ in speeds}
    by_road = usual_speeds(speeds, lambda id_: road_of(id_, names.get(id_)))
    by_rank = usual_speeds({id_: speeds[id_] for id_ in known}, ranks.get)
    overall = {p: median(speeds[id_][p] for id_ in known) for p in PERIODS}
    filled = {
        link.id: speeds.get(link.id) or by_road.get(road_of(link.id, link.name)) or by_rank.get(ranks[link.id], overall)
        for link in links
    }
    return links, filled, known


def largest_connected(links):
    """Drops links that cannot reach, or be reached from, the main body of the network."""
    names, nodes = np.unique([n for link in links for n in (link.start, link.end)], return_inverse=True)
    starts, ends = nodes[0::2], nodes[1::2]
    graph = coo_matrix((np.ones(len(links)), (starts, ends)), shape=(len(names), len(names)))
    _, group = connected_components(graph, directed=True, connection="strong")
    largest = np.bincount(group).argmax()
    return [link for link, a, b in zip(links, starts, ends) if group[a] == largest and group[b] == largest]

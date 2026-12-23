"""Coordinates by lot and by road address, for 단지 that no 단지 list locates."""

import collections
import csv
import gzip
import io
import json
import math
import os
import zipfile

from .match import split_address
from .regions import SIDO, group


class Places:
    """Average point of everything known at one lot or one road address."""

    def __init__(self):
        self.points = {}

    @classmethod
    def load(cls, path, name):
        """The saved points, if they were made from the file called `name`."""
        if not os.path.exists(path):
            return None
        with gzip.open(path, "rt", encoding="utf-8") as file:
            if json.loads(next(file)) != name:
                return None
            places = cls()
            for line in file:
                area, dong, jibun, lat, lng = json.loads(line)
                places.points[area, dong, jibun] = [lat, lng, 1]
        return places

    def save(self, path, name):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with gzip.open(path, "wt", encoding="utf-8") as file:
            file.write(json.dumps(name, ensure_ascii=False) + "\n")
            for key, (lat, lng, count) in self.points.items():
                row = [*key, round(lat / count, 7), round(lng / count, 7)]
                file.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    def add(self, key, lat, lng):
        old = self.points.get(key)
        if old is None:
            self.points[key] = [lat, lng, 1]
        elif abs(old[0] / old[2] - lat) < 0.01 and abs(old[1] / old[2] - lng) < 0.01:
            old[0] += lat
            old[1] += lng
            old[2] += 1

    def find(self, record):
        area = group(record["region"])
        for key in ((area, "road", record["road"]), (area, record["dong"], record["jibun"])):
            if key[2] and key in self.points:
                lat, lng, count = self.points[key]
                return round(lat / count, 7), round(lng / count, 7)
        return None

    def keep(self, records):
        """Forget every road address that none of the records has."""
        wanted = {(group(r["region"]), "road", r["road"]) for r in records if r["road"]}
        self.points = {key: point for key, point in self.points.items() if key in wanted}

    def apply(self, records, only=("apt",), source="official", replace=lambda old, new: False):
        """Fill missing points. `replace` decides whether a new point beats an old one."""
        found = collections.Counter()
        for record in records:
            if record["type"] in only:
                point = self.find(record)
                old = (record["lat"], record["lng"]) if record["lat"] else None
                if point and (not old or replace(old, point)):
                    record["lat"], record["lng"] = point
                    record["point"] = source
                    found[record["region"][:2]] += 1
        return dict(found)


def apply_same_address(records):
    """A record without a point takes that of a record with the same road address in the same 동.

    These are 단지 on two lots, and deals filed under the 시군구 next door.
    """
    known = {}
    for record in records:
        if record["lat"] and record["road"]:
            known.setdefault((record["region"][:2], record["dong"], record["road"]), record)
    count = 0
    for record in records:
        same = not record["lat"] and known.get((record["region"][:2], record["dong"], record["road"]))
        if same:
            record.update(lat=same["lat"], lng=same["lng"], point=same["point"])
            count += 1
    return count


def metres(a, b):
    return math.hypot((a[0] - b[0]) * 111_000, (a[1] - b[1]) * 88_000)


def in_area(lat, lng):
    return 36.8 < lat < 38.4 and 124.5 < lng < 127.95


def text_lines(archive, name):
    """Yield decoded lines of a zip member that may be UTF-8 or CP949."""
    with archive.open(name) as file:
        head = file.read(200_000)
    try:
        head.decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError as error:
        encoding = "utf-8-sig" if error.start > len(head) - 4 else "cp949"
    return io.TextIOWrapper(archive.open(name), encoding=encoding, errors="replace", newline="")


def add_shops(places, zipped):
    """소상공인시장진흥공단 상가(상권)정보: every shop with its lot, road address and point."""
    archive = zipfile.ZipFile(io.BytesIO(zipped))
    used = 0
    for name in archive.namelist():
        if not name.lower().endswith(".csv"):
            continue
        for row in csv.DictReader(text_lines(archive, name)):
            code = row["시군구코드"]
            if code[:2] not in SIDO:
                continue
            try:
                lat, lng = float(row["위도"]), float(row["경도"])
            except ValueError:
                continue
            if not in_area(lat, lng):
                continue
            used += 1
            area = group(code)
            _, dong, jibun = split_address(row["지번주소"])
            if jibun:
                places.add((area, dong, jibun), lat, lng)
            road = row["도로명"].split()
            if road and row["건물본번지"]:
                number = row["건물본번지"] + (f"-{row['건물부번지']}" if row["건물부번지"].strip("0 ") else "")
                places.add((area, "road", f"{road[-1]} {number}"), lat, lng)
    return used


# 도로명주소 위치정보요약DB, one line per entrance, separated by "|".
ENTRANCE = ("시군구코드 출입구일련번호 법정동코드 시도명 시군구명 읍면동명 도로명코드 도로명 지하여부 건물본번 "
            "건물부번 건물명 우편번호 건물용도분류명 건물군여부 관할행정동 X좌표 Y좌표").split()


def add_address_files(places, paths):
    """Read 위치정보요약DB zip or txt files. Needs pyproj.

    The layout is that of the ministry's PDF of 2024-03-31. A file that does not look
    like it stops the run. Buildings that are not public have no point and are skipped.
    """
    import pyproj

    to_wgs = pyproj.Transformer.from_crs(5179, 4326, always_xy=True).transform
    used = 0
    for path in paths:
        if path.lower().endswith(".zip"):
            archive = zipfile.ZipFile(path)
            streams = [text_lines(archive, n) for n in archive.namelist() if n.lower().endswith(".txt")]
        else:
            with open(path, "rb") as file:
                raw = file.read()
            streams = [io.StringIO(raw.decode("cp949", errors="replace"))]
        before = used
        for stream in streams:
            keys, xs, ys = [], [], []
            for line in stream:
                cells = line.rstrip("\r\n").split("|")
                if len(cells) != len(ENTRANCE) or cells[0][:2] not in SIDO:
                    continue
                row = dict(zip(ENTRANCE, cells))
                try:
                    x, y = float(row["X좌표"]), float(row["Y좌표"])
                except ValueError:
                    continue
                number = row["건물본번"] + (f"-{row['건물부번']}" if row["건물부번"].strip("0 ") else "")
                keys.append((group(row["시군구코드"]), "road", f"{row['도로명']} {number}"))
                xs.append(x)
                ys.append(y)
            if keys:
                for key, lng, lat in zip(keys, *to_wgs(xs, ys)):
                    if in_area(lat, lng):
                        places.add(key, lat, lng)
                        used += 1
        if used == before:
            raise RuntimeError(f"{path}: no usable line. Expected 18 columns separated by '|': {ENTRANCE}")
        print(f"{path}: {used - before} entrances")
    return used

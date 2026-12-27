"""What the deals say about buildings: records for those without a list entry, and their road addresses."""

import collections
import glob
import gzip
import json

from collector.api import NAME_FIELD

from .enrich import Index
from .match import norm, number
from .regions import OLD, group

Building = collections.namedtuple("Building", "region dong jibun name built road")


def road_address(item):
    """'가상로 59-2' of a deal, or None. 매매 and 전월세 spell the fields differently."""
    low = {key.lower(): value for key, value in item.items() if key.lower().startswith("roadnm")}
    street, main, side = low.get("roadnm"), number(low.get("roadnmbonbun")), number(low.get("roadnmbubun"))
    if not street or not main:
        return None
    return f"{street.split()[0]} {main}" + (f"-{side}" if side else "")


def read(folder, kind, *patterns):
    """Count the deals per building."""
    buildings = collections.Counter()
    for path in sorted(p for pattern in patterns for p in glob.glob(f"{folder}/{pattern}.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as file:
            for month in map(json.loads, file):
                for item in month["items"]:
                    if item.get("jibun") and item.get("umdNm") and item.get(NAME_FIELD[kind]):
                        buildings[Building(month["region"], item["umdNm"], item["jibun"], item[NAME_FIELD[kind]],
                                           number(item.get("buildYear")), road_address(item))] += 1
    return buildings


def current_bjd(folder, *patterns):
    """Read current 10-digit 법정동 codes from trade deals (excluding replaced 2026 codes)."""
    by_lot, by_dong = {}, collections.defaultdict(set)
    for path in sorted(p for pattern in patterns for p in glob.glob(f"{folder}/{pattern}.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as file:
            for month in map(json.loads, file):
                for item in month["items"]:
                    sgg, umd, dong = item.get("sggCd") or "", item.get("umdCd") or "", item.get("umdNm") or ""
                    if len(sgg) == 5 and len(umd) == 5 and dong and sgg not in OLD:
                        code = sgg + umd
                        place = group(sgg), dong
                        by_dong[place].add(code)
                        if item.get("jibun"):
                            by_lot[*place, item["jibun"]] = code
    return by_lot, by_dong


def update_bjd(records, by_lot, by_dong, kapt_listed=()):
    """Replace pre-2026 bjd codes in records using deal lot/dong maps and K-apt list codes."""
    merged_dong = {place: set(codes) for place, codes in by_dong.items()}
    for item in kapt_listed:
        code = str(item.get("bjdCode") or "")
        dong = " ".join(filter(None, (item.get("as3"), item.get("as4"))))
        if len(code) == 10 and dong and code[:5] not in OLD:
            merged_dong.setdefault((group(code[:5]), dong), set()).add(code)
    updated = 0
    for record in records:
        if (record.get("bjd") or "")[:5] not in OLD:
            continue
        place = group(record["region"]), record["dong"]
        new_bjd = by_lot.get((*place, record["jibun"])) if record.get("jibun") else None
        if not new_bjd:
            codes = merged_dong.get(place)
            if codes and len(codes) == 1:
                new_bjd = next(iter(codes))
        if new_bjd:
            record["bjd"] = new_bjd
            updated += 1
    return updated


def records(buildings, kind, known, key):
    """One record per key(name) and lot. `known` records supply the 법정동코드 of each 동."""
    codes = {(group(r["region"]), r["dong"]): r["bjd"] for r in known if r["bjd"]}
    found = {}
    for b, count in buildings.items():
        names, years, roads = found.setdefault((b.region, b.dong, b.jibun, key(b.name)),
                                               [collections.Counter() for _ in range(3)])
        names[b.name] += count
        years[b.built] += count
        if b.road:
            roads[b.road] += count
    return [{
        "source_id": None, "region": region, "gu": None, "dong": dong, "jibun": jibun,
        "bjd": codes.get((group(region), dong)), "road": max(roads, key=roads.get, default=None), "type": kind,
        "names": [name for name, _ in names.most_common()], "built": years.most_common(1)[0][0],
        "units": None, "lat": None, "lng": None, "parking": None, "school": None,
    } for (region, dong, jibun, _), (names, years, roads) in sorted(found.items(), key=lambda pair: pair[0])]


def new_apartments(buildings, known):
    """아파트 with a deal that no record fits, mostly 단지 newer than the 단지 식별정보 file.

    Two names on one lot stay two records, so neither gets the 주차 of the whole lot.
    """
    index = Index(known)
    return [r for r in records(buildings, "apt", known, norm)
            if not any(index.known(r["region"], {**r, "name": n}) for n in r["names"])]

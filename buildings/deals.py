"""What the deals say about buildings: records for those without a list entry, and road codes."""

import collections
import glob
import gzip
import json

from collector.api import NAME_FIELD

from .enrich import Index
from .match import norm, number
from .regions import group

Building = collections.namedtuple("Building", "region dong jibun name built address")


def road_codes(item):
    """'도로명코드 지하여부 본번 부번' of a deal, or None. 매매 and 전월세 spell the fields differently."""
    low = {key.lower(): value for key, value in item.items() if key.lower().startswith("roadnm")}
    area, road, main = low.get("roadnmsggcd"), low.get("roadnmcd"), number(low.get("roadnmbonbun"))
    if not (area and road and main):
        return None
    return f"{area}{road.zfill(7)} {low.get('roadnmbcd') or 0} {main} {number(low.get('roadnmbubun')) or 0}"


def read(folder, kind, *patterns):
    """Count the deals per building. Also return the 법정동코드 of each (시군구, 동)."""
    buildings, dongs = collections.Counter(), {}
    for path in sorted(p for pattern in patterns for p in glob.glob(f"{folder}/{pattern}.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as file:
            for month in map(json.loads, file):
                for item in month["items"]:
                    if not (item.get("jibun") and item.get("umdNm") and item.get(NAME_FIELD[kind])):
                        continue
                    buildings[Building(month["region"], item["umdNm"], item["jibun"], item[NAME_FIELD[kind]],
                                       number(item.get("buildYear")), road_codes(item))] += 1
                    if item.get("sggCd") and item.get("umdCd"):
                        dongs[month["region"], item["umdNm"]] = item["sggCd"] + item["umdCd"]
    return buildings, dongs


def apartments(folder, year):
    return read(folder, "apt", "apt-trade-*", f"apt-rent-*-{year}")


def records(buildings, kind, known, key):
    """One record per key(name) and lot. `known` records supply the 법정동코드 of each 동."""
    codes = {(group(r["region"]), r["dong"]): r["bjd"] for r in known if r["bjd"]}
    found = {}
    for b, count in buildings.items():
        names, years = found.setdefault((b.region, b.dong, b.jibun, key(b.name)),
                                        (collections.Counter(), collections.Counter()))
        names[b.name] += count
        years[b.built] += count
    return [{
        "source_id": None, "region": region, "gu": None, "dong": dong, "jibun": jibun,
        "bjd": codes.get((group(region), dong)), "road": None, "type": kind,
        "names": [name for name, _ in names.most_common()], "built": years.most_common(1)[0][0],
        "units": None, "lat": None, "lng": None, "parking": None, "school": None,
    } for (region, dong, jibun, _), (names, years) in sorted(found.items())]


def offi(folder, known):
    """오피스텔 have no public list at all. The names vary, so one record per lot."""
    return records(read(folder, "offi", "offi-*")[0], "offi", known, lambda name: "")


def new_apartments(buildings, known):
    """아파트 with a deal that no record fits, mostly 단지 newer than the 단지 식별정보 file.

    Two names on one lot stay two records, so neither gets the 주차 of the whole lot.
    """
    index = Index(known)
    return [r for r in records(buildings, "apt", known, norm)
            if not any(index.find(r["region"], {**r, "name": n}) for n in r["names"])]


def addresses(buildings, dongs):
    """{(시군구 group, 동, 지번): '법정동코드 도로명코드 지하여부 본번 부번'}, the most common one."""
    found = collections.defaultdict(collections.Counter)
    for b, count in buildings.items():
        if b.address and (b.region, b.dong) in dongs:
            found[group(b.region), b.dong, b.jibun][f"{dongs[b.region, b.dong]} {b.address}"] += count
    return {place: counts.most_common(1)[0][0] for place, counts in found.items()}

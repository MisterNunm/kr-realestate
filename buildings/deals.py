"""Records made from the deals, for buildings that the public 단지 lists do not have."""

import collections
import glob
import gzip
import json

from collector.api import NAME_FIELD

from .enrich import Index
from .match import norm, number
from .regions import group


def read(folder, *patterns):
    for path in sorted(p for pattern in patterns for p in glob.glob(f"{folder}/{pattern}.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as file:
            for month in map(json.loads, file):
                for item in month["items"]:
                    if item.get("jibun") and item.get("umdNm"):
                        yield month["region"], item


def collect(items, kind, known, key):
    """One record per key(name) and lot. `known` records supply the 법정동코드 of each 동."""
    codes = {(group(r["region"]), r["dong"]): r["bjd"] for r in known if r["bjd"]}
    found = {}
    for region, item in items:
        name = item.get(NAME_FIELD[kind])
        if name:
            place = region, item["umdNm"], item["jibun"], key(name)
            names, years = found.setdefault(place, (collections.Counter(), collections.Counter()))
            names[name] += 1
            years[number(item.get("buildYear"))] += 1
    return [{
        "source_id": None, "region": region, "gu": None, "dong": dong, "jibun": jibun,
        "bjd": codes.get((group(region), dong)), "road": None, "type": kind,
        "names": [name for name, _ in names.most_common()], "built": years.most_common(1)[0][0],
        "units": None, "lat": None, "lng": None, "parking": None, "school": None,
    } for (region, dong, jibun, _), (names, years) in sorted(found.items())]


def offi(folder, known):
    """오피스텔 have no public list at all. The names vary, so one record per lot."""
    return collect(read(folder, "offi-*"), "offi", known, lambda name: "")


def new_apartments(folder, known, year):
    """아파트 with a deal that no record fits, mostly 단지 newer than the 단지 식별정보 file.

    Two names on one lot stay two records, so neither gets the 주차 of the whole lot.
    """
    index = Index(known)
    records = collect(read(folder, "apt-trade-*", f"apt-rent-*-{year}"), "apt", known, norm)
    return [r for r in records if not any(index.find(r["region"], {**r, "name": n}) for n in r["names"])]

"""오피스텔 have no public 단지 list, so their records come from the deals themselves."""

import collections
import glob
import gzip
import json

from .match import number
from .regions import group


def from_deals(folder, known):
    """One record per lot with an 오피스텔 deal in raw/offi-*.jsonl.gz.

    `known` are the records of the 단지 식별정보 file. They supply the 법정동코드 of each 동.
    """
    codes = {(group(r["region"]), r["dong"]): r["bjd"] for r in known if r["bjd"]}
    lots = {}
    for path in sorted(glob.glob(f"{folder}/offi-*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as file:
            for month in map(json.loads, file):
                for item in month["items"]:
                    if item.get("jibun") and item.get("umdNm") and item.get("offiNm"):
                        key = month["region"], item["umdNm"], item["jibun"]
                        names, years = lots.setdefault(key, (collections.Counter(), collections.Counter()))
                        names[item["offiNm"]] += 1
                        years[number(item.get("buildYear"))] += 1
    return [{
        "source_id": None, "region": region, "gu": None, "dong": dong, "jibun": jibun,
        "bjd": codes.get((group(region), dong)), "road": None, "type": "offi",
        "names": [name for name, _ in names.most_common()], "built": years.most_common(1)[0][0],
        "units": None, "lat": None, "lng": None, "parking": None, "school": None,
    } for (region, dong, jibun), (names, years) in sorted(lots.items())]

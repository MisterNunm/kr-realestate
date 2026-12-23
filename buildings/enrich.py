"""Fill lat, lng, parking and school in site/data/complexes. Standard library only."""

import collections
import glob
import gzip
import json
import os
import statistics

from .match import norm

FIELDS = ("lat", "lng", "parking", "school")


def load(path):
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def save(path, records):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


class Index:
    def __init__(self, records):
        self.lots, self.names = collections.defaultdict(list), collections.defaultdict(list)
        for record in records:
            place = record["region"], record["type"], record["dong"]
            if record["jibun"]:
                self.lots[*place, record["jibun"]].append(record)
            for name in {norm(n) for n in record["names"]}:
                self.names[*place, name].append(record)

    def find(self, region, complex_):
        """Same lot plus name or build year, else the same 동 and name. Never a guess."""
        place = region, complex_["type"], complex_["dong"]
        name, built = norm(complex_["name"]), complex_["built"]

        def close(record):
            return not built or not record["built"] or abs(built - record["built"]) <= 1

        lot = self.lots.get((*place, complex_["jibun"]), [])
        for group in ([r for r in lot if name in {norm(n) for n in r["names"]}],
                      [r for r in lot if built and record_year(r, built)],
                      [r for r in self.names.get((*place, name), []) if name and close(r)]):
            if len(group) == 1:
                return group[0]
        return None


def record_year(record, built):
    return record["built"] is not None and abs(record["built"] - built) <= 1


def enrich(data, records, log=print):
    index, total = Index(records), collections.Counter()
    centers = {}
    for path in sorted(glob.glob(os.path.join(data, "complexes", "*.json"))):
        region = os.path.basename(path)[:-5]
        with open(path, encoding="utf-8") as file:
            content = json.load(file)
        for item in content["complexes"]:
            total["complexes"] += 1
            record = index.find(region, item)
            if record:
                total["matched"] += 1
                for field in FIELDS:
                    item[field] = record[field]
                    total[field] += record[field] is not None
        points = [(c["lat"], c["lng"]) for c in content["complexes"] if c["lat"]]
        if points:
            centers[region] = [round(statistics.median(p[i] for p in points), 5) for i in (0, 1)]
        with open(path, "w", encoding="utf-8") as file:
            json.dump(content, file, ensure_ascii=False, separators=(",", ":"))
    regions = os.path.join(data, "regions.json")
    if os.path.exists(regions):
        with open(regions, encoding="utf-8") as file:
            content = json.load(file)
        for region in content["regions"]:
            region["center"] = centers.get(region["code"], region["center"])
        with open(regions, "w", encoding="utf-8") as file:
            json.dump(content, file, ensure_ascii=False, separators=(",", ":"))
    log(dict(total))
    return total

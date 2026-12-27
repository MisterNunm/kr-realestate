"""Fill lat, lng, parking and school in site/data/complexes. Standard library only."""

import collections
import glob
import gzip
import json
import os
import re
import statistics

from .match import SEOUL, norm
from .regions import group
from .supply import for_areas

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
            place = group(record["region"]), record["type"], record["dong"]
            if record["jibun"]:
                self.lots[*place, record["jibun"]].append(record)
            for name in {norm(n) for n in record["names"]}:
                self.names[*place, name].append(record)

    def _candidates(self, region, complex_):
        place = group(region), complex_["type"], complex_["dong"]
        name, built = norm(complex_["name"]), complex_["built"]

        def close(record):
            return not built or not record["built"] or abs(built - record["built"]) <= 1

        lot = self.lots.get((*place, complex_["jibun"]), [])
        return (
            [r for r in lot if name in {norm(n) for n in r["names"]}],
            [r for r in lot if built and record_year(r, built)],
            [r for r in self.names.get((*place, name), []) if name and close(r)],
        )

    def known(self, region, complex_):
        """Whether any record already matches this complex, even ambiguously."""
        return any(self._candidates(region, complex_))

    def find(self, region, complex_):
        """Same lot plus name or build year, else the same 동 and name. Never a guess."""
        raw_name = complex_["name"] or ""
        name, built, rental = norm(raw_name), complex_["built"], "임대" in raw_name
        parens = [norm(p) for p in re.findall(r"\(([^)]+)\)", raw_name)
                  if re.search(r"[가-힣]", p) and not re.search(r"동|단지|차|임대|아파트", p)]
        for found in self._candidates(region, complex_):
            if len(found) > 1 and built:
                by_year = [r for r in found if record_year(r, built)]
                if by_year:
                    found = by_year
            if len(found) > 1:
                sourced = [r for r in found if r.get("source_id") is not None]
                if sourced:
                    found = sourced
            if len(found) > 1:
                by_rental = [r for r in found if ("임대" in (r["names"][0] if r.get("names") else "")) == rental]
                if by_rental:
                    found = by_rental
            if len(found) > 1 and name:
                primary = [r for r in found if r.get("names") and norm(r["names"][0]) == name]
                if primary:
                    found = primary
            if len(found) > 1 and name:
                sub = [r for r in found if r.get("names") and (
                    (len(name) >= 3 and name in norm(r["names"][0])) or
                    (len(norm(r["names"][0])) >= 3 and norm(r["names"][0]) in name))]
                if len(sub) == 1:
                    found = sub
            if len(found) > 1 and parens:
                by_paren = [r for r in found if r.get("names") and all(p in norm(r["names"][0]) for p in parens)]
                if len(by_paren) == 1:
                    found = by_paren
            if len(found) == 1:
                return found[0]
        return None


def record_year(record, built):
    return record["built"] is not None and abs(record["built"] - built) <= 1


def deal_counts(data):
    """12-month deals per (type, 시군구, building index), to weigh the match by use."""
    counts = collections.Counter()
    for path in glob.glob(os.path.join(data, "summary", "*", "*.json")):
        with open(path, encoding="utf-8") as file:
            table = json.load(file)
        kind = os.path.basename(os.path.dirname(path))
        columns = [i for i, name in enumerate(table["cols"]) if name.endswith("_n12")]
        for row in table["rows"]:
            counts[kind, row[0], row[1]] += sum(row[i] for i in columns)
    return counts


def households(record):
    """세대수 with its source. `other` is a second official count that differs by more than 5%.

    The two then cover different things, such as joined 단지 or 임대 blocks.
    """
    out = {"total": record["units"], **record["units_from"]}
    second = (record["parking"] or {}).get("units")
    if second and not 0.95 <= second / record["units"] <= 1.05:
        out["other"] = {"total": second, "source": record["parking"].get("source") or SEOUL}
    return out


def enrich(data, records, log=print):
    index, total = Index(records), collections.Counter()
    centers, deals, missed = {}, deal_counts(data), []
    paths = [*glob.glob(os.path.join(data, "complexes", "*.json")),
             *glob.glob(os.path.join(data, "complexes", "*", "*.json"))]
    points = collections.defaultdict(list)
    for path in sorted(paths):
        region = os.path.basename(path)[:-5]
        with open(path, encoding="utf-8") as file:
            content = json.load(file)
        for position, item in enumerate(content["complexes"]):
            used = deals[item["type"], region, position]
            total["deals"] += used
            total["complexes"] += 1
            record = index.find(region, item)
            if record:
                total["matched"] += 1
                total["deals matched"] += used
                total["deals with parking"] += used * (record["parking"] is not None)
                for field in FIELDS:
                    item[field] = record[field]
                    total[field] += record[field] is not None
                # Other names of the same 단지, so a search finds it by the everyday name too.
                alt = [n for n in record["names"] if norm(n) not in norm(item["name"] or "")]
                if alt:
                    item["alt"] = alt
                    total["alt names"] += 1
                if record["lat"]:
                    item["point"] = record["point"]
                    total["point " + record["point"]] += 1
                if record["units"]:
                    item["units"] = households(record)
                    total["units"] += 1
                supply = for_areas(record.get("supply"), item["areas"]) if record.get("supply") else None
                if supply:
                    item["supply"] = supply
                    total["supply"] += 1
            else:
                missed.append((used, region, item["dong"], item["jibun"], item["name"], item["built"]))
        points[region] += [(c["lat"], c["lng"]) for c in content["complexes"] if c["lat"]]
        with open(path, "w", encoding="utf-8") as file:
            json.dump(content, file, ensure_ascii=False, separators=(",", ":"))
    for region, found in points.items():
        if found:
            centers[region] = [round(statistics.median(p[i] for p in found), 5) for i in (0, 1)]
    regions = os.path.join(data, "regions.json")
    if os.path.exists(regions):
        with open(regions, encoding="utf-8") as file:
            content = json.load(file)
        for region in content["regions"]:
            region["center"] = centers.get(region["code"], region["center"])
        with open(regions, "w", encoding="utf-8") as file:
            json.dump(content, file, ensure_ascii=False, separators=(",", ":"))
    log(dict(total))
    for row in sorted(missed, key=lambda r: -r[0])[:40]:
        log("not matched:", *row)
    return total

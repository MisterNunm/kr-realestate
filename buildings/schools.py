"""Find the 초등학교 통학구역 that contains a point."""

import collections
import io
import zipfile

import pyproj
import shapefile
from shapely import STRtree
from shapely.geometry import Point, shape


def merge(found):
    """One school entry from [(동 name, entry or None)] of all buildings of a 단지.

    When the buildings are in different zones, `split` is true and `by` tells which 동 is where.
    """
    groups = collections.defaultdict(list)
    for name, entry in found:
        if entry:
            groups[tuple(entry["names"])].append(name)
    if not groups:
        return None
    entry = {"names": sorted({n for names in groups for n in names}),
             "basis": next(e["basis"] for _, e in found if e)}
    if len(groups) > 1:
        entry["split"] = True
        entry["by"] = [{"names": list(names), "count": len(dongs), "buildings": sorted({d for d in dongs if d})}
                       for names, dongs in sorted(groups.items(), key=lambda g: -len(g[1]))]
    return entry


class Zones:
    def __init__(self, zipped, links):
        self.schools = collections.defaultdict(list)
        for row in links:
            if row["학교급구분"] == "초등학교" and row["학교명"] not in self.schools[row["학구ID"]]:
                self.schools[row["학구ID"]].append(row["학교명"])
        archive = zipfile.ZipFile(io.BytesIO(zipped))
        parts = {n.rsplit(".", 1)[-1].lower(): archive.read(n) for n in archive.namelist()}
        reader = shapefile.Reader(encoding="cp949", **{
            ext: io.BytesIO(parts[ext]) for ext in ("shp", "shx", "dbf")})
        self.shapes, self.records = [], []
        for item in reader.iterShapeRecords():
            record = item.record.as_dict()
            if record["SD_CD"] in ("11", "28", "41"):
                self.shapes.append(shape(item.shape.__geo_interface__))
                self.records.append(record)
        self.tree = STRtree(self.shapes)
        self.project = pyproj.Transformer.from_crs(
            4326, pyproj.CRS.from_wkt(parts["prj"].decode()), always_xy=True).transform

    def near(self, lat, lng, metres):
        """Schools of the zones that begin within this distance and are not the one of the point."""
        spot = Point(self.project(lng, lat))
        here = self.at(lat, lng)
        hits = self.tree.query(spot, predicate="dwithin", distance=metres)
        return sorted({n for i in hits for n in self.schools.get(self.records[i]["HAKGUDO_ID"], ())}
                      - set(here["names"] if here else ()))

    def at(self, lat, lng, margin=0):
        """Return the school entry, or None when no zone or no linked school is known.

        With a margin in metres, also None if the zone could change within that distance.
        """
        if margin:
            up, side = margin / 111_000, margin / 88_000
            around = [self.at(lat + dy, lng + dx) for dy, dx in ((up, 0), (-up, 0), (0, side), (0, -side))]
            here = self.at(lat, lng)
            return here if all(found == here for found in around) else None
        hits = self.tree.query(Point(self.project(lng, lat)), predicate="within")
        records = [self.records[i] for i in sorted(hits)]
        names = [n for r in records for n in self.schools.get(r["HAKGUDO_ID"], ())]
        if not names:
            return None
        return {"names": sorted(set(names)), "basis": f"통학구역 {records[0]['BASE_DT']} 기준"}

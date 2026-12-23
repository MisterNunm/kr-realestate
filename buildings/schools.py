"""Find the 초등학교 통학구역 that contains a point."""

import collections
import io
import zipfile

import pyproj
import shapefile
from shapely import STRtree
from shapely.geometry import Point, shape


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

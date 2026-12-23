"""Site centres from the 국토교통부 GIS건물통합정보: official building shapes with their lot number.

V-World gives the files out after a free personal login, one zip per 시도, such as
AL_D010_11_20261009.zip. Licence: 공공누리 type 1, so the page must name the source.
"""

import collections
import glob
import io
import os
import zipfile

from .match import split_address
from .places import Places, in_area
from .regions import SIDO, group

# Column names of the file: 고유번호 (PNU), 법정동명, 건축물용도명
PNU, DONG, USE = "A2", "A4", "A9"
HOMES = ("공동주택", "아파트"), ("업무시설", "오피스텔")


def lot_of(pnu):
    """'1168010600103160000' -> '316', with 산 for a mountain lot."""
    if len(pnu) != 19 or not pnu.isdigit():
        return None
    main, side = int(pnu[11:15]), int(pnu[15:])
    return ("산" if pnu[10] == "2" else "") + str(main) + (f"-{side}" if side else "") if main else None


def files(folder):
    return sorted(glob.glob(f"{folder}/AL_*D010*.zip"))


def site_centres(paths, records):
    """Places with one point per lot of our records: the middle of its homes, by footprint."""
    import pyproj
    import shapefile
    from shapely.geometry import shape

    dongs = {r["bjd"]: r["dong"] for r in records if r.get("bjd")}
    wanted = {(group(r["region"]), r["dong"], r["jibun"]): r["type"] == "offi" for r in records if r["jibun"]}
    out = Places()
    for path in paths:
        archive = zipfile.ZipFile(path)
        # 경기 comes in several parts inside one zip.
        for part in sorted(n[:-4] for n in archive.namelist() if n.lower().endswith(".shp")):
            reader = shapefile.Reader(encoding="cp949", encodingErrors="replace", **{
                ext: io.BytesIO(archive.read(f"{part}.{ext}")) for ext in ("shp", "shx", "dbf")})
            to_wgs = pyproj.Transformer.from_crs(pyproj.CRS.from_wkt(
                archive.read(f"{part}.prj").decode("utf-8", "replace")), 4326, always_xy=True).transform
            lots = collections.defaultdict(lambda: [[], []])
            for index, row in enumerate(reader.iterRecords(fields=[PNU, DONG, USE])):
                pnu = str(row[PNU])
                jibun = lot_of(pnu) if pnu[:2] in SIDO else None
                if jibun and pnu[:10] not in dongs and row[DONG]:  # a 시군구 with a new code
                    dongs[pnu[:10]] = split_address(str(row[DONG]))[1]
                key = jibun and (group(pnu[:5]), dongs.get(pnu[:10]), jibun)
                if key and key in wanted:
                    home = any(word in str(row[USE]) for word in HOMES[wanted[key]])
                    lots[key][home].append(index)
            for key, (others, homes) in lots.items():
                total = x = y = 0
                for index in homes or others:
                    form = shape(reader.shape(index).__geo_interface__)
                    total, x, y = total + form.area, x + form.centroid.x * form.area, y + form.centroid.y * form.area
                if total:
                    lng, lat = to_wgs(x / total, y / total)
                    if in_area(lat, lng):
                        out.add(key, lat, lng)
            print(f"{os.path.basename(part)}: {len(reader)} buildings, {len(lots)} of our lots")
    return out

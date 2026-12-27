"""Site centres from the 국토교통부 GIS건물통합정보: official building shapes with their lot number.

V-World gives the files out after a free personal login, one zip per 시도, such as
AL_D010_11_20261009.zip. Licence: 공공누리 type 1, so the page must name the source.
"""

import collections
import glob
import io
import os
import re
import zipfile

from .match import norm, split_address
from .places import Places, in_area, metres
from .regions import SIDO, group

# Column names of the file: 고유번호 (PNU), 법정동명, 건축물용도명, 사용승인일, 건물명, 동명, 지상층수
PNU, DONG, USE, DAY, SITE, NAME, FLOORS = "A2", "A4", "A9", "A13", "A24", "A25", "A26"
NOT_LIVED_IN = re.compile("경비|관리|상가|주차|기계|전기|노인|경로|유치원|어린이|보육|커뮤니티|복리|부대|근린|주민|정화|펌프|창고|문주")
HOMES = ("공동주택", "아파트"), ("업무시설", "오피스텔")


def lot_of(pnu):
    """'1168010600103160000' -> '316', with 산 for a mountain lot."""
    if len(pnu) != 19 or not pnu.isdigit():
        return None
    main, side = int(pnu[11:15]), int(pnu[15:])
    return ("산" if pnu[10] == "2" else "") + str(main) + (f"-{side}" if side else "") if main else None


def files(folder):
    return sorted(glob.glob(f"{folder}/AL_*D010*.zip"))


def names_of(record):
    return {(group(record["region"]), record["dong"], norm(name)) for name in record.get("names", ()) if norm(name)}


def homes_of(sites, record):
    """[(동 name, lat, lng)] of a 단지: by lot, or by its name when the file has another lot."""
    found = sites.homes.get((group(record["region"]), record["dong"], record["jibun"]))
    if found or not record["lat"]:
        return found or []
    for key in names_of(record):
        found = [home for home in sites.homes.get(key, ()) if metres(home[1:], (record["lat"], record["lng"])) < 800]
        if found:
            return found
    return []


def site_names(name):
    """'신현(102동)', '리치힐 아파트 105동' -> the names of the whole 단지."""
    found = {norm(re.sub(r"\([\d-]+\)", "", name or "")), norm(re.sub(r"\s+\S*\d동$", "", name or ""))}
    return {n for n in found if len(n) > 1 and not n.isdigit()}


def add_siblings(out, records, siblings):
    """A 단지 on several lots is often in the file under only one of them, not the one in the deals.

    It counts as the same 단지 with the same name, the same main lot number, 사용승인 within a year
    of the 건축년도 and all matches within 100 m. Its point is then the middle of those buildings.
    """
    added = 0
    for record in records:
        key = (group(record["region"]), record["dong"], record["jibun"])
        if record["type"] != "apt" or not record["jibun"] or not record.get("built") or key in out.points:
            continue
        main = record["jibun"].split("-")[0]
        found = {lot: point for name in {n for full in record["names"] for n in site_names(full)}
                 for lot, year, point in siblings.get((*key[:2], name), ())
                 if lot.split("-")[0] == main and abs(year - record["built"]) <= 1}
        points = list(found.values())
        if points and all(metres(a, b) <= 100 for a in points for b in points):
            out.add(key, sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
            added += 1
    return added


def wanted_lots(records):
    """Map each lot to True for 오피스텔, False when 아파트 is present on mixed-use lots."""
    apts = {(group(r["region"]), r["dong"], r["jibun"]) for r in records if r["jibun"] and r["type"] == "apt"}
    wanted = {}
    for r in records:
        if r["jibun"]:
            key = group(r["region"]), r["dong"], r["jibun"]
            wanted[key] = False if key in apts else (wanted.get(key, False) or r["type"] == "offi")
    return wanted


def site_centres(paths, records):
    """Places with one point per lot of our records: the middle of its homes, by footprint.

    `homes` of the result has every residential building of a lot, or of a 단지 name that
    only one record in the 법정동 has, as (동 name, lat, lng).
    """
    import pyproj
    import shapefile
    from shapely.geometry import shape

    dongs = {}  # from the file itself, because a few records have the 법정동코드 of another 동
    siblings = collections.defaultdict(list)
    sites = {(group(r["region"]), r["dong"], n) for r in records if r["type"] == "apt"
             for full in r.get("names", ()) for n in site_names(full)}
    wanted = wanted_lots(records)
    out = Places()
    out.homes = collections.defaultdict(list)
    named = collections.Counter(key for r in records if r["type"] == "apt" for key in names_of(r))
    for path in paths:
        archive = zipfile.ZipFile(path)
        # 경기 comes in several parts inside one zip.
        for part in sorted(n[:-4] for n in archive.namelist() if n.lower().endswith(".shp")):
            reader = shapefile.Reader(encoding="cp949", encodingErrors="replace", **{
                ext: io.BytesIO(archive.read(f"{part}.{ext}")) for ext in ("shp", "shx", "dbf")})
            to_wgs = pyproj.Transformer.from_crs(pyproj.CRS.from_wkt(
                archive.read(f"{part}.prj").decode("utf-8", "replace")), 4326, always_xy=True).transform
            lots = collections.defaultdict(lambda: [[], []])
            for index, row in enumerate(reader.iterRecords(fields=[PNU, DONG, USE, DAY, SITE, NAME, FLOORS])):
                pnu = str(row[PNU])
                jibun = lot_of(pnu) if pnu[:2] in SIDO else None
                if jibun and pnu[:10] not in dongs and row[DONG]:
                    dongs[pnu[:10]] = split_address(str(row[DONG]))[1]
                building = index, str(row[NAME] or "").strip(), row[FLOORS] or 0
                key = jibun and (group(pnu[:5]), dongs.get(pnu[:10]), jibun)
                if key and row[SITE] and str(row[DAY])[:4].isdigit() and "공동주택" in str(row[USE]):
                    for name in site_names(str(row[SITE])):
                        if (*key[:2], name) in sites:
                            spot = shape(reader.shape(index).__geo_interface__).centroid
                            lng, lat = to_wgs(spot.x, spot.y)
                            siblings[(*key[:2], name)].append((jibun, int(str(row[DAY])[:4]), (lat, lng)))
                if key and key in wanted:
                    home = any(word in str(row[USE]) for word in HOMES[wanted[key]])
                    lots[key][home].append(building)
                if key and row[SITE] and (not row[USE] or "공동주택" in str(row[USE])):  # 파크리오 has no use
                    name = (*key[:2], norm(re.sub(r"\s+\S*\d동$", "", str(row[SITE]))))
                    if named[name] == 1:
                        lots[name][True].append(building)
            for key, (others, homes) in lots.items():
                total = x = y = 0
                lived_in = []
                for index, name, floors in homes or others:
                    form = shape(reader.shape(index).__geo_interface__)
                    total, x, y = total + form.area, x + form.centroid.x * form.area, y + form.centroid.y * form.area
                    if homes and floors >= 3 and not NOT_LIVED_IN.search(name):
                        lng, lat = to_wgs(form.centroid.x, form.centroid.y)
                        lived_in.append((name.split()[-1] if name else "", lat, lng))
                out.homes[key] += lived_in
                if total and key in wanted:
                    lng, lat = to_wgs(x / total, y / total)
                    if in_area(lat, lng):
                        out.add(key, lat, lng)
            print(f"{os.path.basename(part)}: {len(reader)} buildings, {sum(k in wanted for k in lots)} of our lots")
    print("placed by name on a neighbouring lot:", add_siblings(out, records, siblings))
    return out

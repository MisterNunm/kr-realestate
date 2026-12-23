"""Points of 놀이시설 in 주택단지 and of 전기차 충전소, for 단지 that no building file locates.

Both lists give the road address of a place inside a 단지 with its coordinates. They only
fill 단지 without a point, and a road address with places far apart is dropped.
"""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .match import norm
from .places import Places, in_area, metres
from .regions import SIDO, group

BASE = "https://apis.data.go.kr"
PLAYGROUNDS = "1741000/pfc3/getPfctInfo3"  # 행정안전부_전국어린이놀이시설정보서비스, 15124519
CHARGERS = "B552584/EvCharger/getChargerInfo"  # 한국환경공단 전기자동차 충전소 정보, 15076352
IN_A_COMPLEX = "A010"  # 설치장소 주택단지
SPREAD = 150  # metres between the places of one road address
NAME = "name:"  # marks a key of a 법정동 and a name in the same table
ROAD = re.compile(r"(\S+(?:로|길))\s+(\d+(?:-\d+)?)(?![\d가-힣-])")


def get(key, path, params, tries=6):
    query = urllib.parse.urlencode({"serviceKey": urllib.parse.unquote(key.strip()), **params})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(f"{BASE}/{path}?{query}", timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
            if attempt == tries - 1:
                raise
            time.sleep(2 ** attempt)
    return None


def playgrounds(key, size=200, workers=4):
    """(시군구 code, address, lat, lng) of every open 놀이시설 in a 주택단지 of 수도권."""
    def page(number):
        body = get(key, PLAYGROUNDS, {"pageIndex": number, "recordCountPerPage": size, "type": "json"})
        return body["response"]["body"]
    first = page(1)
    pages = -(-int(first["totalCnt"]) // size)
    with ThreadPoolExecutor(workers) as pool:
        bodies = [first] + list(pool.map(page, range(2, pages + 1)))
    for body in bodies:
        for item in body["items"] or ():
            if item.get("instlPlaceCd") == IN_A_COMPLEX and item.get("operYnCd") == "B001" \
                    and (item.get("rgnCd") or "")[:2] in SIDO:
                yield (item["rgnCd"][:5], item.get("ronaAddr") or "", item.get("latCrtsVl"), item.get("lotCrtsVl"),
                       item["rgnCd"], item.get("ronaDaddr") or "")


def chargers(key, size=9999):
    """(시군구 code, address, lat, lng) of every 전기차 충전소 not deleted in 수도권."""
    for sido in SIDO:
        page = 1
        while True:
            body = get(key, CHARGERS, {"pageNo": page, "numOfRows": size, "zcode": sido, "dataType": "JSON"})
            items = (body.get("items") or {}).get("item") or []
            for item in items if isinstance(items, list) else [items]:
                if item.get("delYn") == "N":
                    yield item["zscode"], item.get("addr") or "", item.get("lat"), item.get("lng"), "", ""
            if page * size >= int(body.get("totalCount") or 0):
                break
            page += 1


def collect(rows):
    """Places by road address, and by 법정동 and name, without the ones that are not one place."""
    found, named = {}, {}
    for code, address, lat, lng, bjd, name in rows:
        try:
            lat, lng = float(lat), float(lng)
        except (TypeError, ValueError):
            continue
        if not in_area(lat, lng):
            continue
        road = ROAD.search(address)
        if road:
            found.setdefault((group(code), "road", f"{road[1]} {road[2]}"), set()).add((lat, lng))
        if len(bjd) == 10 and len(norm(name)) >= 3:
            named.setdefault((group(code), NAME + bjd[5:], norm(name)), set()).add((lat, lng))
    out = Places()
    for table in (found, named):
        for key, points in table.items():
            middle = (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
            if all(metres(p, middle) <= SPREAD for p in points):
                out.points[key] = [middle[0], middle[1], 1]
    return out


def owners_of(records):
    """The 단지 that bear each name, by 시군구 group and 법정동."""
    owners = {}
    for record in records:
        if record.get("bjd"):
            for name in {norm(n) for n in record["names"]}:
                owners.setdefault((group(record["region"]), record["bjd"][5:], name), set()).add(id(record))
    return owners


def apply_names(known, records):
    """Give 단지 without a point the places of a 놀이시설 that bears exactly their name.

    The 법정동 and the whole name must agree, and no other 단지 of that 법정동 may have the
    name. Anything else stays empty.
    """
    owners = owners_of(records)
    found = {}
    for record in records:
        if record["type"] != "apt" or record["lat"] or not record.get("bjd"):
            continue
        for name in sorted({norm(n) for n in record["names"]}):
            place = (group(record["region"]), record["bjd"][5:], name)
            point = known.points.get((place[0], NAME + place[1], name))
            if point and owners[place] == {id(record)}:
                record["lat"], record["lng"] = round(point[0], 7), round(point[1], 7)
                record["point"] = "facility"
                found[record["region"][:2]] = found.get(record["region"][:2], 0) + 1
                break
    return found


def name_check(known, records):
    """Metres between the point of a name and the point a 단지 already has, to judge the matching."""
    owners = owners_of(records)
    gaps = []
    for record in records:
        if record["type"] != "apt" or not record["lat"] or not record.get("bjd"):
            continue
        for name in sorted({norm(n) for n in record["names"]}):
            place = (group(record["region"]), record["bjd"][5:], name)
            point = known.points.get((place[0], NAME + place[1], name))
            if point and owners[place] == {id(record)}:
                gaps.append(metres((record["lat"], record["lng"]), point[:2]))
                break
    gaps.sort()
    if gaps:
        return f"{len(gaps)} 단지, half within {gaps[len(gaps) // 2]:.0f} m, 90% within {gaps[len(gaps) * 9 // 10]:.0f} m, {sum(g > 500 for g in gaps)} over 500 m"
    return "none"

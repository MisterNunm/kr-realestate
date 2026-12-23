"""Points of 놀이시설 in 주택단지 and of 전기차 충전소, for 단지 that no building file locates.

Both lists give the road address of a place inside a 단지 with its coordinates. They only
fill 단지 without a point, and a road address with places far apart is dropped.
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .places import Places, in_area, metres
from .regions import SIDO, group

BASE = "https://apis.data.go.kr"
PLAYGROUNDS = "1741000/pfc3/getPfctInfo3"  # 행정안전부_전국어린이놀이시설정보서비스, 15124519
CHARGERS = "B552584/EvCharger/getChargerInfo"  # 한국환경공단 전기자동차 충전소 정보, 15076352
IN_A_COMPLEX = "A010"  # 설치장소 주택단지
SPREAD = 150  # metres between the places of one road address
ROAD = re.compile(r"(\S+(?:로|길))\s+(\d+(?:-\d+)?)(?![\d가-힣-])")


def get(key, path, params, tries=4):
    query = urllib.parse.urlencode({"serviceKey": urllib.parse.unquote(key.strip()), **params})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(f"{BASE}/{path}?{query}", timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
            if attempt == tries - 1:
                raise
    return None


def playgrounds(key, size=200, workers=6):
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
                yield item["rgnCd"][:5], item.get("ronaAddr") or "", item.get("latCrtsVl"), item.get("lotCrtsVl")


def chargers(key, size=9999):
    """(시군구 code, address, lat, lng) of every 전기차 충전소 not deleted in 수도권."""
    for sido in SIDO:
        page = 1
        while True:
            body = get(key, CHARGERS, {"pageNo": page, "numOfRows": size, "zcode": sido, "dataType": "JSON"})
            items = (body.get("items") or {}).get("item") or []
            for item in items if isinstance(items, list) else [items]:
                if item.get("delYn") == "N":
                    yield item["zscode"], item.get("addr") or "", item.get("lat"), item.get("lng")
            if page * size >= int(body.get("totalCount") or 0):
                break
            page += 1


def collect(rows):
    """Places by road address, without the addresses that are not one place."""
    found = {}
    for code, address, lat, lng in rows:
        road = ROAD.search(address)
        try:
            lat, lng = float(lat), float(lng)
        except (TypeError, ValueError):
            continue
        if road and in_area(lat, lng):
            found.setdefault((group(code), "road", f"{road[1]} {road[2]}"), set()).add((lat, lng))
    out = Places()
    for key, points in found.items():
        middle = (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
        if all(metres(p, middle) <= SPREAD for p in points):
            out.points[key] = [middle[0], middle[1], 1]
    return out

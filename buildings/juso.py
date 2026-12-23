"""Entrance coordinates of a road address, from the 도로명주소 좌표정보 API (15056663).

It has its own key, JUSO_COORD_KEY. The key is never printed.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .api import ApiError
from .places import in_area

URL = "https://business.juso.go.kr/addrlink/addrCoordApi.do"


def parse(text):
    """[x, y] in UTM-K, or None for an address without a public point."""
    try:
        results = json.loads(text)["results"]
        code = str(results["common"]["errorCode"])
    except (ValueError, KeyError, TypeError):
        raise ApiError("juso: unreadable answer") from None
    if code != "0":
        raise ApiError(f"juso: error {code}")
    for item in results.get("juso") or []:
        try:
            return [float(item["entX"]), float(item["entY"])]
        except (KeyError, TypeError, ValueError):
            pass
    return None


def point(key, address):
    names = "admCd", "rnMgtSn", "udrtYn", "buldMnnm", "buldSlno"
    data = urllib.parse.urlencode({
        "confmKey": key.strip(), "resultType": "json", **dict(zip(names, address.split()))}).encode()
    for attempt in range(3):
        if attempt:
            time.sleep(3 * attempt)
        try:
            with urllib.request.urlopen(URL, data, timeout=20) as response:
                return parse(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
    raise ApiError("juso: no connection")


def locate(xy):
    """(lat, lng) of an answer, or None. Needs pyproj."""
    if not xy:
        return None
    import pyproj

    if not hasattr(locate, "transform"):
        locate.transform = pyproj.Transformer.from_crs(5179, 4326, always_xy=True).transform
    lng, lat = locate.transform(*xy)
    return (round(lat, 7), round(lng, 7)) if in_area(lat, lng) else None


def apply(records, addresses, cache, place_of):
    """Put the points on records that have none yet. Returns how many."""
    count = 0
    for record in records:
        found = None if record["lat"] else locate(cache.get(addresses.get(place_of(record))))
        if found:
            record["lat"], record["lng"] = found
            count += 1
    return count

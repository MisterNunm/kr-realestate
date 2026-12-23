"""Key-based APIs: K-apt 단지 details and 건축물대장 parking counts.

Answers are cached in raw/, so a run that hits the daily limit continues the
next day. The key comes from DATA_GO_KR_KEY and is never printed.
"""

import gzip
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .match import number, spaces

BASE = "https://apis.data.go.kr/1613000"
COUNTS = ("indrMechUtcnt", "oudrMechUtcnt", "indrAutoUtcnt", "oudrAutoUtcnt")

BUSY = ("04", "05", "23")  # server errors and too many calls at once, worth another try


class ApiError(Exception):
    pass


class Client:
    def __init__(self, key):
        # The portal shows the key both plain and percent-encoded. Accept either.
        self.key = urllib.parse.unquote(key.strip())

    def reachable(self):
        """Some GitHub runners cannot reach the API at all. Find out in seconds."""
        for _ in range(3):
            try:
                urllib.request.urlopen(f"{BASE}/BldRgstHubService/getBrTitleInfo", timeout=20)
                return True
            except urllib.error.HTTPError:
                return True  # 401 without a key is an answer
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                pass
        return False

    def body(self, path, params):
        query = urllib.parse.urlencode({"serviceKey": self.key, "_type": "json", **params})
        for attempt in range(4):
            if attempt:
                time.sleep(3 * 2 ** attempt)
            try:
                with urllib.request.urlopen(f"{BASE}/{path}?{query}", timeout=30) as response:
                    text = response.read().decode("utf-8")
            except urllib.error.HTTPError as error:
                text, problem = error.read().decode("utf-8", "replace"), f"http {error.code}"
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                problem = "no connection"
                continue
            try:
                response = json.loads(text)["response"]
                break
            except (ValueError, KeyError, TypeError):
                found = re.search(r'returnReasonCode"?[>:]\s*"?(\d+)', text)
                problem = f"error {found[1]}" if found else "unreadable answer"
                if found and found[1] not in BUSY:
                    raise ApiError(f"{path}: {problem}") from None
        else:
            raise ApiError(f"{path}: {problem}")
        if response["header"]["resultCode"] not in ("00", "000"):
            raise ApiError(f"{path}: result {response['header']['resultCode']}")
        return response["body"]

    def items(self, path, params, size=100):
        out, page = [], 1
        while True:
            body = self.body(path, {**params, "numOfRows": size, "pageNo": page})
            found = (body.get("items") or {}).get("item") or []
            out += found if isinstance(found, list) else [found]
            if not found or len(out) >= int(body.get("totalCount") or 0):
                return out
            page += 1


def read_cache(path):
    if not os.path.exists(path):
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return dict(json.loads(line) for line in file)


def write_cache(path, cache):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with gzip.open(path + ".tmp", "wt", encoding="utf-8") as file:
        for pair in sorted(cache.items()):
            file.write(json.dumps(pair, ensure_ascii=False, separators=(",", ":")) + "\n")
    os.replace(path + ".tmp", path)


def fill(path, keys, get, limit, deadline, workers=8):
    """Fetch what the cache lacks, until the limit or the deadline (time.monotonic).

    A failed lookup is left for the next run. Ten failures in one batch stop the
    run, because then the daily limit is reached or the service is down.
    """
    cache = read_cache(path)
    keys = list(dict.fromkeys(keys))
    todo = [k for k in keys if k not in cache][:limit]
    with ThreadPoolExecutor(workers) as pool:
        for start in range(0, len(todo), 80):
            if time.monotonic() > deadline:
                print("stopped: out of time")
                break
            jobs = {key: pool.submit(get, key) for key in todo[start:start + 80]}
            problems = []
            for key, job in jobs.items():
                try:
                    cache[key] = job.result()
                except ApiError as error:
                    problems.append(str(error))
            write_cache(path, cache)
            print(f"{path}: {start + len(jobs)} of {len(todo)} tried, {len(problems)} failed", *problems[:1])
            if len(problems) >= 10:
                break
    print(f"{path}: {len(cache)} cached, {sum(k not in cache for k in keys)} still missing")
    return cache


def kapt_detail(client, code):
    item = client.body("AptBasisInfoServiceV6/getAphusDtlInfoV6", {"kaptCode": code}).get("item") or {}
    return item[0] if isinstance(item, list) else item


def apply_kapt(records, cache):
    for record in records:
        item = cache.get(record.get("kapt"))
        if not item:
            continue
        above, below = number(item.get("kaptdPcnt")), number(item.get("kaptdPcntu"))
        old = record["parking"] or {}
        units = old.get("units") or record["units"]
        total = spaces((above or 0) + (below or 0), units)
        if total:
            record["parking"] = {"total": total, "above": above, "below": below,
                                 "units": units, "source": "K-apt"}


def lot_params(record):
    found = re.fullmatch(r"(산?)(\d+)(?:-(\d+))?", record["jibun"] or "")
    if not found or not record["bjd"]:
        return None
    return {"sigunguCd": record["bjd"][:5], "bjdongCd": record["bjd"][5:],
            "platGbCd": "1" if found[1] else "0",
            "bun": found[2].zfill(4), "ji": (found[3] or "0").zfill(4)}


def register(client, lot):
    """총괄표제부 and 표제부 of one lot, parking and size fields only."""
    keep = ("mgmBldrgstPk", "bldNm", "dongNm", "mainPurpsCdNm", "hhldCnt", "hoCnt", "totPkngCnt", *COUNTS)
    params = dict(zip(("sigunguCd", "bjdongCd", "platGbCd", "bun", "ji"), lot.split()))
    out = []
    for operation in ("getBrRecapTitleInfo", "getBrTitleInfo"):
        found = client.items(f"BldRgstHubService/{operation}", params)
        out.append([{k: item[k] for k in keep if item.get(k) not in (None, "", " ")} for item in found])
    return out


def register_spaces(recap, title):
    """Site total if the register has one, else the sum over its buildings. 0 is unknown."""
    def count(item):
        return number(item.get("totPkngCnt")) or sum(number(item.get(c)) or 0 for c in COUNTS)
    return sum(map(count, recap)) or sum(map(count, title)) or None


def apply_register(records, cache):
    """Only for lots with a single 단지, because the register counts the whole lot."""
    lots = {}
    for record in records:
        if lot_params(record):
            lots.setdefault(" ".join(lot_params(record).values()), []).append(record)
    for lot, group in lots.items():
        if lot in cache and len(group) == 1 and not group[0]["parking"]:
            recap, title = cache[lot]
            total = spaces(register_spaces(recap, title), group[0]["units"])
            if total:
                group[0]["parking"] = {"total": total, "above": None, "below": None,
                                       "units": group[0]["units"], "source": "건축물대장"}


def smoke(client):
    """Print field names once, to confirm what the documentation leaves out."""
    ok = True
    checks = {
        "K-apt detail": lambda: kapt_detail(client, "A13876112"),
        "총괄표제부": lambda: client.items("BldRgstHubService/getBrRecapTitleInfo", {
            "sigunguCd": "11680", "bjdongCd": "10300", "platGbCd": "0", "bun": "0012", "ji": "0000"})[:1],
        "표제부": lambda: client.items("BldRgstHubService/getBrTitleInfo", {
            "sigunguCd": "11680", "bjdongCd": "10100", "platGbCd": "0", "bun": "0604", "ji": "0000"})[:1],
        "전유공용면적": lambda: client.body("BldRgstHubService/getBrExposPubuseAreaInfo", {
            "sigunguCd": "11680", "bjdongCd": "10100", "platGbCd": "0", "bun": "0604", "ji": "0000",
            "numOfRows": 8, "pageNo": 1}),
    }
    for name, check in checks.items():
        try:
            print(f"{name}:", json.dumps(check(), ensure_ascii=False))
        except ApiError as error:
            ok = False
            print(f"{name}: {error}")
    return ok

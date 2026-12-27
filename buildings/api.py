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

from . import supply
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


def fill(path, keys, get, limit, deadline, workers=8, old=None):
    """Fetch what the cache lacks, until the limit or the deadline (time.monotonic).

    A failed lookup is left for the next run. Ten failures in one batch stop the
    run, because then the daily limit is reached or the service is down.
    """
    cache = read_cache(path) or read_cache(old or path)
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
            if len(problems) >= 10 or any("error 22" in p or "result 22" in p for p in problems):  # 22: daily limit
                break
    print(f"{path}: {len(cache)} cached, {sum(k not in cache for k in keys)} still missing")
    return cache


def kapt_detail(client, code):
    item = client.body("AptBasisInfoServiceV6/getAphusDtlInfoV6", {"kaptCode": code}).get("item") or {}
    return item[0] if isinstance(item, list) else item


def kapt_base(client, code):
    """Address, 세대수 and 사용승인일 of one 단지."""
    item = client.body("AptBasisInfoServiceV6/getAphusBassInfoV6", {"kaptCode": code}).get("item") or {}
    item = item[0] if isinstance(item, list) else item
    return {k: item.get(k) for k in ("kaptName", "kaptAddr", "doroJuso", "bjdCode", "kaptdaCnt", "kaptUsedate")}


def apply_kapt(records, cache, bases=None):
    bases = bases or {}
    for record in records:
        base = bases.get(record.get("kapt")) or {}
        base_units = number(base.get("kaptdaCnt"))
        if not record["units"] and base_units:
            record["units"] = base_units
            record["units_from"] = {"source": "K-apt", "date": None}
        item = cache.get(record.get("kapt"))
        if not item:
            continue
        above, below = number(item.get("kaptdPcnt")), number(item.get("kaptdPcntu"))
        old = record["parking"] or {}
        units = base_units or old.get("units") or record["units"]
        total = spaces((above or 0) + (below or 0), units)
        if total:
            record["parking"] = {"total": total, "above": above, "below": below,
                                 "units": units, "source": "K-apt"}


def kapt_list(client, region):
    """All K-apt 단지 of one 시군구."""
    out, page = [], 1
    while True:
        body = client.body("AptListService4/getSigunguAptList4",
                           {"sigunguCode": region, "numOfRows": 1000, "pageNo": page})
        found = body.get("items") or []
        if isinstance(found, dict):
            found = found.get("item") or []
        out += found
        if not found or len(out) >= int(body.get("totalCount") or 0):
            return [{k: str(i.get(k) or "") for k in ("kaptCode", "kaptName", "bjdCode", "as3", "as4")} for i in out]
        page += 1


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


def supply_table(client, lot):
    """{전용: 공급} of one lot, from a few pages spread over its units."""
    params = dict(zip(("sigunguCd", "bjdongCd", "platGbCd", "bun", "ji"), lot.split()))
    path = "BldRgstHubService/getBrExposPubuseAreaInfo"

    def page(number):
        body = client.body(path, {**params, "numOfRows": 100, "pageNo": number})
        items = (body.get("items") or {}).get("item") or []
        return (number, items if isinstance(items, list) else [items]), int(body.get("totalCount") or 0)

    first, total = page(1)
    found = [first] + [page(n)[0] for n in supply.pages(total) if n > 1]
    return supply.summarise(found, total)


def shared_uses(client, lot):
    """The names of shared rooms on one lot, to check the rules in supply.py."""
    params = dict(zip(("sigunguCd", "bjdongCd", "platGbCd", "bun", "ji"), lot.split()))
    body = client.body("BldRgstHubService/getBrExposPubuseAreaInfo", {**params, "numOfRows": 40, "pageNo": 1})
    return [[i.get("hoNm"), i.get("exposPubuseGbCdNm"), i.get("etcPurps"), i.get("area")]
            for i in (body.get("items") or {}).get("item") or []]


def register_spaces(recap, title, units=None):
    """Site total if the register has one, else the sum over its buildings. 0 is unknown.

    Some 1990s registers repeat the whole-site count on every residential 표제부 row.
    When the sum exceeds 5 spaces/unit and every residential row with parking has the
    exact same count, treat that value as the site total.
    """
    def count(item):
        return number(item.get("totPkngCnt")) or sum(number(item.get(c)) or 0 for c in COUNTS)
    recap_sum = sum(map(count, recap))
    if recap_sum:
        return recap_sum
    title_sum = sum(map(count, title))
    if not title_sum:
        return None
    if units and title_sum > 5 * units:
        for pred in (
            lambda i: number(i.get("hhldCnt")) or "공동주택" in str(i.get("mainPurpsCdNm") or ""),
            lambda i: number(i.get("hhldCnt")),
        ):
            vals = [count(i) for i in title if count(i) and pred(i)]
            if len(vals) >= 2 and len(set(vals)) == 1:
                return vals[0]
    return title_sum


def register_households(recap, title):
    """세대수 of the site if the register has it, else the sum over its buildings."""
    def count(items):
        return sum(number(item.get("hhldCnt")) or 0 for item in items)
    return count(recap) or count(title) or None


def apply_register(records, cache):
    """Apply 건축물대장 counts, and share whole-lot parking across co-located 아파트 단지."""
    lots = {}
    for record in records:
        if lot_params(record):
            lots.setdefault(" ".join(lot_params(record).values()), []).append(record)
    for lot, group in lots.items():
        if len(group) == 1:
            if lot not in cache:
                continue
            recap, title = cache[lot]
            households = register_households(recap, title)
            if not group[0]["units"] and group[0]["type"] == "apt" and households:
                group[0]["units"] = households
                group[0]["units_from"] = {"source": "건축물대장", "date": None}
            if not group[0]["parking"]:
                total = spaces(register_spaces(recap, title, group[0]["units"]), group[0]["units"])
                if total:
                    group[0]["parking"] = {"total": total, "above": None, "below": None,
                                           "units": group[0]["units"], "source": "건축물대장"}
        elif len(group) > 1 and all(r["type"] == "apt" and r["units"] for r in group):
            sum_u = sum(r["units"] for r in group)
            with_p = [r for r in group if r["parking"] and r["parking"].get("units")]
            without_p = [r for r in group if not r["parking"]]
            if without_p and len(with_p) == 1:
                p = with_p[0]["parking"]
                if p["units"] > with_p[0]["units"] * 1.15 and 0.80 <= sum_u / p["units"] <= 1.05:
                    for r in without_p:
                        r["parking"] = dict(p)
            elif not with_p and lot in cache:
                recap, title = cache[lot]
                reg_hh = register_households(recap, title)
                if reg_hh and 0.90 <= sum_u / reg_hh <= 1.10:
                    total = spaces(register_spaces(recap, title, sum_u), sum_u)
                    if total:
                        for r in group:
                            r["parking"] = {"total": total, "above": None, "below": None,
                                            "units": sum_u, "source": "건축물대장"}


def smoke(client):
    """Print sample answers. False only if nothing answers, for example with a wrong key.

    One failed sample is no reason to stop: fill() copes with failed lookups itself.
    """
    ok = False
    checks = {
        "K-apt detail": lambda: kapt_detail(client, "A13876112"),
        "총괄표제부": lambda: client.items("BldRgstHubService/getBrRecapTitleInfo", {
            "sigunguCd": "11680", "bjdongCd": "10300", "platGbCd": "0", "bun": "0012", "ji": "0000"})[:1],
        "표제부": lambda: client.items("BldRgstHubService/getBrTitleInfo", {
            "sigunguCd": "11680", "bjdongCd": "10100", "platGbCd": "0", "bun": "0604", "ji": "0000"})[:1],
        "공급면적 은마 (대치동 316)": lambda: supply_table(client, "11680 10600 0 0316 0000"),
        "공급면적 잠실엘스 (잠실동 19)": lambda: supply_table(client, "11710 10100 0 0019 0000"),
        "공용 잠실엘스": lambda: shared_uses(client, "11710 10100 0 0019 0000"),
        "K-apt base": lambda: kapt_base(client, "A13876112"),
        "K-apt list 수원시 영통구": lambda: kapt_list(client, "41117")[:2],
    }
    for name, check in checks.items():
        try:
            print(f"{name}:", json.dumps(check(), ensure_ascii=False))
            ok = True
        except ApiError as error:
            print(f"{name}: {error}")
    return ok

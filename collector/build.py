"""Turn raw API rows into the static JSON files described in docs/PLAN.md, section 6."""

import collections
import datetime
import hashlib
import json
import os
import re
import shutil
import statistics
import sys

from .api import NAME_FIELD
from .collect import START_YEAR, months_of
from .regions import SIDO

# GitHub Pages allows 1 GB. Leave room for the page.
MAX_FILES, MAX_BYTES = 9_000, 900_000_000
CANCELLED, DIRECT, RENEWED = 1, 2, 4
ID_MARK = {"apt": "x", "offi": "o"}
SUMMARY_COLS = [
    "region", "b", "a",
    "trade_last", "trade_last_date", "trade_med12", "trade_n12",
    "jeonse_last", "jeonse_last_date", "jeonse_med12", "jeonse_n12",
    "wolse_last_dep", "wolse_last_rent", "wolse_last_date",
    "wolse_med12_dep", "wolse_med12_rent", "wolse_n12",
]

USED = (
    "aptSeq", "umdNm", "jibun", "buildYear", "excluUseAr", "floor",
    "dealYear", "dealMonth", "dealDay", "dealAmount", "cdealType", "dealingGbn",
    "deposit", "monthlyRent", "contractType",
)

Deal = collections.namedtuple("Deal", "building area date floor price rent flags")


def number(text):
    """"115,000" -> 115000. Blank -> None."""
    text = (text or "").replace(",", "").strip()
    return int(text) if text else None


def slim(kind, item):
    """Drop unused fields and share repeated text. 서울 alone has millions of rows."""
    return {"name": sys.intern(item[NAME_FIELD[kind]]),
            **{field: sys.intern(item[field]) for field in USED if field in item}}


def place(item):
    """What identifies a building when there is no 단지일련번호 (aptSeq)."""
    return item["umdNm"], item.get("jibun", ""), re.sub(r"\s+", "", item["name"])


def to_deal(item, building):
    rent = number(item["monthlyRent"]) or 0 if "monthlyRent" in item else None
    flags = 0
    if item.get("cdealType") == "O":
        flags |= CANCELLED
    if item.get("dealingGbn") == "직거래":
        flags |= DIRECT
    if item.get("contractType") == "갱신":
        flags |= RENEWED
    return Deal(
        building=building,
        area=round(float(item["excluUseAr"]), 2),
        date=datetime.date(int(item["dealYear"]), int(item["dealMonth"]), int(item["dealDay"])),
        floor=number(item.get("floor")),
        price=number(item["dealAmount"] if rent is None else item["deposit"]),
        rent=rent,
        flags=flags,
    )


def identify(kind, region, trades, rents):
    """Return one building id per row, for trades and for rents.

    Only 아파트 has aptSeq. A rent without it is matched to trades by 동, 지번 and name,
    then by 지번 and build year if only one building there fits.
    """
    by_place = collections.defaultdict(collections.Counter)
    by_lot = collections.defaultdict(set)
    for item in trades:
        if item.get("aptSeq"):
            by_place[place(item)][item["aptSeq"]] += 1
            if item.get("jibun") and item.get("buildYear"):
                by_lot[item["umdNm"], item["jibun"], item["buildYear"]].add(item["aptSeq"])

    def find(item):
        if item.get("aptSeq"):
            return item["aptSeq"]
        key = place(item)
        if key in by_place:
            return min(by_place[key].items(), key=lambda pair: (-pair[1], pair[0]))[0]
        lot = by_lot.get((item["umdNm"], item.get("jibun", ""), item.get("buildYear", "")), ())
        if len(lot) == 1:
            return next(iter(lot))
        return f"{region}-{ID_MARK[kind]}" + hashlib.sha1("|".join(key).encode()).hexdigest()[:10]

    return [find(item) for item in trades], [find(item) for item in rents]


def covered_months(raw, today):
    """The newest unbroken run of months that has both 매매 and 전월세."""
    months = [m for year in range(START_YEAR, today.year + 1) for m in months_of(year, today)]
    run = []
    for month in reversed(months):
        if month not in raw["trade"] or month not in raw["rent"]:
            if run:
                break
            continue
        run.append(month)
    return run[::-1]


def summarise(deals, since):
    """Latest deal, 12-month median and count per 거래 유형 for one building and area."""
    deals = [d for d in deals if not d.flags & CANCELLED and d.price is not None]
    groups = (
        [d for d in deals if d.rent is None],
        [d for d in deals if d.rent == 0],
        [d for d in deals if d.rent],
    )
    row = []
    for index, group in enumerate(groups):
        last = max(group, key=lambda d: d.date, default=None)
        year = [d for d in group if d.date > since]
        medians = [round(statistics.median(d.price for d in year)) if year else None]
        latest = [last.price if last else None]
        if index == 2:
            medians.append(round(statistics.median(d.rent for d in year)) if year else None)
            latest.append(last.rent if last else None)
        row += latest + [str(last.date) if last else None] + medians + [len(year)]
    return row


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, separators=(",", ":"))


def year_before(day):
    try:
        return day.replace(year=day.year - 1)
    except ValueError:  # 29 February
        return day.replace(year=day.year - 1, day=28)


def complexes_file(out, kind, region):
    return f"{out}/complexes/{region}.json" if kind == "apt" else f"{out}/complexes/{kind}/{region}.json"


def build_region(kind, region, raw, months, since, out):
    """Write the files of one 시군구. Return its complexes, summary rows and stats."""
    trades = [item for month in months for item in raw["trade"][month]]
    rents = [item for month in months for item in raw["rent"][month]]
    trade_ids, rent_ids = identify(kind, region, trades, rents)

    newest, areas, seen = {}, collections.defaultdict(set), collections.defaultdict(list)
    for deal_kind, items, ids in (("rent", rents, rent_ids), ("trade", trades, trade_ids)):
        for item, building in zip(items, ids):
            deal = to_deal(item, building)
            areas[building].add(deal.area)
            seen[deal_kind].append(deal)
            # Name and address come from the newest deal, 매매 before 전월세.
            rank = (deal_kind == "trade", deal.date)
            if building not in newest or rank >= newest[building][0]:
                newest[building] = (rank, item)

    order = sorted(newest, key=lambda b: (newest[b][1]["umdNm"], newest[b][1]["name"], b))
    b_index = {building: i for i, building in enumerate(order)}
    a_lists = {building: sorted(areas[building]) for building in order}
    a_index = {b: {area: i for i, area in enumerate(a)} for b, a in a_lists.items()}

    complexes = [{
        "id": b, "type": kind, "name": item["name"] or None, "dong": item["umdNm"],
        "jibun": item.get("jibun") or None, "lat": None, "lng": None,
        "built": number(item.get("buildYear")), "areas": a_lists[b],
        "parking": None, "school": None, "commute": None, "road": None,
    } for b in order for item in [newest[b][1]]]
    write(complexes_file(out, kind, region), {"complexes": complexes})

    per_area = collections.defaultdict(list)
    for deal_kind in ("trade", "rent"):
        years = {int(month[:4]): [] for month in months}
        for deal in seen[deal_kind]:
            years[deal.date.year].append(deal)
            per_area[b_index[deal.building], a_index[deal.building][deal.area]].append(deal)
        for year, deals in years.items():
            deals.sort(key=lambda d: (d.date, b_index[d.building], d.area))
            columns = {
                "b": [b_index[d.building] for d in deals],
                "a": [a_index[d.building][d.area] for d in deals],
                "d": [d.date.timetuple().tm_yday for d in deals],
                "f": [d.floor for d in deals],
                "p": [d.price for d in deals],
                "x": [d.flags for d in deals],
            }
            if deal_kind == "rent":
                columns["r"] = [d.rent for d in deals]
            write(f"{out}/deals/{kind}/{deal_kind}/{region}/{year}.json", columns)

    rows = [[region, *key, *summarise(per_area[key], since)] for key in sorted(per_area)]
    trade_set = set(trade_ids)
    stats = {"trade": len(trades), "rent": len(rents),
             "rent_matched": sum(b in trade_set for b in rent_ids)}
    return rows, stats


def build_kind(store, out, today, kind, log):
    """Write all files of one type. Return its coverage per 시군구."""
    since, coverage = year_before(today), {}
    for sido, (_, names) in SIDO.items():
        raw = {code: {"trade": {}, "rent": {}} for code in names}
        for deal_kind in ("trade", "rent"):
            for year in range(START_YEAR, today.year + 1):
                for record in store.read((kind, deal_kind), sido, year):
                    if record["region"] in raw:
                        raw[record["region"]][deal_kind][record["month"]] = [
                            slim(kind, item) for item in record["items"]]
        summary = []
        for region, name in names.items():
            months = covered_months(raw[region], today)
            if not months:
                if kind == "apt":
                    write(complexes_file(out, kind, region), {"complexes": []})
                continue
            rows, stats = build_region(kind, region, raw.pop(region), months, since, out)
            summary += rows
            first, last = months[0], months[-1]
            coverage[region] = {
                "from": f"{first[:4]}-{first[4:]}", "to": f"{last[:4]}-{last[4:]}",
                "trade": stats["trade"], "rent": stats["rent"],
            }
            log(f"{kind} {name}: {coverage[region]}, {stats['rent_matched']} rents matched to a 매매 building")
        if summary:
            write(f"{out}/summary/{kind}/{sido}.json", {"cols": SUMMARY_COLS, "rows": summary})
    return coverage


def mark_mixed(out, coverage, log=print):
    """Flag 아파트 complexes on a lot that also has 오피스텔 deals ("mixed": true), such as 주상복합.

    Only 시군구 with collected 오피스텔 deals can be told, which is 서울 at present.
    """
    for region in coverage.get("offi", {}):
        apt_path = complexes_file(out, "apt", region)
        if not os.path.exists(apt_path):
            continue
        with open(complexes_file(out, "offi", region), encoding="utf-8") as file:
            lots = {(c["dong"], c["jibun"]) for c in json.load(file)["complexes"] if c["jibun"]}
        with open(apt_path, encoding="utf-8") as file:
            data = json.load(file)
        found = 0
        for item in data["complexes"]:
            if item["jibun"] and (item["dong"], item["jibun"]) in lots:
                item["mixed"] = True
                found += 1
        if found:
            write(apt_path, data)
            log(f"apt {region}: {found} complexes share a lot with 오피스텔 deals")


def build(store, out, now, log=print):
    """Write all files. Return False if there is nothing to publish yet."""
    target, out = out, out.rstrip("/") + ".new"
    shutil.rmtree(out, ignore_errors=True)
    coverage = {kind: build_kind(store, out, now.date(), kind, log) for kind in NAME_FIELD}
    coverage = {kind: regions for kind, regions in coverage.items() if regions}
    if not coverage:
        shutil.rmtree(out, ignore_errors=True)
        return False
    mark_mixed(out, coverage, log)
    write(f"{out}/regions.json", {"regions": [
        {"code": code, "name": name, "sido": sido_name, "center": None, "merged": []}
        for sido_name, names in SIDO.values() for code, name in names.items()]})
    write(f"{out}/meta.json", {"built_at": now.isoformat(timespec="seconds"),
                               "fixture": False, "coverage": coverage})
    sizes = [os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(out) for f in files]
    log(f"{len(sizes)} files, {sum(sizes) / 1e6:.1f} MB, largest {max(sizes) / 1e6:.1f} MB")
    if len(sizes) > MAX_FILES or sum(sizes) > MAX_BYTES:
        raise RuntimeError("the site data is too big for the host")
    shutil.rmtree(target, ignore_errors=True)
    os.replace(out, target)
    return True

"""Decide which records of two sources describe the same 단지."""

import collections
import re

from .regions import group

SEOUL = "서울시 공동주택 아파트 정보"
KINDS = {"1": "apt", "2": "villa", "3": "villa"}  # 아파트, 연립, 다세대


def norm(name):
    """'우리 유앤미아파트(1단지)' -> '우리유앤미1단지'"""
    return re.sub(r"아파트|[^0-9A-Za-z가-힣]", "", name or "").lower()


def number(text):
    """Positive number, or None. The sources use 0 and blank for unknown."""
    try:
        value = float(str(text).replace(",", ""))
    except ValueError:
        return None
    return (int(value) if value == int(value) else value) if value > 0 else None


def year(text):
    found = re.match(r"(19|20)\d\d", text or "")
    return int(found[0]) if found else None


def split_address(address):
    """'서울특별시 종로구 청운동 3-150' -> ('종로구', '청운동', '3-150')"""
    parts = address.split()
    if len(parts) > 2 and parts[-2] == "산":
        parts[-2:] = ["산" + parts[-1]]
    lot = parts.pop() if parts and re.fullmatch(r"산?\d+(-\d+)?", parts[-1]) else None
    cut = 1
    while cut < len(parts) - 1 and re.search(r"[시군구]$", parts[cut]):
        cut += 1
    return " ".join(parts[1:cut]), " ".join(parts[cut:]), lot


def digits(name):
    return sorted(re.findall(r"\d+", name))


def add_kapt_list(records, listed):
    """Give records the K-apt 단지코드 of the list API, by 동 and name.

    A name inside the other name counts too ("풍림1차" and "수지풍림1차"), if the
    numbers agree and only one 단지 on each side fits.
    """
    by_dong = collections.defaultdict(list)
    for record in records:
        if record["type"] == "apt" and not record.get("kapt"):
            by_dong[group(record["region"]), record["dong"]].append(record)
    rest = collections.defaultdict(list)
    counts = collections.Counter()
    used = {record["kapt"] for record in records if record.get("kapt")}
    for item in listed:
        if item["kaptCode"] in used:
            continue
        place = group(item["bjdCode"][:5]), " ".join(filter(None, (item.get("as3"), item.get("as4"))))
        name = norm(item["kaptName"])
        same = [r for r in by_dong[place] if not r.get("kapt") and name in {norm(n) for n in r["names"]}]
        if len(same) == 1:
            same[0]["kapt"] = item["kaptCode"]
            counts["same name"] += 1
        else:
            rest[place].append((name, item["kaptCode"]))

    def alike(record, name):
        return any(len(short) >= 2 and short in long and digits(short) == digits(long)
                   for other in {norm(n) for n in record["names"]}
                   for short, long in [sorted((other, name), key=len)])

    for place, items in rest.items():
        free = [r for r in by_dong[place] if not r.get("kapt")]
        pairs = [(record, code) for name, code in items for record in free if alike(record, name)]
        per_record = collections.Counter(id(record) for record, _ in pairs)
        per_code = collections.Counter(code for _, code in pairs)
        for record, code in pairs:
            if per_record[id(record)] == 1 and per_code[code] == 1:
                record["kapt"] = code
                counts["similar name"] += 1
    counts["listed"] = len(listed)
    counts["left"] = sum(map(len, rest.values())) - counts["similar name"]
    return counts


def add_kapt_addresses(records, bases):
    """Match the K-apt 단지 left over by name through their road address or lot."""
    by_road, by_lot = collections.defaultdict(list), collections.defaultdict(list)
    used = {record["kapt"] for record in records if record.get("kapt")}
    for record in records:
        if record["type"] == "apt" and not record.get("kapt"):
            area = group(record["region"])
            by_road[area, record["road"]].append(record)
            by_lot[area, record["dong"], record["jibun"]].append(record)
    counts = collections.Counter()
    for code, base in bases.items():
        if not base or code in used:
            continue
        area = group(str(base.get("bjdCode") or "")[:5])
        road = re.search(r"(\S+(?:로|길)) ?(\d+(?:-\d+)?)(?!\S)", base.get("doroJuso") or "")
        lot = re.match(r"(.*?\s산?\s?\d+(?:-\d+)?)(?!\S)", base.get("kaptAddr") or "")
        row = {"k-아파트명": base.get("kaptName") or "", "k-전체세대수": base.get("kaptdaCnt"),
               "k-사용검사일-사용승인일": str(base.get("kaptUsedate") or "")}
        name, units = norm(row["k-아파트명"]), number(row["k-전체세대수"])
        found = by_road[area, f"{road[1]} {road[2]}"] if road else []
        if not found and lot:
            found = by_lot[(area, *split_address(lot[1])[1:])]
        found = [r for r in found if not r.get("kapt")
                 and fits(r, row, name in {norm(n) for n in r["names"]})]
        if found:
            best = min(found, key=lambda r: abs((r["units"] or 0) - units) if units else 0)
            best["kapt"] = code
            counts["address"] += 1
        else:
            counts["no match"] += 1
    return counts


def from_id_file(rows, regions, date=None):
    """Records of the 단지 식별정보 file for the given 시도 codes."""
    out = []
    for row in rows:
        region = row["필지고유번호"][:5]
        if region[:2] not in regions or row["단지종류"] not in KINDS:
            continue
        gu, dong, jibun = split_address(row["주소"])
        names = [row[k] for k in ("단지명_공시가격", "단지명_건축물대장", "단지명_도로명주소")]
        out.append({
            "source_id": row["단지고유번호"], "region": region, "gu": gu, "dong": dong,
            "jibun": jibun, "bjd": row["필지고유번호"][:10], "road": row["도로명주소"],
            "type": KINDS[row["단지종류"]], "names": list(dict.fromkeys(n for n in names if n)),
            "built": year(row["사용승인일"]), "units": number(row["세대수"]),
            "units_from": {"source": "한국부동산원 단지 식별정보", "date": date},
            "lat": None, "lng": None, "parking": None, "school": None,
        })
    return out


def road_address(row):
    """The split columns are shifted for some 동, so read the full address first."""
    found = re.search(r"(\S+(?:로|길)) ?(\d+(?:-\d+)?)(?!\S)", row["kapt도로명주소"])
    return f"{found[1]} {found[2]}" if found else f"{row['주소(도로명)']} {row['주소(도로상세주소)']}".strip()


def spaces(total, units):
    """주차대수, or None. Some rows hold a placeholder such as 1 space for 834 세대."""
    total = number(total)
    return None if total is None or (units and not 0.1 * units <= total <= 5 * units) else total


def fits(record, row, same_name):
    """Can this row describe this record? Rejects rebuilt sites and separate 임대 blocks."""
    built, units = year(row["k-사용검사일-사용승인일"]), number(row["k-전체세대수"])
    same_year = bool(built and record["built"] and abs(built - record["built"]) <= 1)
    ratio = units / record["units"] if units and record["units"] else None
    same_size = ratio is not None and 0.95 <= ratio <= 1.05
    if same_size and (same_name or same_year):
        return True
    if "임대" in row["k-아파트명"] and not any("임대" in n for n in record["names"]):
        return False
    if ratio is not None and not 0.7 <= ratio <= 4:  # one part of a larger 단지, or the reverse
        return False
    return same_name or same_year


def add_seoul(records, seoul):
    """Copy 주차대수, 세대수 and coordinates of the Seoul list onto the records.

    Match by road address, then by 동 and name, then by 동, build year and exact
    세대수 when only one 단지 fits. Rows without a match become records of their
    own. Returns counts for the report.
    """
    by_road, by_dong, codes = collections.defaultdict(list), collections.defaultdict(list), {}
    for record in records:
        codes[record["gu"]] = record["region"]
        by_road[record["region"], record["road"]].append(record)
        by_dong[record["region"], record["dong"]].append(record)
    original = {id(r): {norm(n) for n in r["names"]} for r in records}

    counts, taken = collections.Counter(), set()
    for row in sorted(seoul, key=lambda r: "임대" in r["k-아파트명"]):
        region = codes.get(row["주소(시군구)"])
        if not region:
            counts["no region"] += 1
            continue
        road, dong, name = road_address(row), row["주소(읍면동)"], norm(row["k-아파트명"])
        units, built = number(row["k-전체세대수"]), year(row["k-사용검사일-사용승인일"])

        def named(record):
            return bool(name) and name in original[id(record)]

        near = [r for r in by_dong[region, dong] if id(r) not in taken]
        steps = {
            "road address": [r for r in by_road[region, road] if road and id(r) not in taken
                             and fits(r, row, named(r))],
            "name": [r for r in near if named(r) and fits(r, row, True)],
            "year and size": [r for r in near if units and units >= 50 and units == r["units"]
                              and built and built == r["built"]],
        }
        record = None
        for how, found in steps.items():
            if found and (len(found) == 1 or how != "year and size"):
                record = min(found, key=lambda r: (
                    r["type"] != "apt", abs((r["units"] or 0) - units) if units else 0, not named(r)))
                counts[how] += 1
                break
        if not record:
            counts["not in the ID file"] += 1
            lot = row["나머지주소"] if re.fullmatch(r"\d+(-\d+)?", row["나머지주소"]) else None
            record = {
                "source_id": row["k-아파트코드"], "region": region, "gu": row["주소(시군구)"],
                "dong": dong, "jibun": lot, "bjd": None, "road": road, "type": "apt",
                "names": [], "built": built, "units": units,
                "units_from": {"source": SEOUL, "date": None},
                "lat": None, "lng": None, "parking": None, "school": None,
            }
            records.append(record)
        taken.add(id(record))
        record["kapt"] = row["k-아파트코드"]
        if row["k-아파트명"] and row["k-아파트명"] not in record["names"]:
            record["names"].append(row["k-아파트명"])
        total = spaces(row["주차대수"], units)
        if total:
            record["parking"] = {"total": total, "above": None, "below": None,
                                 "units": units, "source": SEOUL}
        lng, lat = number(row["좌표X"]), number(row["좌표Y"])
        if lat and lng and 37.4 < lat < 37.72 and 126.7 < lng < 127.2:
            record["lat"], record["lng"], record["point"] = lat, lng, "official"
    return counts

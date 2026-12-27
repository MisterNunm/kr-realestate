"""공급면적 (전용 + 주거공용) per 전용면적, from the 전유공용면적 records of 건축물대장.

The register lists every shared part of a unit by use. 주거공용 is what the unit
shares inside its own building: 계단, 복도, 승강기, 벽체. 주차장, 기계실, 관리사무소
and similar rooms are 기타공용 and are left out.
"""

import collections
import math
import re
import statistics

SHARED = re.compile(r"계단|복도|승강|엘리베|엘레베|홀|벽체|현관|코아|코어|주거공용|주거 공용")
OTHER = re.compile(r"주차|기계|전기|관리|경비|노인|경로|주민|복리|부대|커뮤니티|피트니스|펌프|물탱크|저수|발전|"
                   r"방재|대피|정화|창고|보육|어린이|독서|근린|상가|지하|쓰레기|재활용|휀|팬룸|통신|MDF", re.I)


def pages(total, size=100, most=5):
    """Up to `most` page numbers, spread evenly so that different units turn up."""
    last = max(1, -(-total // size))
    return sorted({1 + round(i * (last - 1) / (most - 1)) for i in range(most)}) if last > 1 else [1]


def units(items):
    """Group rows into units. The first and last unit of a page may be cut off."""
    groups = {}
    for item in items:
        key = item.get("mgmBldrgstPk"), item.get("dongNm"), item.get("hoNm")
        groups.setdefault(key, []).append(item)
    return list(groups.values())


def _area(row):
    try:
        value = float(row.get("area"))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def unit_supply(rows):
    """(전용, 공급) of one unit, or None if the register does not say it clearly."""
    own = [_area(r) for r in rows if str(r.get("exposPubuseGbCd")) == "1"
           and "아파트" in f"{r.get('mainPurpsCdNm')}{r.get('etcPurps')}"]
    if len(own) != 1 or own[0] is None:
        return None
    shared = 0.0
    for row in rows:
        use = str(row.get("etcPurps") or "")
        if str(row.get("exposPubuseGbCd")) == "2" and SHARED.search(use) and not OTHER.search(use):
            part = _area(row)
            if part is not None:
                shared += part
    supply = own[0] + shared
    if supply <= 0:
        return None
    # Outside this range the shared parts are missing or mixed with other rooms.
    return (round(own[0], 2), round(supply, 2)) if 0.6 <= own[0] / supply <= 0.88 else None


def summarise(found_pages, total, size=100):
    """{전용: 공급}, using the median when units of one size differ slightly."""
    sizes = collections.defaultdict(list)
    for number, items in found_pages:
        groups = units(items)
        if number > 1:
            groups = groups[1:]
        if number * size < total:
            groups = groups[:-1]
        for rows in groups:
            pair = unit_supply(rows)
            if pair:
                sizes[pair[0]].append(pair[1])
    return {f"{own:.2f}": round(statistics.median(v), 2) for own, v in sorted(sizes.items())
            if max(v) - min(v) <= 0.05 * own}


def for_areas(table, areas):
    """공급면적 in the order of `areas`, or None when no size is known."""
    known = [(float(own), supply) for own, supply in (table or {}).items()]
    out = []
    for area in areas:
        near = [(abs(own - area), supply) for own, supply in known if abs(own - area) <= 0.05]
        out.append(min(near)[1] if near else None)
    return out if any(out) else None

"""Temporary: how many 단지 without a point does each public list place, and how exact is it?"""
import glob, gzip, json, re, statistics
from buildings import enrich, places, sources
from buildings.regions import group
records = [r for r in enrich.load("buildings.jsonl.gz") if r["type"] == "apt"]
by_road, by_lot = {}, {}
for r in records:
    if r.get("road"): by_road.setdefault(r["road"], []).append(r)
    if r["jibun"]: by_lot.setdefault((r["dong"].split()[-1], r["jibun"]), []).append(r)
GU = {r["region"]: r["gu"] for r in records if r["gu"]}
SIDO = {"11": "서울", "28": "인천", "41": "경기"}
everything = {}
def fits(r, text):
    gu = GU.get(r["region"], "")
    parts = re.findall(r"\S+?[시군구]", gu) or [gu]
    return SIDO[r["region"][:2]] in text and (not gu or parts[-1][:2] in text)
def run(name):
    try: rows = sources.portal_standard(name.split()[0])
    except Exception as e: return print("##", name, "failed", type(e).__name__, str(e)[:150])
    keys = list(rows[0]); hits = {}
    for row in rows:
        try: point = float(row.get("위도") or 0), float(row.get("경도") or 0)
        except ValueError: continue
        if not 36.5 < point[0] < 38.5: continue
        road = next((row[k] for k in keys if "도로명주소" in k and row[k]), ""); lot = next((row[k] for k in keys if "지번주소" in k and row[k]), "")
        text = road + " " + lot + " " + row.get("제공기관명", "")
        found = re.search(r"(\S+(?:로|길))\s*(\d+(?:-\d+)?)(?![\d가-힣])", road); at = re.search(r"(\S+[동리가])\s+(산?)\s*(\d+(?:-\d+)?)", lot)
        group_ = (by_road.get(f"{found[1]} {found[2]}", []) if found else []) + (by_lot.get((at[1], at[2] + re.sub(r"-0+$", "", at[3])), []) if at else [])
        label = next((row[k] for k in keys if k.endswith("명") and k != "제공기관명" and row[k]), "")
        for r in {id(r): r for r in group_}.values():
            if fits(r, text): hits.setdefault(id(r), (r, []))[1].append((point, label))
    off = [places.metres(p[0][0], (r["lat"], r["lng"])) for r, p in hits.values() if r["lat"]]
    new = [(r, p) for r, p in hits.values() if not r["lat"]]
    q = statistics.quantiles(off, n=10) if len(off) > 10 else []
    print("##", name, len(rows), "rows; known 단지 hit", len(off), "median", round(statistics.median(off)) if off else None, "90%", round(q[-1]) if q else None, "; NEW", len(new), "300+", sum((r["units"] or 0) >= 300 for r, _ in new))
    for r, p in sorted(new, key=lambda n: -(n[0]["units"] or 0))[:8]: print("   ", r["names"][0], r["dong"], r["units"], p[0])
    for r, p in new: everything.setdefault(id(r), []).append(name)
for n in ("15013115 전기차", "15013109 도서관", "15012891 어린이보호구역", "15013094 CCTV", "15012896 주차장", "15139214 의류수거함", "15013112 금연구역", "15028200 ?", "15034533 자전거?", "15012892 공중화장실", "15025459 무인민원?", "15034534 무인택배?", "15107934 ?", "15013106 ?", "15013104 ?", "15013111 ?"):
    run(n)
print("## placed by any list:", len(everything), "of", sum(not r["lat"] for r in records))

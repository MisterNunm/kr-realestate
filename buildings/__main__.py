"""python -m buildings check | collect | enrich | locate FILE..."""

import argparse
import collections
import datetime
import os
import time
from concurrent.futures import ThreadPoolExecutor

from collector.regions import SIDO

from . import api, deals, enrich, match, regions

USED = ("apt", "offi")  # 연립 and 다세대 are not on the page
FACILITIES = "놀이시설 and 전기차 충전소, with names " + datetime.date.today().strftime("%Y-%m")
ADDRESS_POINTS = os.path.join(os.path.dirname(__file__), "address-points.jsonl.gz")
OLD_FILE = "raw/buildings-11.jsonl.gz"  # 서울 only, until the first 수도권 run


def report(records):
    """How complete is each field, by 단지 and by household?"""
    groups = collections.defaultdict(list)
    for record in records:
        groups[record["type"]].append(record)
        if record["type"] == "apt":
            units = record["units"] or (record["parking"] or {}).get("units") or 0
            size = "300+" if units >= 300 else "150-299" if units >= 150 else "50-149" if units >= 50 else "1-49"
            groups[f"apt {SIDO[record['region'][:2]][0]} {size} 세대"].append(record)
            groups[f"apt {SIDO[record['region'][:2]][0]}"].append(record)
    print(f"{'group':<18}{'단지':>7}{'parking':>9}{'by 세대':>9}{'coords':>9}{'school':>9}")
    for name, group in sorted(groups.items()):
        def share(field, weight=lambda r: 1):
            whole = sum(map(weight, group))
            return sum(weight(r) for r in group if r[field]) / whole if whole else 0
        print(f"{name:<18}{len(group):>7}{share('parking'):>9.1%}"
              f"{share('parking', lambda r: r['units'] or 0):>9.1%}"
              f"{share('lat'):>9.1%}{share('school'):>9.1%}")


def lots_of(records):
    return [" ".join(api.lot_params(r).values()) for r in records]


def look_up(client, records, folder, limit, minutes):
    """Fill the caches from both APIs at the same time. They have separate daily limits.

    서울 아파트 come first, then 경기 and 인천, then 오피스텔. The biggest 단지 lead each group,
    and a new 단지 of unknown size counts as 300 세대.
    """
    start = time.monotonic()
    ranked = sorted((r for r in records if r["type"] in USED),
                    key=lambda r: (r["type"] != "apt", r["region"][:2] != "11", -(r["units"] or 300)))

    def kapt():
        # 단지 without 주차 first. The rest only gain the 지상/지하 split.
        codes = [r["kapt"] for r in sorted(ranked, key=lambda r: r["parking"] is not None) if r.get("kapt")]
        api.fill(f"{folder}/kapt.jsonl.gz", codes, lambda code: api.kapt_detail(client, code),
                 limit, start + minutes * 60, workers=4, old=f"{folder}/kapt-11.jsonl.gz")

    def register():
        # Without K-apt first: for the others the K-apt lookup may already be enough.
        missing = [r for r in ranked if not r["parking"] and api.lot_params(r)]
        missing.sort(key=lambda r: (r["type"] != "apt", bool(r.get("kapt"))))
        api.fill(f"{folder}/register.jsonl.gz", lots_of(missing), lambda lot: api.register(client, lot),
                 limit, start + minutes * 36, old=f"{folder}/register-11.jsonl.gz")
        api.fill(f"{folder}/supply.jsonl.gz", lots_of(r for r in ranked if r["type"] == "apt" and api.lot_params(r)),
                 lambda lot: api.supply_table(client, lot), limit // 3, start + minutes * 60)

    with ThreadPoolExecutor(2) as pool:
        for job in [pool.submit(kapt), pool.submit(register)]:
            job.result()


def apply_caches(records, folder):
    """Use every answer collected so far. K-apt wins over 건축물대장."""
    def cache(name):
        return api.read_cache(f"{folder}/{name}.jsonl.gz") or api.read_cache(f"{folder}/{name}-11.jsonl.gz")
    api.apply_kapt(records, cache("kapt"))
    api.apply_register(records, cache("register"))
    tables = cache("supply")
    for record in records:
        if api.lot_params(record):
            record["supply"] = tables.get(" ".join(api.lot_params(record).values())) or None
    print("supply known for", sum(bool(r.get("supply")) for r in records), "단지")


def collect(path, limit, minutes):
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    print("DATA_GO_KR_KEY:", "set" if key else "missing, so only the public files are used")
    client, folder = api.Client(key), os.path.dirname(path) or "."
    start = time.monotonic()
    if key and limit and not (client.reachable() and api.smoke(client)):
        raise SystemExit("The APIs do not answer properly from this machine. Run the workflow again.")
    from . import facilities, places, schools, shapes, sources  # needs requirements.txt

    def file(dataset):
        name, raw = sources.portal_file(dataset)
        print(name)
        return raw

    name, raw = sources.portal_file(sources.ID_FILE)
    print(name)
    records = match.from_id_file(sources.rows(raw), set(regions.SIDO), sources.file_date(name))
    seoul_records = [r for r in records if r["region"][:2] == "11"]
    before = len(seoul_records)
    seoul = sources.seoul_list()
    if len(seoul) < 2000:
        raise RuntimeError(f"the Seoul list has only {len(seoul)} rows")
    print(f"서울시 공동주택 아파트 정보: {len(seoul)} rows, matched by",
          dict(match.add_seoul(seoul_records, seoul)))
    records += seoul_records[before:]
    apartments = deals.read(folder, "apt", "apt-trade-*", f"apt-rent-*-{datetime.date.today().year}")
    found = deals.new_apartments(apartments, records), deals.offi(folder, records)
    print(f"only in the deals: {len(found[0])} 아파트 단지, {len(found[1])} 오피스텔 lots")
    records += found[0] + found[1]

    if key:
        codes = [c for sido in ("28", "41") for c in SIDO[sido][1]]
        codes += [c for group in regions.GROUPS.values() for c in group if c not in codes]
        lists = api.fill(f"{folder}/kapt-list.jsonl.gz", codes, lambda code: api.kapt_list(client, code),
                         len(codes), time.monotonic() + 1200, workers=2)
        print("K-apt list:", dict(match.add_kapt_list(records, [i for v in lists.values() for i in v])))
        used = {r["kapt"] for r in records if r.get("kapt")}
        left = [i["kaptCode"] for v in lists.values() for i in v if i["kaptCode"] not in used]
        bases = api.fill(f"{folder}/kapt-base.jsonl.gz", left, lambda code: api.kapt_base(client, code),
                         limit, time.monotonic() + minutes * 6, workers=4)  # a tenth of the time
        print("K-apt by address:", dict(match.add_kapt_addresses(records, bases)))

    spots = places.Places.load(ADDRESS_POINTS, "위치정보요약DB")
    if spots:
        print("located by the address file:", spots.apply(records, USED))
    zips, rest, sites = shapes.files(folder), records, None
    if zips:
        sites = shapes.site_centres(zips, records)
        check_places(records, "site", sites.find)
        print("located by building shapes:", sites.apply(records, USED, replace=lambda old, new: True))
        rest = [r for r in records if not sites.find(r)]
    info = sources.portal_info(sources.SHOPS)
    shops = places.Places.load(f"{folder}/shop-points.jsonl.gz", info[0])
    if not shops:  # a new file four times a year, and a slow download
        shops = places.Places()
        used = places.add_shops(shops, sources.portal_file(sources.SHOPS, info)[1])
        shops.save(f"{folder}/shop-points.jsonl.gz", info[0])
        print(f"{info[0]}: {used} shops used")
    print("shop points:", len(shops.points))
    check_places(records, "shop", shops.find)
    # Some points of the Seoul list are wrong by up to 19 km. With a shape too, the shop agreed
    # with the shape in 59 of 64 such cases, so a shop far from the list wins.
    print("located by shops:", shops.apply(
        rest, USED, "shop", lambda old, new: places.metres(old, new) > 500))
    if key:
        known = places.Places.load(f"{folder}/facility-points.jsonl.gz", FACILITIES)
        if not known:  # new each month, and about 450 pages
            known = facilities.collect(list(facilities.playgrounds(key)) + list(facilities.chargers(key)))
            known.save(f"{folder}/facility-points.jsonl.gz", FACILITIES)
        print("road addresses of 놀이시설 and 충전소:", len(known.points))
        check_places(records, "facility", known.find)
        print("located by 놀이시설 and 충전소:", known.apply(
            [r for r in records if not r["lat"]], USED, "facility"))
        print("놀이시설 names against known points:", facilities.name_check(known, records))
        print("located by the name of a 놀이시설:", facilities.apply_names(known, records))
    print("located by the same road address:", places.apply_same_address(records))
    print("아파트 without a location:", dict(collections.Counter(
        r["region"][:2] for r in records if r["type"] == "apt" and not r["lat"])))

    zones = schools.Zones(file(sources.ZONE_FILE), sources.portal_standard(sources.LINK_TABLE))
    check_schools(records, shops, zones)
    for record in records:
        if record["lat"]:
            # Every 동 counts, because a 통학구역 can end inside a 단지.
            dongs = shapes.homes_of(sites, record) if sites else ()
            record["school"] = (schools.merge([(name, zones.at(lat, lng)) for name, lat, lng in dongs])
                                or zones.at(record["lat"], record["lng"], margin(record)))
            if record["school"] and not dongs:
                near = zones.near(record["lat"], record["lng"], 200 if (record["units"] or 0) >= 300 else 50)
                record["school"].update({"near": near} if near else {})
    check_split(records)
    apply_caches(records, folder)
    if key and limit:
        look_up(client, records, folder, limit, minutes - (time.monotonic() - start) / 60)
        apply_caches(records, folder)
    # 빌라 were only needed to notice lots with more than one 단지.
    records = [r for r in records if r["type"] in USED]
    report(records)
    enrich.save(path, records)


def locate(path, files):
    """Keep only the points of our 단지 from the 위치정보요약DB. The file itself stays private."""
    from . import places  # needs requirements.txt
    spots = places.Places()
    places.add_address_files(spots, files)
    spots.keep(enrich.load(path))
    spots.save(ADDRESS_POINTS, "위치정보요약DB")
    print(f"{ADDRESS_POINTS}: {len(spots.points)} 단지 addresses")


def margin(record):
    """Metres around a point in which the 통학구역 must not change, or the school stays empty.

    On 5,583 단지 of the Seoul list a shop point gave the school of the official point in
    99.2% of cases under 300 세대 and in 97.6% above, there with 25 m. More metres
    empty many schools and correct few.
    """
    large = record["type"] == "apt" and (record["units"] or 300) >= 300
    return 25 if record["point"] in ("shop", "facility") and large else 0


def check_places(records, name, find):
    """Where a record has a point already, how far off is the one from another source?"""
    from . import places
    far = []
    for record in records:
        point = record["lat"] and find(record)
        if point:
            far.append(places.metres(point, (record["lat"], record["lng"])))
    if far:
        far.sort()
        print(f"{name} points against the Seoul list: {len(far)} 단지, half within {far[len(far) // 2]:.0f} m,",
              f"90% within {far[len(far) * 9 // 10]:.0f} m, {sum(d > 500 for d in far)} over 500 m")


def check_schools(records, shops, zones):
    """How often does a shop point give the school of the official point, for each margin?"""
    for large in (False, True):
        pairs = [(zones.at(r["lat"], r["lng"]), shops.find(r)) for r in records
                 if r["lat"] and r["point"] == "official" and ((r["units"] or 0) >= 300) == large]
        pairs = [(school, point) for school, point in pairs if school and point]
        for metres in (0, 25, 50, 75, 100, 150, 200):
            given = [(school, zones.at(*point, metres)) for school, point in pairs]
            given = [(a, b) for a, b in given if b]
            if given:
                print(f"school from a shop point, {'300+' if large else 'under 300'} 세대, margin {metres} m:",
                      f"{len(given) / len(pairs):.1%} given, {sum(a == b for a, b in given) / len(given):.2%} right,",
                      f"{len(pairs)} 단지")


def check_split(records):
    split = [r for r in records if (r["school"] or {}).get("split")]
    print("단지 in more than one 통학구역:", len(split), "of", sum(bool(r["school"]) for r in records),
          "- not tested per building, with another zone near:", sum("near" in (r["school"] or {}) for r in records))
    for record in sorted(split, key=lambda r: -(r["units"] or 0))[:12]:
        print(" ", record["names"][0], record["dong"], record["units"],
              [(part["names"], part["count"], part["buildings"][:4]) for part in record["school"]["by"]])


def main():
    parser = argparse.ArgumentParser(prog="buildings")
    parser.add_argument("command", choices=["check", "collect", "enrich", "locate"])
    parser.add_argument("files", nargs="*", help="위치정보요약DB files for locate")
    parser.add_argument("--file", default="raw/buildings.jsonl.gz")
    parser.add_argument("--data", default="site/data")
    parser.add_argument("--limit", type=int, default=4500, help="most lookups per API and run")
    parser.add_argument("--minutes", type=float, default=240, help="stop the lookups after this long")
    args = parser.parse_args()
    if args.command == "check":
        from . import sources
        if not (sources.reachable() and api.Client("").reachable()):
            print("This machine cannot reach the Korean sites.")
            raise SystemExit(75)  # the workflow tells this from a real error
    elif args.command == "collect":
        collect(args.file, args.limit, args.minutes)
    elif args.command == "locate":
        locate(args.file, args.files)
    elif args.command == "enrich" and not os.path.exists(args.file) and os.path.exists(OLD_FILE):
        enrich.enrich(args.data, enrich.load(OLD_FILE))
    elif not os.path.exists(args.file):
        print(f"{args.file} does not exist yet, so building info stays empty")
    else:
        enrich.enrich(args.data, enrich.load(args.file))


if __name__ == "__main__":
    main()

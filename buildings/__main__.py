"""python -m buildings collect | enrich"""

import argparse
import collections
import os

from . import api, enrich, match


def report(records):
    """How complete is each field, by 단지 and by household?"""
    groups = collections.defaultdict(list)
    for record in records:
        groups[record["type"]].append(record)
        if record["type"] == "apt":
            units = record["units"] or (record["parking"] or {}).get("units") or 0
            size = "300+" if units >= 300 else "150-299" if units >= 150 else "50-149" if units >= 50 else "1-49"
            groups[f"apt {size} 세대"].append(record)
            groups[f"apt {record['gu']}"].append(record)
    print(f"{'group':<18}{'단지':>7}{'parking':>9}{'by 세대':>9}{'coords':>9}{'school':>9}")
    for name, group in sorted(groups.items()):
        def share(field, weight=lambda r: 1):
            whole = sum(map(weight, group))
            return sum(weight(r) for r in group if r[field]) / whole if whole else 0
        print(f"{name:<18}{len(group):>7}{share('parking'):>9.1%}"
              f"{share('parking', lambda r: r['units'] or 0):>9.1%}"
              f"{share('lat'):>9.1%}{share('school'):>9.1%}")


def add_api_parking(client, records, folder, limit):
    codes = [r["kapt"] for r in records if r.get("kapt")]
    api.apply_kapt(records, api.fill(f"{folder}/kapt-11.jsonl.gz", codes,
                                     lambda code: api.kapt_detail(client, code), limit))
    # Biggest 단지 first. 빌라 wait for phase 3 because there are 90,000 of them.
    missing = [r for r in records if r["type"] == "apt" and not r["parking"] and api.lot_params(r)]
    missing.sort(key=lambda r: -(r["units"] or 0))
    lots = [" ".join(api.lot_params(r).values()) for r in missing]
    api.apply_register(records, api.fill(f"{folder}/register-11.jsonl.gz", lots,
                                         lambda lot: api.register(client, lot), limit))


def collect(path, limit):
    from . import schools, sources  # needs requirements.txt

    name, raw = sources.portal_file(sources.ID_FILE)
    records = match.from_id_file(sources.rows(raw), {"11"})
    print(f"{name}: {len(records)} records in 서울")
    seoul = sources.seoul_list()
    if len(seoul) < 2000:
        raise RuntimeError(f"the Seoul list has only {len(seoul)} rows")
    print(f"서울시 공동주택 아파트 정보: {len(seoul)} rows,",
          sum(bool(match.number(r["주차대수"])) for r in seoul), "with 주차대수")
    print("matched by", dict(match.add_seoul(records, seoul)))

    name, zipped = sources.portal_file(sources.ZONE_FILE)
    zones = schools.Zones(zipped, sources.portal_standard(sources.LINK_TABLE))
    linked = sum(bool(zones.schools.get(r["HAKGUDO_ID"])) for r in zones.records)
    print(f"{name}: {len(zones.records)} zones in 수도권, {linked} linked to a school")
    for record in records:
        if record["lat"]:
            record["school"] = zones.at(record["lat"], record["lng"])
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    print("DATA_GO_KR_KEY:", "set" if key else "missing, so only the public files are used")
    if key and api.smoke(api.Client(key)):
        add_api_parking(api.Client(key), records, os.path.dirname(path) or ".", limit)
    report(records)
    enrich.save(path, records)


def main():
    parser = argparse.ArgumentParser(prog="buildings")
    parser.add_argument("command", choices=["collect", "enrich"])
    parser.add_argument("--file", default="raw/buildings-11.jsonl.gz")
    parser.add_argument("--data", default="site/data")
    parser.add_argument("--limit", type=int, default=4500, help="most lookups per API and run")
    args = parser.parse_args()
    if args.command == "collect":
        collect(args.file, args.limit)
    elif not os.path.exists(args.file):
        print(f"{args.file} does not exist yet, so building info stays empty")
    else:
        enrich.enrich(args.data, enrich.load(args.file))


if __name__ == "__main__":
    main()

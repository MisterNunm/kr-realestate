"""Writes bus routes and stops: python -m pipeline.commute.build_bus <download folder> <output .json.gz> [<raw folder of tago_bus>]"""

import gzip
import json
import sys
from pathlib import Path

from . import seoul_bus, tago_bus


def joined(a, b):
    shift = len(a["stops"])
    return {"stops": a["stops"] + b["stops"],
            "routes": a["routes"] + [[name, every, [s + shift for s in order], times]
                                     for name, every, order, times in b["routes"]],
            "others": a["others"], "complete": b["complete"]}


def main(folder, output, raw=None):
    folder, output = Path(folder), Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    if not all((folder / name).exists() for name in seoul_bus.FILES):
        seoul_bus.download(folder)
    data, speeds = seoul_bus.load(folder)
    if len(data["routes"]) < 500:
        raise RuntimeError("too few bus routes, so the files may have changed")
    if raw:
        print(f"km/h on 서울 routes, used for 인천 and 경기: {speeds}")
        data = joined(data, tago_bus.load(raw, speeds))
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, "wt", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, separators=(",", ":"))
    print(f"{output}: {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])

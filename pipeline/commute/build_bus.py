"""Writes bus routes and stops: python -m pipeline.commute.build_bus <download folder> <output .json.gz>"""

import gzip
import json
import sys
from pathlib import Path

from . import seoul_bus


def main(folder, output):
    folder, output = Path(folder), Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    if not all((folder / name).exists() for name in seoul_bus.FILES):
        seoul_bus.download(folder)
    data = seoul_bus.load(folder)
    if len(data["routes"]) < 500:
        raise RuntimeError("too few bus routes, so the files may have changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, "wt", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, separators=(",", ":"))
    print(f"{output}: {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])

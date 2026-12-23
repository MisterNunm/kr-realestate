"""Writes the 서울 road network with speeds: python -m pipeline.commute.build_roads <download folder> <output .json.gz>"""

import csv
import gzip
import io
import json
import sys
import zipfile
from pathlib import Path

from . import seoul_roads

SPEEDS = "15069020"


def download_speeds(path):
    """Keeps the 서울 rows of the nationwide hourly file, which is about 575 MB."""
    from buildings.sources import portal_file

    _, raw = portal_file(SPEEDS)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        # The archive repeats the same file. Its name says 시간대별, but zip names can be garbled.
        biggest = max(archive.infolist(), key=lambda item: item.file_size)
        with archive.open(biggest) as probe:
            encoding = "utf-8-sig" if probe.read(3) == b"\xef\xbb\xbf" else "cp949"
        with archive.open(biggest) as source, gzip.open(path, "wt", encoding="utf-8", newline="") as out:
            rows = csv.reader(io.TextIOWrapper(source, encoding=encoding, newline=""))
            writer = csv.writer(out)
            header = next(rows)
            if header != ["지역", "링크아이디", "도로명", "시간대별", "평균속도"]:
                raise ValueError(f"unexpected columns: {header}")
            writer.writerow(header)
            writer.writerows(row for row in rows if row[0].startswith("서울"))


def main(folder, output):
    folder, output = Path(folder), Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    if not all((folder / name).exists() for name in seoul_roads.FILES):
        seoul_roads.download(folder)
    if not (folder / "speeds.csv.gz").exists():
        download_speeds(folder / "speeds.csv.gz")
    speeds, names = seoul_roads.read_speeds(folder / "speeds.csv.gz")
    print(f"average km/h by hour: {seoul_roads.hourly_average(speeds)}")
    links, periods = seoul_roads.load(folder, speeds, names)
    known = sum(link.id in periods["peak"] and link.id in periods["offpeak"] for link in links)
    print(f"{len(links)} road links, {known} with speeds, {sum(l.main for l in links)} on main roads")
    if known < len(links) * 0.8:
        raise RuntimeError("too few links have a speed, so the link ids no longer match")
    rows = [
        [link.id, link.name, link.main, link.points,
         *(round(periods[p][link.id], 1) if link.id in periods[p] else None for p in ("peak", "offpeak"))]
        for link in links
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, "wt", encoding="utf-8") as file:
        json.dump(rows, file, ensure_ascii=False, separators=(",", ":"))
    print(f"{output}: {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])

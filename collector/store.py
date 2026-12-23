"""Raw API rows on disk, one gzip file per type, deal kind, 시도 and year.

Each line of a file is one 시군구 and month:
{"region": "11680", "month": "202401", "fetched": "2026-12-23", "items": [...]}
Items keep the API's own field names and values. The files are kept as assets
of the GitHub Release "raw-data", because committing them would bloat the repo.
"""

import gzip
import json
import os
import subprocess

RELEASE = "raw-data"


class Store:
    def __init__(self, folder, release=False):
        self.folder = folder
        self.release = release

    @staticmethod
    def name(kind, sido, year):
        return f"{kind[0]}-{kind[1]}-{sido}-{year}.jsonl.gz"

    def read(self, kind, sido, year):
        """Yield records one at a time, because a year can be large."""
        path = os.path.join(self.folder, self.name(kind, sido, year))
        if os.path.exists(path):
            with gzip.open(path, "rt", encoding="utf-8") as file:
                for line in file:
                    yield json.loads(line)

    def load(self, kind, sido, year):
        """Return {(region, month): record}."""
        return {(r["region"], r["month"]): r for r in self.read(kind, sido, year)}

    def save(self, kind, sido, year, records):
        os.makedirs(self.folder, exist_ok=True)
        path = os.path.join(self.folder, self.name(kind, sido, year))
        with gzip.open(path + ".tmp", "wt", encoding="utf-8") as file:
            for key in sorted(records):
                file.write(json.dumps(records[key], ensure_ascii=False, separators=(",", ":")) + "\n")
        os.replace(path + ".tmp", path)
        if self.release:
            subprocess.run(["gh", "release", "upload", RELEASE, path, "--clobber"], check=True)

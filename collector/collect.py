"""Fetch missing and recent months into the raw store."""

import time
from concurrent.futures import ThreadPoolExecutor

from .api import SERVICES, ApiError, GaveUp, QuotaExceeded
from .regions import SIDO

START_YEAR = 2017
WORKERS = 4
MAX_GAVE_UP = 8  # failing months per API before the run stops asking it


def months_of(year, today):
    last = today.month if year == today.year else 12
    return [f"{year}{month:02d}" for month in range(1, last + 1)]


def recent_months(today, count):
    index = today.year * 12 + today.month - 1
    return {f"{i // 12}{i % 12 + 1:02d}" for i in range(index - count + 1, index + 1)}


def collect(client, store, today, refresh=3, minutes=300, clock=time.monotonic, log=print):
    """Newest year first, so the site is useful before the backfill ends.

    Return True when nothing is missing. Every finished year is saved, so an
    interrupted or quota-limited run continues where it stopped.
    """
    deadline = clock() + minutes * 60
    recent = recent_months(today, refresh)
    stopped = {}
    gave_up = {kind: [] for kind in SERVICES}
    failed = False

    for year in range(today.year, START_YEAR - 1, -1):
        for sido, (_, regions) in SIDO.items():
            for kind in SERVICES:
                if kind in stopped:
                    continue
                records = store.load(kind, sido, year)
                todo = [
                    (region, month)
                    for region in regions for month in months_of(year, today)
                    if (region, month) not in records
                    or (month in recent and records[region, month]["fetched"] != str(today))
                ]
                if not todo:
                    continue

                def fetch(key):
                    if kind in stopped or clock() > deadline:
                        return None
                    try:
                        return client.month(kind, *key)
                    except QuotaExceeded as error:
                        stopped[kind] = f"daily limit reached: {error}"
                    except GaveUp as error:
                        log(str(error))
                        gave_up[kind].append(key)
                        if len(gave_up[kind]) >= MAX_GAVE_UP:
                            stopped[kind] = "too many months failed"
                    except ApiError as error:
                        stopped[kind] = str(error)
                    return None

                with ThreadPoolExecutor(WORKERS) as pool:
                    results = list(pool.map(fetch, todo))
                done = 0
                for (region, month), items in zip(todo, results):
                    if items is None:
                        failed = True
                        continue
                    done += 1
                    records[region, month] = {
                        "region": region, "month": month, "fetched": str(today), "items": items,
                    }
                if done:
                    store.save(kind, sido, year, records)
                rows = sum(len(r["items"]) for r in records.values())
                log(f"{'/'.join(kind)} {sido} {year}: fetched {done} of {len(todo)} months, {rows} rows stored")
                if clock() > deadline:
                    log("Time limit reached, the next run continues from here.")
                    return False
    for kind, reason in stopped.items():
        log(f"{'/'.join(kind)} stopped: {reason}")
    return not failed and not stopped

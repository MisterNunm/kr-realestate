"""Fetch missing and recent months into the raw store."""

import itertools
import time
from concurrent.futures import ThreadPoolExecutor

from .api import SERVICES, ApiError, GaveUp, NotApproved, QuotaExceeded
from .regions import SIDO

START_YEAR = 2017
# DONE: nothing is missing. LATER: the daily limit is used up. AGAIN: run again now.
DONE, LATER, AGAIN, BROKEN = "done", "later", "again", "broken"
# What to collect first: 아파트, then 오피스텔, 서울 before 경기 and 인천.
PHASES = [(kind, sidos) for kind in ("apt", "offi") for sidos in (["11"], ["41", "28"])]
WORKERS = 4
MAX_GAVE_UP = 8  # failing months in a row before the run stops asking that API


def months_of(year, today):
    last = today.month if year == today.year else 12
    return [f"{year}{month:02d}" for month in range(1, last + 1)]


def recent_months(today, count):
    index = today.year * 12 + today.month - 1
    return {f"{i // 12}{i % 12 + 1:02d}" for i in range(index - count + 1, index + 1)}


def collect(client, store, today, refresh=3, minutes=300, home=None,
            clock=time.monotonic, log=print):
    """Phase by phase, newest year first, so the site is useful early.

    Every finished year is saved, so the next run continues where this one
    stopped. With home, only that type is collected. Return DONE, LATER, AGAIN or BROKEN.
    """
    deadline = clock() + minutes * 60
    recent = recent_months(today, refresh)
    stopped = {}
    gave_up = dict.fromkeys(SERVICES, 0)  # failing months since the last good one
    outcome = set()

    for type_, sidos in PHASES:
        if home not in (None, type_):
            continue
        for year, sido in itertools.product(range(today.year, START_YEAR - 1, -1), sidos):
            regions = SIDO[sido][1]
            for kind in ((type_, "trade"), (type_, "rent")):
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
                        items = client.month(kind, *key)
                        gave_up[kind] = 0
                        return items
                    except QuotaExceeded as error:
                        stopped[kind] = f"daily limit reached: {error}"
                        outcome.add(LATER)
                    except GaveUp as error:
                        log(str(error))
                        gave_up[kind] += 1
                        outcome.add(AGAIN)
                        if gave_up[kind] >= MAX_GAVE_UP:
                            stopped[kind] = "too many months failed in a row"
                    except NotApproved as error:
                        stopped[kind] = f"no access: {error}"
                        # 오피스텔 waits for the approval, 아파트 had it already.
                        outcome.add(BROKEN if kind[0] == "apt" else LATER)
                    except ApiError as error:
                        stopped[kind] = str(error)
                        outcome.add(BROKEN)
                    return None

                with ThreadPoolExecutor(WORKERS) as pool:
                    results = list(pool.map(fetch, todo))
                done = 0
                for (region, month), items in zip(todo, results):
                    if items is None:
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
                    return BROKEN if BROKEN in outcome else AGAIN
    for kind, reason in stopped.items():
        log(f"{'/'.join(kind)} stopped: {reason}")
    # Once a daily limit is used up, failed months wait for the next daily run too.
    return next((o for o in (BROKEN, LATER, AGAIN) if o in outcome), DONE)

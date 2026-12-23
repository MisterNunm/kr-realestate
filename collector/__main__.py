"""python -m collector smoke | collect | build"""

import argparse
import datetime
import os
import sys

from .api import NAME_FIELD, SERVICES, ApiError, Client, QuotaExceeded
from .build import build
from .collect import AGAIN, BROKEN, collect, recent_months
from .store import Store

EXIT_AGAIN = 75  # tells the workflow to start another run
KST = datetime.timezone(datetime.timedelta(hours=9))


def smoke(client, today, home=None):
    """One 구 and month from each API: does the key work, and what comes back?"""
    month = min(recent_months(today, 3))
    ok = True
    for kind in SERVICES:
        if home not in (None, kind[0]):
            continue
        needed = kind[0] == "apt"  # 오피스텔 may still wait for its approval
        try:
            total, items = client.page(kind, "11680", month, 1)
            print(f"{'/'.join(kind)} 강남구 {month}: total {total}, {len(items)} rows in one page")
            print("  fields:", ", ".join(sorted(set().union(*items))))
            print("  rows:", len(client.month(kind, "11680", month)), "after all pages")
            print("  example:", items[0] if items else None)
        except ApiError as error:
            ok = ok and (not needed or isinstance(error, QuotaExceeded))
            print(f"{'/'.join(kind)}: {error}")
    return ok


def main():
    parser = argparse.ArgumentParser(prog="collector")
    parser.add_argument("command", choices=["smoke", "collect", "build"])
    parser.add_argument("--raw", default="raw")
    parser.add_argument("--out", default="site/data")
    parser.add_argument("--refresh", type=int, default=3, help="recent months to fetch again")
    parser.add_argument("--minutes", type=float, default=300, help="stop collecting after this long")
    parser.add_argument("--type", choices=NAME_FIELD, help="smoke or collect only this type")
    parser.add_argument("--release", action="store_true", help="upload raw files to the GitHub Release")
    args = parser.parse_args()
    now = datetime.datetime.now(KST)

    if args.command == "build":
        ok = True  # nothing to publish yet is not an error, the page says so itself
        if not build(Store(args.raw), args.out, now):
            print("No 시군구 has both 매매 and 전월세 for any month yet.")
    else:
        key = os.environ.get("DATA_GO_KR_KEY", "")
        if not key.strip():
            sys.exit("DATA_GO_KR_KEY is not set")
        client = Client(key)
        if args.command == "smoke":
            ok = smoke(client, now.date(), args.type)
        else:
            outcome = collect(client, Store(args.raw, args.release), now.date(), args.refresh,
                              args.minutes, args.type)
            print("outcome:", outcome)
            if outcome == AGAIN:
                sys.exit(EXIT_AGAIN)
            ok = outcome != BROKEN
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

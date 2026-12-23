"""Average rates of new 주택담보대출 from 한국은행 ECOS (table 121Y006), for the 예산 검토 tab.

    ECOS_API_KEY=... python3 -m pipeline.rates raw/rates.json
"""

import datetime
import json
import os
import re
import sys
import urllib.request

TABLE = "121Y006"  # 예금은행 대출금리, 신규취급액 기준
# Our name -> how 한국은행 names the series, without spaces.
SERIES = {"all": r"^주택담보대출\d*\)?$", "fixed": r"^고정형", "variable": r"^변동형"}


def ask(service, *path):
    url = "/".join(["https://ecos.bok.or.kr/api", service, os.environ["ECOS_API_KEY"], "json/kr/1/100", *path])
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            answer = json.load(response)
    except OSError as error:
        # The address holds the key, so it must not end up in the log.
        raise SystemExit(f"{service}: {type(error).__name__}") from None
    if service not in answer:
        raise SystemExit(f"{service}: {answer.get('RESULT', {}).get('MESSAGE', 'unknown answer')}")
    return answer[service]["row"]


def pick(items):
    """Item codes of our series. Fails when a name is missing or matches twice, rather than guess."""
    home = [i for i in items if "주택담보" in i["ITEM_NAME"]]
    codes = {i["ITEM_CODE"] for i in home}
    out = {}
    for key, pattern in SERIES.items():
        found = {i["ITEM_CODE"] for i in items if re.match(pattern, i["ITEM_NAME"].replace(" ", ""))
                 and (key == "all" or i.get("P_ITEM_CODE") in codes)}
        if len(found) != 1:
            raise SystemExit(f"{key}: {len(found)} series fit. Names: " + ", ".join(f"{i['ITEM_CODE']} {i['ITEM_NAME']}" for i in items))
        out[key] = found.pop()
    return out


def latest(rows):
    """{key: rows} -> the newest month that every series has."""
    values = {key: {row["TIME"]: float(row["DATA_VALUE"]) for row in series} for key, series in rows.items()}
    month = max(set.intersection(*(set(v) for v in values.values())))
    out = {key: v[month] for key, v in values.items()}
    if not all(0 < x < 20 for x in out.values()):
        raise SystemExit(f"Strange rates: {out}")
    return {"month": f"{month[:4]}-{month[4:]}", **out}


if __name__ == "__main__":
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=200)).strftime("%Y%m")
    codes = pick(ask("StatisticItemList", TABLE))
    result = latest({key: ask("StatisticSearch", TABLE, "M", since, today.strftime("%Y%m"), code) for key, code in codes.items()})
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(result, f)
    print(result)

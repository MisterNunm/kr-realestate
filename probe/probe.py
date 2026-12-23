"""Temporary: which public lists hold a real point for the 단지 without one? Never prints the key."""
import gzip, json, os, urllib.error, urllib.parse, urllib.request
from buildings import sources
KEY = os.environ["DATA_GO_KR_KEY"]
def show(name, action):
    try: action(name)
    except Exception as e: print("##", name, "failed:", type(e).__name__, getattr(e, "code", ""), str(e).replace(KEY, "***").replace(urllib.parse.quote(KEY, safe=""), "***")[:200])
def standard(name):
    rows = sources.portal_standard(name.split()[0])
    near = [r for r in rows if any(s in json.dumps(r, ensure_ascii=False) for s in ("서울특별시", "인천광역시", "경기도"))]
    print("##", name, len(rows), "rows,", len(near), "in 수도권", list(rows[0])); print(near[:2])
    os.makedirs("out", exist_ok=True)
    with gzip.open(f"out/{name.split()[0]}.json.gz", "wt") as f: json.dump(near, f, ensure_ascii=False)
def info(name): print("##", name, sources.portal_info(name.split()[0]))
def api(url):
    def run(name):
        full = url + ("&" if "?" in url else "?") + "serviceKey=" + urllib.parse.quote(urllib.parse.unquote(KEY), safe="")
        try: body = urllib.request.urlopen(full, timeout=40).read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e: body = f"HTTP {e.code} " + e.read().decode("utf-8", "replace")
        print("##", name, body.replace(KEY, "***")[:900])
    return run
for n in ("15013108 어린이집", "15013115 전기차", "15013109 작은도서관?", "15012891 놀이?", "15139210 ?"):
    show(n, standard)
B = "https://apis.data.go.kr/"
show("EV", api(B + "B552584/EvCharger/getChargerInfo?pageNo=1&numOfRows=10&zcode=11&dataType=JSON"))
for path in ("pfc3/getPfctInfo3", "pfc2/getPfctInfo2", "hpfct2/getHpfct2", "hpfct2/getHpfctInfo2"):
    show(path, api(B + f"1741000/{path}?pageIndex=1&recordCountPerPage=5"))

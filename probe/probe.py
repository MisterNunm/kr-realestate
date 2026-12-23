"""Temporary: does the key work for the two newly applied APIs? Prints no key."""
import json, os, urllib.error, urllib.parse, urllib.request
KEY = urllib.parse.quote(urllib.parse.unquote(os.environ["DATA_GO_KR_KEY"]), safe="")
def call(name, url):
    try: body = urllib.request.urlopen(f"{url}&serviceKey={KEY}", timeout=60).read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e: body = f"HTTP {e.code} " + e.read().decode("utf-8", "replace")
    except Exception as e: body = type(e).__name__
    print("##", name, body.replace(KEY, "***")[:1500].replace("\n", " "))
B = "https://apis.data.go.kr/"
call("EV", B + "B552584/EvCharger/getChargerInfo?pageNo=1&numOfRows=3&zcode=11&dataType=JSON")
call("playground", B + "1741000/pfc3/getPfctInfo3?pageIndex=1&recordCountPerPage=3&type=json")
call("playground2", B + "1741000/pfc3/getPfctInfo3?pageIndex=1&recordCountPerPage=3")

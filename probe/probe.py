"""Temporary: field names of 놀이시설 items. Prints no key."""
import json, os, urllib.parse, urllib.request
KEY = urllib.parse.quote(urllib.parse.unquote(os.environ["DATA_GO_KR_KEY"].strip()), safe="")
url = f"https://apis.data.go.kr/1741000/pfc3/getPfctInfo3?pageIndex=1&recordCountPerPage=200&type=json&serviceKey={KEY}"
body = json.loads(urllib.request.urlopen(url, timeout=60).read().decode("utf-8"))["response"]["body"]
shown = 0
for item in body["items"]:
    if item.get("instlPlaceCd") == "A010" and shown < 4:
        print("##", json.dumps(item, ensure_ascii=False)[:1500]); shown += 1

"""Download the public files. None of them needs a key."""

import csv
import http.cookiejar
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

PORTAL = "https://www.data.go.kr"
ID_FILE = "15106861"  # 한국부동산원_공동주택 단지 식별정보_기본정보
ZONE_FILE = "15159265"  # 한국교육시설안전원_초등학교통학구역
LINK_TABLE = "15021158"  # 전국학교학구도연계정보표준데이터
SHOPS = "15083033"  # 소상공인시장진흥공단_상가(상권)정보
SEOUL_LIST = "OA-15818"  # 서울시 공동주택 아파트 정보

_opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def fetch(url, params=None, post=False, tries=4):
    data = urllib.parse.urlencode(params or {}, doseq=True)
    if not post and data:
        url, data = f"{url}?{data}", ""
    for attempt in range(tries):
        try:
            with _opener.open(url, data.encode() if post else None, timeout=60) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == tries - 1:
                raise
            time.sleep(5 * 2 ** attempt)


def reachable():
    """Some GitHub runners cannot connect to the Korean sites. Find out in seconds."""
    for url in (PORTAL, "https://datafile.seoul.go.kr"):
        try:
            _opener.open(url, timeout=15).close()
        except urllib.error.HTTPError:
            pass  # any answer means the connection works
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            print(f"{url}: {error}")
            return False
    return True


def decode(raw):
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp949")


def rows(raw):
    return [{k: (v or "").strip() for k, v in row.items() if k}
            for row in csv.DictReader(io.StringIO(decode(raw), newline=""))]


def portal_file(dataset, keep=None):
    """Return (name, bytes) of the newest file of a data.go.kr dataset.

    With `keep`, a second call in the same run reads the copy in that folder.
    """
    path = os.path.join(keep, dataset) if keep else None
    if path and os.path.exists(path):
        with open(path, "rb") as file:
            name, raw = file.read().split(b"\n", 1)
        return name.decode(), raw
    page = fetch(f"{PORTAL}/data/{dataset}/fileData.do").decode("utf-8")
    detail = re.search(rf"fn_fileDataDown\('{dataset}', *'([^']+)'", page)
    if not detail:
        raise RuntimeError(f"no download button on data.go.kr page {dataset}")
    info = json.loads(fetch(f"{PORTAL}/tcs/dss/selectFileDataDownload.do", {
        "publicDataPk": dataset, "publicDataDetailPk": detail[1]}))
    raw = fetch(f"{PORTAL}/cmm/cmm/fileDownload.do", {
        "atchFileId": info["atchFileId"], "fileDetailSn": info["fileDetailSn"],
        "insertDataPrcus": "N"})
    name = info["dataSetFileDetailInfo"]["dataNm"]
    if path:
        os.makedirs(keep, exist_ok=True)
        with open(path, "wb") as file:
            file.write(name.encode() + b"\n" + raw)
    return name, raw


def portal_standard(dataset):
    """Return the rows of a data.go.kr 표준데이터 table, keyed by Korean column name."""
    header = json.loads(fetch(f"{PORTAL}/download/columList.json", {"pk": dataset, "ext": "CSV"}))
    names = {c["columCode"]: c["columNm"] for c in header["columList"]}
    total, size, out = int(header["totalCount"]), 10000, []
    for page in range(1, -(-total // size) + 1):
        out += json.loads(fetch(f"{PORTAL}/download/standard.json", {
            "publicDataPk": dataset, "colNmList": header["tableVO"]["colNmList"],
            "totalCount": total, "svcTableNm": header["tableVO"]["svcTableNm"],
            "perPage": size, "page": page}))
    if len(out) != total:
        raise RuntimeError(f"{dataset}: expected {total} rows, got {len(out)}")
    return [{names[k]: str(v or "").strip() for k, v in row.items() if k in names} for row in out]


def seoul_list():
    return rows(fetch("https://datafile.seoul.go.kr/bigfile/iot/sheet/csv/download.do", {
        "srvType": "S", "infId": SEOUL_LIST, "serviceKind": "1", "pageNo": "1",
        "ssUserId": "SAMPLE_VIEW", "strWhere": "", "strOrderby": "SN ASC"}, post=True))

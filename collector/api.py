"""Client for the 국토교통부 실거래가 APIs on data.go.kr."""

import http.client
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE = "https://apis.data.go.kr/1613000"
SERVICES = {
    ("apt", "trade"): "RTMSDataSvcAptTradeDev",
    ("apt", "rent"): "RTMSDataSvcAptRent",
    ("offi", "trade"): "RTMSDataSvcOffiTrade",
    ("offi", "rent"): "RTMSDataSvcOffiRent",
    ("villa", "trade"): "RTMSDataSvcRHTrade",
    ("villa", "rent"): "RTMSDataSvcRHRent",
}
NAME_FIELD = {"apt": "aptNm", "offi": "offiNm", "villa": "mhouseNm"}
# Fields the build step cannot work without, next to the name.
REQUIRED = {
    "trade": {"umdNm", "excluUseAr", "dealYear", "dealMonth", "dealDay", "dealAmount", "cdealType"},
    "rent": {"umdNm", "excluUseAr", "dealYear", "dealMonth", "dealDay", "deposit", "monthlyRent"},
}
PAGE_SIZE = 1000
ATTEMPTS = 5


class ApiError(Exception):
    """The API refused the request and a retry will not help."""


class QuotaExceeded(ApiError):
    """The daily call limit of this API is used up."""


class NotApproved(ApiError):
    """The key is not approved for this API, or not valid at all."""


class GaveUp(ApiError):
    """One month kept failing. Other months may still work."""


class Temporary(Exception):
    """Worth another try."""


def quote_key(key):
    """Accept the key in either form data.go.kr shows it (Encoding or Decoding)."""
    return urllib.parse.quote(urllib.parse.unquote(key.strip()), safe="")


def parse(body):
    """Return (total count, items). Raise if the body is an error message."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise Temporary("response is not XML") from None
    code = (root.findtext(".//returnReasonCode") or root.findtext(".//resultCode") or "").strip()
    if not code:
        raise Temporary("response has no result code")
    if code.strip("0"):
        message = root.findtext(".//errMsg") or root.findtext(".//resultMsg") or ""
        text = f"code {code} {message.strip()}"
        if code.zfill(2) == "22":
            raise QuotaExceeded(text)
        if code.zfill(2) in {"01", "04", "05", "23"}:
            raise Temporary(text)
        if code.zfill(2) in {"20", "30"}:
            raise NotApproved(text)
        raise ApiError(text)
    total = (root.findtext(".//totalCount") or "").strip()
    if not total.isdigit():
        raise Temporary("response has no totalCount")
    items = [
        {field.tag: (field.text or "").strip() for field in item}
        for item in root.iter("item")
    ]
    return int(total), items


def http_get(url):
    """Return (status, body). The URL holds the key, so it must never be logged."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


class Client:
    def __init__(self, key, get=http_get, sleep=time.sleep):
        self.key = quote_key(key)
        self.get = get
        self.sleep = sleep

    def page(self, kind, region, month, number, size=PAGE_SIZE):
        """Fetch one page. kind is ("apt", "trade") and month is "YYYYMM"."""
        service = SERVICES[kind]
        url = (f"{BASE}/{service}/get{service}?serviceKey={self.key}"
               f"&LAWD_CD={region}&DEAL_YMD={month}&pageNo={number}&numOfRows={size}")
        for attempt in range(ATTEMPTS):
            if attempt:
                self.sleep(2 ** attempt)
            try:
                status, body = self.get(url)
                # GitHub hides the secret in logs only in the form it was saved in,
                # so remove both forms in case an error message repeats the key.
                for form in (self.key, urllib.parse.unquote(self.key)):
                    body = body.replace(form.encode(), b"[key]")
                if status in (401, 403) and b"returnReasonCode" not in body:
                    raise NotApproved(f"HTTP {status}: is this API approved for the key?")
                if status == 429 and b"returnReasonCode" not in body:
                    raise Temporary("HTTP 429")
                if status >= 500:
                    raise Temporary(f"HTTP {status}")
                return parse(body)
            except Temporary as error:
                reason = str(error)
            except (OSError, http.client.HTTPException) as error:
                reason = type(error).__name__
        raise GaveUp(f"{service} {region} {month}: gave up after {ATTEMPTS} tries ({reason})")

    def month(self, kind, region, month):
        """Fetch every deal of one 시군구 and month, checked against totalCount."""
        for _ in range(2):  # a deal reported between two pages shifts the rows
            total, items = self.page(kind, region, month, 1)
            number = 1
            while len(items) < total:
                number += 1
                _, more = self.page(kind, region, month, number)
                if not more:
                    break
                items += more
            if len(items) == total:
                self.check_fields(kind, items)
                return items
        raise ApiError(f"{kind} {region} {month}: got {len(items)} rows, API says {total}")

    @staticmethod
    def check_fields(kind, items):
        if items:
            missing = (REQUIRED[kind[1]] | {NAME_FIELD[kind[0]]}) - set().union(*items)
            if missing:
                raise ApiError(f"{kind}: fields missing from the API: {sorted(missing)}")

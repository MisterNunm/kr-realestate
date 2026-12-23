"""All API responses here are made up. No real deals."""

import datetime
import json
import os
import tempfile
import unittest
import urllib.parse
from unittest import mock

from collector import api, build, collect
from collector.store import Store

NOW = datetime.datetime(2026, 12, 23, 9, tzinfo=datetime.timezone(datetime.timedelta(hours=9)))
TODAY = NOW.date()
PHASES = collect.PHASES
QUIET = {"log": lambda *_: None}


def trade(**kw):
    return {"aptSeq": "11110-1", "umdNm": "가짜동", "jibun": "1", "aptNm": "가짜 아파트",
            "buildYear": "2000", "excluUseAr": "84.97", "dealYear": "2026", "dealMonth": "11",
            "dealDay": "5", "dealAmount": "100,000", "floor": "3", "cdealType": "",
            "dealingGbn": "중개거래", **kw}


def rent(**kw):
    item = trade(deposit="50,000", monthlyRent="0", contractType="", **kw)
    for field in ("aptSeq", "dealAmount", "cdealType", "dealingGbn"):
        item.pop(field)
    return item


def xml(items, total=None, code="000"):
    rows = "".join("<item>" + "".join(f"<{k}>{v}</{k}>" for k, v in i.items()) + "</item>" for i in items)
    count = len(items) if total is None else total
    return (f"<response><header><resultCode>{code}</resultCode><resultMsg>m</resultMsg></header>"
            f"<body><items>{rows}</items><totalCount>{count}</totalCount></body></response>").encode()


def refusal(code):
    return (f"<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>E</errMsg>"
            f"<returnReasonCode>{code}</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>").encode()


def client(*replies):
    queue = list(replies)
    return api.Client("test-key", get=lambda url: queue.pop(0), sleep=lambda s: None)


TRADE = ("apt", "trade")


class ApiTest(unittest.TestCase):
    def test_key_forms_are_equal(self):
        self.assertEqual(api.quote_key("a+b/c=="), api.quote_key("a%2Bb%2Fc%3D%3D\n"))

    def test_pages_until_total_even_if_server_caps_page_size(self):
        c = client((200, xml([trade()] * 2, 5)), (200, xml([trade()] * 2, 5)), (200, xml([trade()], 5)))
        self.assertEqual(len(c.month(TRADE, "11110", "202611")), 5)

    def test_short_month_is_an_error(self):
        short = [(200, xml([trade()], 3)), (200, xml([], 3))]
        with self.assertRaises(api.ApiError):
            client(*short, *short).month(TRADE, "11110", "202611")

    def test_retries_then_succeeds(self):
        c = client((500, b""), (200, b"<html>busy"), (200, refusal("23")), (200, xml([])))
        self.assertEqual(c.month(TRADE, "11110", "202611"), [])

    def test_refusals(self):
        with self.assertRaises(api.QuotaExceeded):
            client((429, refusal("22"))).month(TRADE, "11110", "202611")
        with self.assertRaises(api.ApiError):
            client((403, b"Forbidden")).month(TRADE, "11110", "202611")

    def test_key_never_in_errors(self):
        def get(url):
            raise OSError(url)
        with self.assertRaises(api.ApiError) as caught:
            api.Client("SECRET", get=get, sleep=lambda s: None).month(TRADE, "11110", "202611")
        self.assertNotIn("SECRET", str(caught.exception))

    def test_key_removed_from_server_messages(self):
        for shown in ("SECRET+a==", "SECRET%2Ba%3D%3D"):
            reply = refusal("30").replace(b"<errMsg>E", f"<errMsg>bad {shown}".encode())
            c = api.Client("SECRET+a==", get=lambda url: (200, reply), sleep=lambda s: None)
            with self.assertRaises(api.ApiError) as caught:
                c.month(TRADE, "11110", "202611")
            self.assertNotIn("SECRET", str(caught.exception))

    def test_missing_field(self):
        item = trade()
        del item["dealAmount"]
        with self.assertRaises(api.ApiError):
            client((200, xml([item]))).month(TRADE, "11110", "202611")


class FakeApi:
    """Answers any 시군구 and month, and refuses 매매 after `limit` calls."""

    def __init__(self, limit=None):
        self.calls, self.limit = [], limit

    def __call__(self, url):
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        is_rent = "Rent/" in url
        name = "offiNm" if "Offi" in url else "aptNm"
        self.calls.append((is_rent, query["LAWD_CD"], query["DEAL_YMD"]))
        if self.limit is not None and not is_rent and len(self.calls) > self.limit:
            return 200, refusal("22")
        month = query["DEAL_YMD"]
        make = rent if is_rent else trade
        item = make(dealYear=month[:4], dealMonth=str(int(month[4:])))
        if name != "aptNm":
            item.pop("aptSeq", None)
            item[name] = item.pop("aptNm")
        return 200, xml([item])


@mock.patch.object(collect, "START_YEAR", 2025)
@mock.patch.object(build, "START_YEAR", 2025)
@mock.patch.object(collect, "PHASES", [("apt", ["11"])])
@mock.patch.dict(collect.SIDO, {"11": ("서울", {"11110": "종로구", "11140": "중구"})}, clear=True)
class PipelineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(folder.name + "/raw")
        self.out = folder.name + "/data"

    def run_collect(self, fake, today=TODAY):
        return collect.collect(api.Client("test-key", get=fake, sleep=lambda s: None), self.store, today, **QUIET)

    def read(self, path):
        with open(os.path.join(self.out, path), encoding="utf-8") as file:
            return json.load(file)

    def test_backfill_resume_and_refresh(self):
        fake = FakeApi(limit=10)
        self.assertEqual(self.run_collect(fake), collect.LATER)
        fake = FakeApi()
        self.assertEqual(self.run_collect(fake), collect.DONE)
        self.assertLess(len(fake.calls), 2 * 2 * 24)
        fake = FakeApi()
        self.assertEqual(self.run_collect(fake), collect.DONE)
        self.assertEqual(fake.calls, [])  # same day, nothing left
        fake = FakeApi()
        self.assertEqual(self.run_collect(fake, TODAY + datetime.timedelta(1)), collect.DONE)
        self.assertEqual({c[2] for c in fake.calls}, {"202610", "202611", "202612"})
        self.assertEqual(len(fake.calls), 12)

    def test_one_bad_month_does_not_stop_the_rest(self):
        fake = FakeApi()

        def flaky(url):
            return (500, b"") if "LAWD_CD=11140&DEAL_YMD=202605" in url else fake(url)
        self.assertEqual(self.run_collect(flaky), collect.AGAIN)
        records = self.store.load(TRADE, "11", 2026)
        self.assertEqual(len(records), 23)
        self.assertNotIn(("11140", "202605"), records)
        self.assertEqual(len(self.store.load(TRADE, "11", 2025)), 24)

    def test_api_that_is_down_is_left_alone(self):
        calls = []
        self.assertEqual(self.run_collect(lambda url: (calls.append(url), (500, b""))[1]), collect.AGAIN)
        self.assertLess(len(calls), 2 * 5 * (collect.MAX_GAVE_UP + collect.WORKERS))

    def test_refused_key_is_an_error(self):
        self.assertEqual(self.run_collect(lambda url: (200, refusal("30"))), collect.BROKEN)

    def test_time_limit_asks_for_another_run(self):
        ticks = iter(range(0, 10**6, 30))
        outcome = collect.collect(api.Client("test-key", get=FakeApi(), sleep=lambda s: None), self.store,
                                  TODAY, minutes=5, clock=lambda: next(ticks), **QUIET)
        self.assertEqual(outcome, collect.AGAIN)

    def test_build_files(self):
        self.run_collect(FakeApi())
        self.assertTrue(build.build(self.store, self.out, NOW, **QUIET))
        self.assertEqual(self.read("meta.json")["coverage"]["apt"]["11110"],
                         {"from": "2025-01", "to": "2026-12", "trade": 24, "rent": 24})
        self.assertEqual(self.read("regions.json")["regions"][0]["name"], "종로구")
        self.assertEqual(len(self.read("complexes/11110.json")["complexes"]), 1)
        deals = self.read("deals/apt/rent/11110/2026.json")
        self.assertEqual(set(deals), set("badfpxr"))
        self.assertEqual(deals["d"][:2], [5, 36])

    def test_other_types_wait_for_approval_then_start(self):
        fake = FakeApi()
        with mock.patch.object(collect, "PHASES", [("apt", ["11"]), ("offi", ["11"])]):
            closed = self.run_collect(lambda url: fake(url) if "Apt" in url else (403, b"Forbidden"))
            self.assertEqual(closed, collect.LATER)
            build.build(self.store, self.out, NOW, **QUIET)
            self.assertEqual(set(self.read("meta.json")["coverage"]), {"apt"})
            self.assertEqual(self.run_collect(fake), collect.DONE)
        build.build(self.store, self.out, NOW, **QUIET)
        self.assertEqual(set(self.read("meta.json")["coverage"]), {"apt", "offi"})
        offi, = self.read("complexes/offi/11110.json")["complexes"]
        self.assertTrue(offi["id"].startswith("11110-o"))
        self.assertEqual(offi["type"], "offi")
        self.assertEqual(len(self.read("summary/offi/11.json")["rows"]), 2)
        # The fake 아파트 and 오피스텔 deals share one lot, so that 아파트 is marked as mixed.
        apt, = self.read("complexes/11110.json")["complexes"]
        self.assertTrue(apt["mixed"])
        self.assertEqual(len(self.read("deals/offi/rent/11140/2025.json")["r"]), 12)

    def test_scattered_failures_do_not_stop_an_api(self):
        fake, seen = FakeApi(), set()

        def flaky(url):
            seen.add(url)
            month = url.split("DEAL_YMD=")[1][:6]
            return (500, b"") if int(month[4:]) % 2 else fake(url)

        self.assertEqual(self.run_collect(flaky), collect.AGAIN)
        self.assertEqual(len(seen), 2 * 2 * 24)

    def test_used_up_limit_waits_even_with_failed_months(self):
        fake = FakeApi(limit=20)

        def flaky(url):
            return (500, b"") if "DEAL_YMD=202501" in url else fake(url)

        self.assertEqual(self.run_collect(flaky), collect.LATER)

    def test_one_type_only(self):
        fake = FakeApi()
        with mock.patch.object(collect, "PHASES", [("apt", ["11"]), ("offi", ["11"])]):
            collect.collect(api.Client("k", fake), self.store, TODAY, home="offi", **QUIET)
        self.assertTrue(list(self.store.read(("offi", "rent"), "11", 2025)))
        self.assertFalse(list(self.store.read(("apt", "rent"), "11", 2025)))

    def test_phases_cover_everything_once(self):
        pairs = [(kind, sido) for kind, sidos in PHASES for sido in sidos]
        self.assertEqual(len(pairs), len(set(pairs)))
        self.assertEqual({k for k, _ in pairs}, {k for k, _ in api.SERVICES})
        self.assertEqual({s for k, s in pairs if k == "apt"}, {"11", "41", "28"})
        self.assertEqual({s for k, s in pairs if k == "offi"}, {"11"})

    def test_nothing_to_publish(self):
        self.assertFalse(build.build(self.store, self.out, NOW, **QUIET))

    def test_gap_limits_coverage(self):
        self.run_collect(FakeApi())
        records = self.store.load(TRADE, "11", 2026)
        del records["11110", "202603"]
        self.store.save(TRADE, "11", 2026, records)
        build.build(self.store, self.out, NOW, **QUIET)
        coverage = self.read("meta.json")["coverage"]["apt"]
        self.assertEqual(coverage["11110"]["from"], "2026-04")
        self.assertEqual(coverage["11140"]["from"], "2025-01")
        self.assertFalse(os.path.exists(self.out + "/deals/apt/trade/11110/2025.json"))


    def test_new_month_not_collected_yet(self):
        self.run_collect(FakeApi())
        build.build(self.store, self.out, NOW + datetime.timedelta(9), **QUIET)
        self.assertEqual(self.read("meta.json")["coverage"]["apt"]["11110"]["to"], "2026-12")


class BuildTest(unittest.TestCase):
    def test_flags(self):
        self.assertEqual(build.to_deal(trade(cdealType="O", dealingGbn="직거래"), "b").flags, 3)
        self.assertEqual(build.to_deal({**rent(), "contractType": "갱신"}, "b").flags, 4)

    def test_rent_matching(self):
        trades = [trade(), trade(aptSeq="11110-2", jibun="2", aptNm="나", buildYear="2010")]
        rents = [rent(aptNm="가짜아파트"), rent(jibun="2", aptNm="나 단지", buildYear="2010"),
                 rent(jibun="2", aptNm="다", buildYear="1990")]
        _, ids = build.identify("apt", "11110", *([build.slim("apt", i) for i in rows] for rows in (trades, rents)))
        self.assertEqual(ids[:2], ["11110-1", "11110-2"])
        self.assertTrue(ids[2].startswith("11110-x"))

    def test_summary(self):
        deals = [build.to_deal(i, "b") for i in (
            trade(dealYear="2020", dealAmount="1"),
            trade(dealAmount="10"), trade(dealAmount="30", dealDay="6"),
            trade(dealAmount="999", dealDay="7", cdealType="O"),
            {**rent(), "deposit": "5", "monthlyRent": "2"},
        )]
        row = build.summarise(deals, build.year_before(TODAY))
        self.assertEqual(row, [30, "2026-11-06", 20, 2, None, None, None, 0, 5, 2, "2026-11-05", 5, 2, 1])
        self.assertEqual(len(row) + 3, len(build.SUMMARY_COLS))


if __name__ == "__main__":
    unittest.main()

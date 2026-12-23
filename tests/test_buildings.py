"""All rows here are made up."""

import importlib.util
import io
import json
import os
import tempfile
import unittest
import zipfile
from unittest import mock

from buildings import api, deals, enrich, facilities, match, places, supply


def id_row(number, address, name, road, kind="1", built="2003-12-26", units="100"):
    return {"단지고유번호": number, "필지고유번호": "1159010500100010000", "주소": address,
            "단지명_공시가격": name, "단지명_건축물대장": "", "단지명_도로명주소": "",
            "단지종류": kind, "세대수": units, "사용승인일": built, "도로명주소": road}


def seoul_row(name, road, detail, parking="120", x="126.95", y="37.5", units="100", built="2003-12-26"):
    return {"k-아파트코드": "A1", "k-아파트명": name, "kapt도로명주소": f"서울특별시 동작구 {road} {detail}",
            "주소(시군구)": "동작구", "주소(읍면동)": "가상동",
            "나머지주소": "9-9", "주소(도로명)": road, "주소(도로상세주소)": detail,
            "k-사용검사일-사용승인일": built, "k-전체세대수": units, "주차대수": parking,
            "좌표X": x, "좌표Y": y}


class Addresses(unittest.TestCase):
    def test_split(self):
        for text, expected in {
            "서울특별시 종로구 청운동 3-150": ("종로구", "청운동", "3-150"),
            "서울특별시 종로구 평창동 산 6-1": ("종로구", "평창동", "산6-1"),
            "경기도 수원시 장안구 파장동 1": ("수원시 장안구", "파장동", "1"),
            "경기도 남양주시 화도읍 창현리 5": ("남양주시", "화도읍 창현리", "5"),
        }.items():
            self.assertEqual(match.split_address(text), expected)


class Matching(unittest.TestCase):
    def records(self):
        return match.from_id_file([
            id_row("a", "서울특별시 동작구 가상동 1", "하나아파트", "가상로 1"),
            id_row("b", "서울특별시 동작구 가상동 2", "두리", "가상로 2", built="1980-01-01", units="30"),
            id_row("c", "서울특별시 동작구 가상동 3", "세찌빌라", "가상로 3", kind="3"),
        ], {"11"})

    def test_road_address_then_name(self):
        records = self.records()
        counts = match.add_seoul(records, [seoul_row("다른 이름", "가상로", "1"),
                                           seoul_row("두리 아파트", "딴길", "8", parking="0")])
        self.assertEqual(counts, {"road address": 1, "name": 1})
        self.assertEqual(records[0]["parking"]["total"], 120)
        self.assertIsNone(records[1]["parking"])  # 0 means unknown
        self.assertEqual(records[1]["lat"], 37.5)

    def test_rebuilt_site_is_not_matched(self):
        records = self.records()
        counts = match.add_seoul(records, [seoul_row("새단지", "가상로", "2")])
        self.assertEqual(counts, {"not in the ID file": 1})
        self.assertIsNone(records[1]["parking"])

    def test_rental_block_is_not_the_whole(self):
        records = self.records()
        records[0]["units"] = 1000
        counts = match.add_seoul(records, [seoul_row("하나(임대)", "가상로", "1", units="300")])
        self.assertEqual(counts, {"not in the ID file": 1})

    def test_year_and_size(self):
        records = self.records()
        counts = match.add_seoul(records, [seoul_row("모르는 이름", "", "")])
        self.assertEqual(counts, {"not in the ID file": 1})  # two 단지 fit, so neither is used
        records = self.records()[:2]
        counts = match.add_seoul(records, [seoul_row("모르는 이름", "", "")])
        self.assertEqual(counts, {"year and size": 1})

    def test_placeholder_parking_is_unknown(self):
        self.assertIsNone(match.spaces("1", 834))
        self.assertEqual(match.spaces("100", 834), 100)
        self.assertIsNone(match.spaces("997", 130))

    def test_bad_coordinates_are_dropped(self):
        records = self.records()
        match.add_seoul(records, [seoul_row("하나", "가상로", "1", x="0", y="0")])
        self.assertIsNone(records[0]["lat"])

    def test_enrich(self):
        records = self.records()
        match.add_seoul(records, [seoul_row("하나", "가상로", "1")])
        base = {"type": "apt", "dong": "가상동", "lat": None, "lng": None, "parking": None, "school": None}
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(f"{folder}/complexes")
            path = f"{folder}/complexes/11590.json"
            with open(path, "w") as file:
                json.dump({"complexes": [
                    {**base, "name": "하나", "jibun": "1", "built": 2003},
                    {**base, "name": "딴집", "jibun": "1", "built": 1990},
                ]}, file)
            with open(f"{folder}/regions.json", "w") as file:
                json.dump({"regions": [{"code": "11590", "center": None}]}, file)
            enrich.enrich(folder, records, log=lambda *_: None)
            with open(path) as file:
                first, second = json.load(file)["complexes"]
            with open(f"{folder}/regions.json") as file:
                self.assertEqual(json.load(file)["regions"][0]["center"], [37.5, 126.95])
        self.assertEqual(first["parking"]["total"], 120)
        self.assertEqual(first["point"], "official")
        self.assertEqual(first["units"], {"total": 100, "source": "한국부동산원 단지 식별정보", "date": None})
        self.assertNotIn("units", second)
        records[0]["parking"]["units"] = 200
        self.assertEqual(enrich.households(records[0])["other"], {"total": 200, "source": match.SEOUL})
        self.assertIsNone(second["parking"])

    def test_deal_counts_keep_types_apart(self):
        table = {"cols": ["region", "complex", "sale_n12", "sale_avg"], "rows": [["11590", 0, 3, 9]]}
        with tempfile.TemporaryDirectory() as folder:
            for path in ("apt.json", "apt/11.json", "offi/11.json"):
                os.makedirs(os.path.dirname(f"{folder}/summary/{path}"), exist_ok=True)
                with open(f"{folder}/summary/{path}", "w") as file:
                    json.dump(table, file)
            self.assertEqual(enrich.deal_counts(folder), {("apt", "11590", 0): 3, ("offi", "11590", 0): 3})


@unittest.skipUnless(importlib.util.find_spec("shapefile"), "needs buildings/requirements.txt")
class Shapes(unittest.TestCase):
    def test_centre_of_the_homes_on_a_lot(self):
        import pyproj
        import shapefile

        from buildings import shapes

        self.assertEqual(shapes.lot_of("1159010500200120003"), "산12-3")
        self.assertIsNone(shapes.lot_of("115901050010012"))
        parts = {ext: io.BytesIO() for ext in ("shp", "shx", "dbf")}
        with shapefile.Writer(encoding="cp949", **parts) as writer:
            for column in ("A0", "A2", "A4", "A9", "A13", "A24", "A25", "A26"):
                writer.field(column, *(("N", 5) if column == "A26" else ("C", 60)))
            for x, use, jibun, name, floors in (
                    (0, "공동주택", 7, "101동", 15), (100, "공동주택", 7, "경비실", 1),
                    (900, "근린생활시설", 7, "", 5), (5000, "공동주택", 8, "가상파크 201동", 20)):
                x += 198000
                writer.poly([[[x, 545000], [x, 545010], [x + 10, 545010], [x + 10, 545000], [x, 545000]]])
                writer.record("1", f"115901050010{jibun:03}0000", "서울특별시 동작구 가상동", use, "2003-05-01",
                              name if " " in name else "", name, floors)
        records = [{"region": "11590", "dong": "가상동", "jibun": "7", "type": "apt", "road": None,
                    "lat": None, "lng": None, "names": ["가상"]}]
        moved = {**records[0], "jibun": "99", "names": ["가상파크"]}
        sibling = {**records[0], "jibun": "8-2", "names": ["가상파크(102동)", "가상파크"], "built": 2004}
        other = {**sibling, "built": 2012}
        with tempfile.TemporaryDirectory() as folder:
            path = f"{folder}/AL_D010_11_20261009.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for ext, part in parts.items():
                    archive.writestr(f"AL_D010_11.{ext}", part.getvalue())
                archive.writestr("AL_D010_11.prj", pyproj.CRS(5186).to_wkt("WKT1_ESRI"))
            self.assertEqual(shapes.files(folder), [path])
            sites = shapes.site_centres([path], [*records, moved])
            # Same name and main lot number: only the one built in the year of the shape gets its point.
            siblings = shapes.site_centres([path], [sibling, {**other, "jibun": "8-3"}])
        self.assertIsNotNone(siblings.find(sibling))
        self.assertIsNone(siblings.find({**other, "jibun": "8-3"}))
        sites.apply(records)
        self.assertEqual([home[0] for home in shapes.homes_of(sites, records[0])], ["101동"])
        moved.update(lat=records[0]["lat"], lng=records[0]["lng"])
        self.assertEqual(shapes.homes_of(sites, moved), [])  # too far away
        moved["lng"] += 0.056
        self.assertEqual([home[0] for home in shapes.homes_of(sites, moved)], ["201동"])
        self.assertEqual(records[0]["point"], "official")
        lng, lat = pyproj.Transformer.from_crs(5186, 4326, always_xy=True).transform(198055, 545005)
        self.assertAlmostEqual(records[0]["lat"], lat, 5)
        self.assertAlmostEqual(records[0]["lng"], lng, 5)


class Points(unittest.TestCase):
    def test_the_same_road_address(self):
        base = {"dong": "가상동", "road": "가상로 1", "lat": None, "lng": None}
        records = [{**base, "region": "11140", "lat": 37.5, "lng": 127.0, "point": "official"},
                   {**base, "region": "11200"}, {**base, "region": "28110"}, {**base, "region": "11200", "road": None}]
        self.assertEqual(places.apply_same_address(records), 1)
        self.assertEqual([bool(r["lat"]) for r in records], [True, True, False, False])

    def test_a_wrong_point_is_replaced(self):
        spots = places.Places()
        spots.add(("11590", "가상동", "1"), 37.5, 127.0)
        records = [{"region": "11590", "dong": "가상동", "jibun": "1", "road": None, "type": "apt",
                    "lat": lat, "lng": 127.0, "point": "official"} for lat in (37.501, 37.6)]
        spots.apply(records, source="shop", replace=lambda old, new: places.metres(old, new) > 500)
        self.assertEqual([(r["lat"], r["point"]) for r in records], [(37.501, "official"), (37.5, "shop")])


@unittest.skipUnless(importlib.util.find_spec("pyproj"), "needs requirements.txt")
class SplitSchools(unittest.TestCase):
    def test_the_school_of_every_dong(self):
        from buildings import schools
        a, b = ({"names": [n], "basis": "통학구역 2026 기준"} for n in ("가초등학교", "나초등학교"))
        self.assertEqual(schools.merge([("101동", a), ("102동", a), ("", None)]), a)
        both = schools.merge([("103동", b), ("101동", a), ("102동", a)])
        self.assertEqual((both["names"], both["split"]), (["가초등학교", "나초등학교"], True))
        self.assertEqual(both["by"][0], {"names": ["가초등학교"], "count": 2, "buildings": ["101동", "102동"]})
        self.assertIsNone(schools.merge([("101동", None)]))


class Deals(unittest.TestCase):
    def test_new_apartments(self):
        known = match.from_id_file([id_row("a", "서울특별시 동작구 가상동 1", "하나아파트", "가상로 1")], {"11"})
        item = {"umdNm": "가상동", "jibun": "1", "aptNm": "하나", "buildYear": "2003",
                "roadNm": "가상로", "roadNmBonbun": "00059", "roadNmBubun": "00002"}
        with tempfile.TemporaryDirectory() as folder:
            enrich.save(f"{folder}/apt-trade-11-2026.jsonl.gz", [{"region": "11590", "month": "202601", "items": [
                item, {**item, "jibun": "5", "aptNm": "새단지", "buildYear": "2026"}]}])
            buildings = deals.read(folder, "apt", "apt-trade-*")
        records = deals.new_apartments(buildings, known)
        self.assertEqual([(r["names"], r["bjd"]) for r in records], [(["새단지"], "1159010500")])
        self.assertEqual(records[0]["road"], "가상로 59-2")

    def test_rent_spells_the_road_differently(self):
        self.assertEqual(deals.road_address({
            "roadnm": "난계로29길 55", "roadnmbonbun": "00055", "roadnmbubun": "00000"}), "난계로29길 55")
        self.assertIsNone(deals.road_address({"roadnm": ""}))

    def test_one_record_per_lot(self):
        known = [{"region": "11590", "dong": "가상동", "bjd": "1159010500"}]
        item = {"umdNm": "가상동", "jibun": "7", "offiNm": "하나 타워", "buildYear": "2010"}
        with tempfile.TemporaryDirectory() as folder:
            enrich.save(f"{folder}/offi-rent-11-2026.jsonl.gz", [{"region": "11590", "month": "202601", "items": [
                item, item, {**item, "offiNm": "하나타워(주상복합)"}, {**item, "jibun": ""}]}])
            records = deals.offi(folder, known)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["names"], ["하나 타워", "하나타워(주상복합)"])
        self.assertEqual(api.lot_params(records[0])["bjdongCd"], "10500")
        self.assertIsNotNone(enrich.Index(records).find("11590", {
            "type": "offi", "dong": "가상동", "jibun": "7", "name": "하나타워", "built": 2010}))


@unittest.skipUnless(importlib.util.find_spec("pyproj"), "needs buildings/requirements.txt")
class AddressFile(unittest.TestCase):
    def test_layout_and_what_is_kept(self):
        def line(number, x="953900.0", y="1952000.0"):
            return "|".join(["11590", "1", "1159010500", "서울특별시", "동작구", "가상동", "115903000001", "가상로",
                             "0", number, "0", "", "06900", "", "0", "", x, y])
        records = [{"region": "11590", "road": "가상로 1", "type": "apt", "lat": None, "lng": None, "dong": "", "jibun": None}]
        with tempfile.TemporaryDirectory() as folder:
            source, saved = f"{folder}/entrc_seoul.txt", f"{folder}/points.jsonl.gz"
            with open(source, "w", encoding="cp949") as file:
                file.write("\r\n".join([line("1"), line("2"), line("3", "", "")]))
            spots = places.Places()
            self.assertEqual(places.add_address_files(spots, [source]), 2)
            spots.keep(records)
            spots.save(saved, "x")
            self.assertEqual(places.Places.load(saved, "x").apply(records), {"11": 1})
        self.assertAlmostEqual(records[0]["lat"], 37.565, 2)
        self.assertAlmostEqual(records[0]["lng"], 126.978, 2)


class Api(unittest.TestCase):
    def test_register_fills_households_of_new_buildings(self):
        record = {"bjd": "1159010500", "jibun": "7", "type": "apt", "units": None, "parking": None}
        api.apply_register([record], {"11590 10500 0 0007 0000": [
            [], [{"hhldCnt": "40", "totPkngCnt": "50"}, {"hhldCnt": "20", "totPkngCnt": "20"}]]})
        self.assertEqual((record["units"], record["parking"]["total"]), (60, 70))
        self.assertEqual(record["units_from"]["source"], "건축물대장")

    def test_kapt(self):
        records = [{"kapt": "A1", "units": 100, "parking": None, "names": []},
                   {"kapt": "A2", "units": 100, "parking": None, "names": []}]
        cache = {"A1": {"kaptdPcnt": "20", "kaptdPcntu": "90"}, "A2": {"kaptdPcnt": "0", "kaptdPcntu": None}}
        api.apply_kapt(records, cache)
        self.assertEqual(records[0]["parking"], {
            "total": 110, "above": 20, "below": 90, "units": 100, "source": "K-apt"})
        self.assertIsNone(records[1]["parking"])

    def test_one_failed_sample_does_not_stop_the_run(self):
        for working, expected in ({"kapt_base"}, True), (set(), False):
            def answer(name):
                return {"return_value": {}} if name in working else {"side_effect": api.ApiError("error 05")}
            names = ("kapt_detail", "kapt_base", "kapt_list", "supply_table", "shared_uses")
            client = mock.Mock()
            client.items.side_effect = api.ApiError("error 05")
            with mock.patch.multiple(api, **{n: mock.Mock(**answer(n)) for n in names}), mock.patch("builtins.print"):
                self.assertEqual(api.smoke(client), expected)

    def test_busy_answers_are_tried_again(self):
        busy = b'{"OpenAPI_ServiceResponse":{"cmmMsgHeader":{"returnReasonCode": "04"}}}'
        limit = b"<returnReasonCode>22</returnReasonCode>"
        good = b'{"response":{"header":{"resultCode":"00"},"body":{"item":{}}}}'
        for answers, calls in (([busy, good], 2), ([limit, good], 1)):
            with mock.patch("time.sleep"), mock.patch(
                    "urllib.request.urlopen", side_effect=[io.BytesIO(a) for a in answers]) as opened:
                try:
                    api.Client("k").body("x", {})
                except api.ApiError as error:
                    self.assertIn("22", str(error))
                self.assertEqual(opened.call_count, calls)

    def test_register(self):
        record = {"bjd": "1168010100", "jibun": "산12-3", "units": 20, "parking": None}
        self.assertEqual(api.lot_params(record), {
            "sigunguCd": "11680", "bjdongCd": "10100", "platGbCd": "1", "bun": "0012", "ji": "0003"})
        title = [{"indrAutoUtcnt": 8, "oudrAutoUtcnt": 2, "indrMechUtcnt": 0, "oudrMechUtcnt": ""},
                 {"indrAutoUtcnt": 5}]
        self.assertEqual(api.register_spaces([], title), 15)
        self.assertEqual(api.register_spaces([{"totPkngCnt": 40}], title), 40)
        self.assertIsNone(api.register_spaces([], [{"indrAutoUtcnt": 0}]))


class Capital(unittest.TestCase):
    def test_changed_codes_match(self):
        row = id_row("a", "인천광역시 서구 가상동 1", "하나아파트", "가상로 1")
        row["필지고유번호"] = "2826010500100010000"
        index = enrich.Index(match.from_id_file([row], {"28"}))
        self.assertIsNotNone(index.find("28290", {
            "type": "apt", "dong": "가상동", "jibun": "1", "name": "하나", "built": 2003}))

    def test_kapt_names(self):
        def record(name):
            return {"type": "apt", "region": "41111", "dong": "가상동", "names": [name]}

        def item(code, name):
            return {"kaptCode": code, "kaptName": name, "bjdCode": "4111110100", "as3": "가상동", "as4": ""}

        records = [record("풍림1차"), record("풍림2차"), record("하늘")]
        match.add_kapt_list(records, [item("A", "수지풍림2차"), item("B", "수지풍림1차"), item("C", "바다")])
        self.assertEqual([r.get("kapt") for r in records], ["B", "A", None])

    def test_kapt_address(self):
        rows = [id_row("a", "경기도 수원시 장안구 가상동 7", "하나", "가상로 7"),
                id_row("b", "경기도 수원시 장안구 가상동 8", "두리", "가상로 8", built="1980-01-01", units="30")]
        for row in rows:
            row["필지고유번호"] = "4111110100100010000"
        records = match.from_id_file(rows, {"41"})
        base = {"kaptName": "새이름", "bjdCode": "4111110100", "kaptdaCnt": 100, "kaptUsedate": "20031226"}
        counts = match.add_kapt_addresses(records, {
            "A": {**base, "kaptAddr": "경기도 수원시 장안구 가상동 7 새이름", "doroJuso": None},
            "B": {**base, "kaptAddr": "", "doroJuso": "경기도 수원시 장안구 가상로 8"}})
        self.assertEqual(counts, {"address": 1, "no match": 1})
        self.assertEqual(records[0]["kapt"], "A")

    def test_shop_points(self):
        text = ("시군구코드,지번주소,도로명,건물본번지,건물부번지,경도,위도\n"
                "11590,서울특별시 동작구 가상동 1,서울특별시 동작구 가상로,1,,126.95,37.5\n"
                "11590,서울특별시 동작구 가상동 1,서울특별시 동작구 가상로,1,0,126.952,37.5\n"
                "26110,부산광역시 중구 가상동 1,부산광역시 중구 가상로,1,,129.0,35.1\n")
        file = io.BytesIO()
        with zipfile.ZipFile(file, "w") as archive:
            archive.writestr("서울.csv", text)
        spots = places.Places()
        self.assertEqual(places.add_shops(spots, file.getvalue()), 2)
        place = {"region": "11590", "dong": "가상동", "jibun": "1", "road": "없는길 3"}
        self.assertEqual(spots.find(place), (37.5, 126.951))
        with tempfile.TemporaryDirectory() as folder:
            spots.save(f"{folder}/p.gz", "2026 8월")
            self.assertEqual(places.Places.load(f"{folder}/p.gz", "2026 8월").find(place), (37.5, 126.951))
            self.assertIsNone(places.Places.load(f"{folder}/p.gz", "2026 11월"))

    def unit(self, ho, own, *shared):
        return [{"mgmBldrgstPk": ho, "hoNm": ho, "exposPubuseGbCd": "1", "etcPurps": "아파트", "area": own}] + [
            {"mgmBldrgstPk": ho, "hoNm": ho, "exposPubuseGbCd": "2", "etcPurps": use, "area": area}
            for use, area in shared]

    def test_supply(self):
        shared = ("계단실,승강기", 20.0), ("벽체공유", 5.0), ("지하주차장", 40.0), ("관리사무소", 2.0)
        self.assertEqual(supply.unit_supply(self.unit("1", 84.9, *shared)), (84.9, 109.9))
        self.assertIsNone(supply.unit_supply(self.unit("1", 84.9, ("주차장", 40.0))))
        table = supply.summarise([(1, self.unit("1", 84.9, *shared))], 5)
        self.assertEqual(supply.for_areas(table, [59.9, 84.92]), [None, 109.9])
        self.assertIsNone(supply.for_areas(table, [59.9]))

    def test_pages(self):
        self.assertEqual(supply.pages(90), [1])
        self.assertEqual(supply.pages(1000), [1, 3, 5, 8, 10])


class Facilities(unittest.TestCase):
    def test_road_address_and_spread(self):
        rows = [
            ("11680", "서울특별시 강남구 테헤란로 12 (역삼동)", "37.5000", "127.0300", "", ""),
            ("11680", "서울특별시 강남구 테헤란로 12", "37.5002", "127.0302", "", ""),
            ("11680", "서울특별시 강남구 선릉로 5", "37.5000", "127.0300", "", ""),
            ("11680", "서울특별시 강남구 선릉로 5", "37.5100", "127.0400", "", ""),
            ("11680", "주소 없음", "37.5", "127.03", "", ""),
            ("11680", "서울특별시 강남구 논현로 7", "x", "127.03", "", ""),
        ]
        found = facilities.collect(rows).points
        self.assertEqual(list(found), [(places.group("11680"), "road", "테헤란로 12")])
        lat, lng, count = found[next(iter(found))]
        self.assertAlmostEqual(lat / count, 37.5001, places=4)

    def test_names(self):
        def record(name, bjd="1168010100", lat=None):
            return {"type": "apt", "region": bjd[:5], "bjd": bjd, "names": [name], "lat": lat, "lng": None}
        rows = [("11680", "", "37.5", "127.03", "1168010100", "한강마을 아파트"),
                ("11680", "", "37.5001", "127.0301", "1168010100", "한강마을아파트"),
                ("11680", "", "37.6", "127.1", "1168010100", "둘이 같은 아파트"),
                ("11680", "", "37.7", "127.2", "1168010100", "다른동 아파트")]
        known = facilities.collect(rows)
        one, twin, other, twin2 = record("한강"), record("둘이 같은 아파트"), record("다른동아파트", "1168010200"), record("둘이 같은 아파트")
        self.assertEqual(facilities.apply_names(known, [one, other]), {})  # "한강" is not the whole name
        one["names"] = ["한강마을아파트"]
        self.assertEqual(facilities.apply_names(known, [one, other]), {"11": 1})
        self.assertAlmostEqual(one["lat"], 37.50005, places=4)
        self.assertEqual(one["point"], "facility")
        self.assertIsNone(other["lat"])  # same name, other 법정동
        self.assertEqual(facilities.apply_names(known, [twin, twin2]), {})  # two 단지 with the name


if __name__ == "__main__":
    unittest.main()

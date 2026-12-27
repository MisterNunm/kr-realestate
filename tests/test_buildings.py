"""All rows here are made up."""

import datetime
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

from buildings import __main__ as cli, api, deals, enrich, facilities, match, places, shapes, supply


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

    def test_deal_counts_read_summary_tables(self):
        table = {"cols": ["region", "complex", "sale_n12", "sale_avg"], "rows": [["11590", 0, 3, 9]]}
        with tempfile.TemporaryDirectory() as folder:
            for path in ("apt.json", "apt/11.json"):
                os.makedirs(os.path.dirname(f"{folder}/summary/{path}"), exist_ok=True)
                with open(f"{folder}/summary/{path}", "w") as file:
                    json.dump(table, file)
            self.assertEqual(enrich.deal_counts(folder), {("apt", "11590", 0): 3})

    def test_index_disambiguation(self):
        def rec(source_id, dong, jibun, names, built=2020, units=500):
            return {"source_id": source_id, "region": "11440", "dong": dong, "jibun": jibun,
                    "type": "apt", "names": names, "built": built, "units": units}

        records = [
            # (a) sourced beats phantom source_id=None, and (b) 분양 vs 임대
            rec("id-sale", "대흥동", "806", ["마포그랑자이(1단지)", "마포그랑자이"], 2020, 900),
            rec("id-rent", "대흥동", "806", ["마포그랑자이(1단지,임대)", "마포그랑자이"], 2020, 150),
            rec(None, "대흥동", "806", ["마포그랑자이"], 2020, None),
            # (c) exact primary name beats shared secondary name
            rec("id-seohae", "병방동", "432-5", ["학마을서해", "학마을 영남아파트"], 1997, 1261),
            rec("id-yeongnam", "병방동", "432-5", ["학마을영남", "학마을 영남아파트"], 1997, 1047),
            rec(None, "병방동", "432-5", ["학마을영남"], 1997, None),
            # truly ambiguous co-built identical-name blocks must still return None
            rec("id-sk1", "공덕동", "479", ["공덕SK리더스뷰", "공덕SK리더스뷰 1단지"], 2021, 306),
            rec("id-sk2", "공덕동", "479", ["공덕SK리더스뷰", "공덕SK리더스뷰 2단지"], 2021, 166),
            # empty names safety
            rec("id-empty1", "가상동", "1", [], 2010, 100),
            rec("id-empty2", "가상동", "1", [], 2010, 100),
        ]
        index = enrich.Index(records)
        q = lambda dong, jibun, name, built: {"type": "apt", "dong": dong, "jibun": jibun, "name": name, "built": built}
        self.assertEqual(index.find("11440", q("대흥동", "806", "마포그랑자이", 2020))["source_id"], "id-sale")
        self.assertEqual(index.find("11440", q("대흥동", "806", "마포그랑자이(임대)", 2020))["source_id"], "id-rent")
        self.assertEqual(index.find("11440", q("병방동", "432-5", "학마을영남", 1997))["source_id"], "id-yeongnam")
        self.assertIsNone(index.find("11440", q("공덕동", "479", "공덕SK리더스뷰", 2021)))
        self.assertTrue(index.known("11440", q("공덕동", "479", "공덕SK리더스뷰", 2021)))
        self.assertIsNone(index.find("11440", q("가상동", "1", None, 2010)))

    def test_index_disambiguation_narrows_by_year_first(self):
        def rec(source_id, dong, jibun, names, built):
            return {"source_id": source_id, "region": "11350", "dong": dong, "jibun": jibun,
                    "type": "apt", "names": names, "built": built, "units": 200}

        records = [
            # Same lot, different build years where newer infill holds exact primary name
            rec("id-1992", "하계동", "256", ["중계9단지주공(영구임대)", "중계9단지주공영구임대아파트"], 1992),
            rec("id-2017", "하계동", "256", ["중계9단지주공영구임대아파트", "중계9단지주공(영구임대)"], 2017),
            # Same lot, different build years where rental differs from query name
            rec("id-rent93", "대방동", "503", ["대방주공(임대)", "대방주공"], 1993),
            rec("id-sale95", "대방동", "503", ["대방주공"], 1995),
            # Rebuilt site keeping same name: old sourced vs new unsourced
            rec("id-old85", "가상동", "50", ["재건축단지"], 1985),
            rec(None, "가상동", "50", ["재건축단지"], 2025),
        ]
        index = enrich.Index(records)
        q = lambda dong, jibun, name, built: {"type": "apt", "dong": dong, "jibun": jibun, "name": name, "built": built}
        self.assertEqual(index.find("11350", q("하계동", "256", "중계9단지주공영구임대아파트", 1992))["source_id"], "id-1992")
        self.assertEqual(index.find("11350", q("하계동", "256", "중계9단지주공영구임대아파트", 2017))["source_id"], "id-2017")
        self.assertEqual(index.find("11350", q("대방동", "503", "대방주공", 1993))["source_id"], "id-rent93")
        self.assertEqual(index.find("11350", q("대방동", "503", "대방주공", 1995))["source_id"], "id-sale95")
        self.assertEqual(index.find("11350", q("가상동", "50", "재건축단지", 2025))["built"], 2025)
        self.assertEqual(index.find("11350", q("가상동", "50", "재건축단지", 1985))["built"], 1985)

    def test_index_disambiguation_sibling_tokens(self):
        def rec(source_id, dong, jibun, names, built=1996, units=500):
            return {"source_id": source_id, "region": "41281", "dong": dong, "jibun": jibun,
                    "type": "apt", "names": names, "built": built, "units": units}

        records = [
            rec("id-sungwon", "개포동", "12", ["성원대치2단지일반분양(11개동)", "대치,대청 아파트"], 1992, 1753),
            rec("id-samik", "개포동", "12", ["삼익대청아파트301동~306동", "대치,대청 아파트"], 1992, 822),
            rec("id-life", "화정동", "851", ["달빛마을2단지(라이프)", "달빛마을"], 1996, 1391),
            rec("id-buyoung", "화정동", "851", ["달빛마을2단지(부영)", "달빛마을"], 1996, 1391),
            rec("id-sk1", "공덕동", "479", ["공덕SK리더스뷰", "공덕SK리더스뷰 1단지"], 2021, 306),
            rec("id-sk2", "공덕동", "479", ["공덕SK리더스뷰", "공덕SK리더스뷰 2단지"], 2021, 166),
        ]
        index = enrich.Index(records)
        q = lambda dong, jibun, name, built: {"type": "apt", "dong": dong, "jibun": jibun, "name": name, "built": built}
        self.assertEqual(index.find("41281", q("개포동", "12", "성원대치2단지아파트", 1992))["source_id"], "id-sungwon")
        self.assertEqual(index.find("41281", q("화정동", "851", "달빛(라이프)2", 1996))["source_id"], "id-life")
        self.assertIsNone(index.find("41281", q("공덕동", "479", "공덕SK리더스뷰", 2021)))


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


class ShapesUnit(unittest.TestCase):
    def test_wanted_lots_keeps_apt_only(self):
        apt = {"region": "11590", "dong": "가상동", "jibun": "10", "type": "apt"}
        villa = {"region": "11590", "dong": "가상동", "jibun": "12", "type": "villa"}
        no_lot = {"region": "11590", "dong": "가상동", "jibun": None, "type": "apt"}
        got = shapes.wanted_lots([apt, villa, no_lot])
        self.assertEqual(got, {("11590", "가상동", "10")})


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

    def test_update_bjd_for_reorganized_codes(self):
        with tempfile.TemporaryDirectory() as folder:
            enrich.save(f"{folder}/apt-trade-41-2026.jsonl.gz", [{"region": "41595", "month": "202607", "items": [
                {"sggCd": "41595", "umdCd": "10300", "umdNm": "능동", "jibun": "10"},
                {"sggCd": "41597", "umdCd": "10100", "umdNm": "능동", "jibun": "20"},
                {"sggCd": "41590", "umdCd": "10100", "umdNm": "능동", "jibun": "30"},  # old code ignored
            ]}])
            by_lot, by_dong = deals.current_bjd(folder, "apt-trade-*-2026")
        records = [
            {"region": "41595", "dong": "능동", "jibun": "10", "bjd": "4159010100"},  # lot resolves ambiguous 능동
            {"region": "41597", "dong": "능동", "jibun": "20", "bjd": "4159010100"},  # lot resolves ambiguous 능동
            {"region": "41595", "dong": "능동", "jibun": "99", "bjd": "4159010100"},  # ambiguous dong stays unchanged
            {"region": "28275", "dong": "가정동", "jibun": "5", "bjd": "2826010800"},  # resolved via kapt_listed
            {"region": "11590", "dong": "가상동", "jibun": "1", "bjd": "1159010500"},  # untouched
        ]
        kapt_listed = [{"bjdCode": "2827510600", "as3": "가정동", "as4": ""}]
        self.assertEqual(deals.update_bjd(records, by_lot, by_dong, kapt_listed), 3)
        self.assertEqual([r["bjd"] for r in records], [
            "4159510300", "4159710100", "4159010100", "2827510600", "1159010500",
        ])

    def test_new_apartments_skips_ambiguous_known_lots(self):
        row1 = {**id_row("a", "서울특별시 동작구 가상동 10", "쌍둥이", "가상로 10", built="2021-01-01"),
                "단지명_건축물대장": "쌍둥이 1단지"}
        row2 = {**id_row("b", "서울특별시 동작구 가상동 10", "쌍둥이", "가상로 10", built="2021-01-01"),
                "단지명_건축물대장": "쌍둥이 2단지"}
        rebuilt = id_row("c", "서울특별시 동작구 가상동 12", "새아파트", "가상로 12", built="2024-01-01")
        known = match.from_id_file([row1, row2, rebuilt], {"11"})
        base = {"umdNm": "가상동", "roadNm": "가상로", "roadNmBonbun": "00010", "roadNmBubun": "00000"}
        with tempfile.TemporaryDirectory() as folder:
            enrich.save(f"{folder}/apt-trade-11-2026.jsonl.gz", [{"region": "11590", "month": "202601", "items": [
                {**base, "jibun": "10", "aptNm": "쌍둥이", "buildYear": "2021"},
                {**base, "jibun": "12", "aptNm": "옛아파트", "buildYear": "1982"},
                {**base, "jibun": "99", "aptNm": "진짜새단지", "buildYear": "2026"},
            ]}])
            buildings = deals.read(folder, "apt", "apt-trade-*")
        added = deals.new_apartments(buildings, known)
        self.assertEqual([(r["jibun"], r["names"][0]) for r in added], [("12", "옛아파트"), ("99", "진짜새단지")])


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

    def test_apply_kapt_uses_kapt_base_units(self):
        records = [
            {"kapt": "A1", "units": None, "parking": None, "names": []},
            {"kapt": "A2", "units": 400, "units_from": {"source": "ID", "date": None},
             "parking": {"total": 1200, "units": 400, "source": "서울시 공동주택 아파트 정보"}, "names": []},
        ]
        cache = {"A1": {"kaptdPcnt": "10", "kaptdPcntu": "290"}, "A2": {"kaptdPcnt": "100", "kaptdPcntu": "1100"}}
        bases = {"A1": {"kaptdaCnt": 250.0}, "A2": {"kaptdaCnt": 1000.0}}
        api.apply_kapt(records, cache, bases)
        self.assertEqual(records[0]["units"], 250)
        self.assertEqual(records[0]["units_from"], {"source": "K-apt", "date": None})
        self.assertEqual(records[0]["parking"]["units"], 250)
        self.assertEqual(records[1]["parking"]["units"], 1000)
        self.assertEqual(enrich.households(records[1])["other"], {"total": 1000, "source": "K-apt"})

    def test_register_spaces_dedup_repeated_site_total(self):
        # 7 identical residential rows totaling 12,705 for 1,076 units -> repeated site total 1,815.
        dup_title = [{"hhldCnt": 150, "mainPurpsCdNm": "공동주택", "indrAutoUtcnt": 765, "oudrAutoUtcnt": 1050}
                     for _ in range(7)]
        self.assertEqual(api.register_spaces([], dup_title, units=1076), 1815)
        # Valid per-building sum (10 + 10 = 20 for 20 units) stays summed.
        normal_title = [{"hhldCnt": 10, "mainPurpsCdNm": "공동주택", "indrAutoUtcnt": 10} for _ in range(2)]
        self.assertEqual(api.register_spaces([], normal_title, units=20), 20)
        # Mixed with a small commercial row (hhldCnt=0) still dedups identical residential rows.
        with_shop = dup_title + [{"hhldCnt": 0, "mainPurpsCdNm": "근린생활시설", "oudrAutoUtcnt": 4}]
        self.assertEqual(api.register_spaces([], with_shop, units=1076), 1815)

    def test_apply_register_shared_apt_lots(self):
        # Case 1: one peer has combined K-apt/Seoul parking covering the whole lot.
        p1 = {"bjd": "1171011100", "jibun": "89", "type": "apt", "units": 2000,
              "parking": {"total": 5000, "above": 1800, "below": 3200, "units": 5000, "source": "K-apt"}}
        p2 = {"bjd": "1171011100", "jibun": "89", "type": "apt", "units": 1500, "parking": None}
        p3 = {"bjd": "1171011100", "jibun": "89", "type": "apt", "units": 1500, "parking": None}
        # Case 2: no peer has parking, register hhldCnt matches sum of apt units.
        r1 = {"bjd": "4111710100", "jibun": "10", "type": "apt", "units": 600, "parking": None}
        r2 = {"bjd": "4111710100", "jibun": "10", "type": "apt", "units": 600, "parking": None}
        # Shared with a villa: must still be skipped.
        v1 = {"bjd": "1159010500", "jibun": "2", "type": "apt", "units": 80, "parking": None}
        v2 = {"bjd": "1159010500", "jibun": "2", "type": "villa", "units": 10, "parking": None}
        cache = {
            "41117 10100 0 0010 0000": [[{"hhldCnt": 1200, "totPkngCnt": 1500}], []],
            "11590 10500 0 0002 0000": [[{"hhldCnt": 90, "totPkngCnt": 90}], []],
        }
        api.apply_register([p1, p2, p3, r1, r2, v1, v2], cache)
        self.assertEqual(p2["parking"], p1["parking"])
        self.assertEqual(p3["parking"], p1["parking"])
        self.assertEqual(r1["parking"], {"total": 1500, "above": None, "below": None, "units": 1200, "source": "건축물대장"})
        self.assertEqual(r2["parking"], r1["parking"])
        self.assertIsNone(v1["parking"])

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

    def test_fill_stops_on_daily_limit_22(self):
        for message in ("x: result 22", "x: error 22"):
            calls = []

            def get(key):
                calls.append(key)
                if key == "k0":
                    raise api.ApiError(message)
                return {"ok": key}

            with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print"):
                keys = [f"k{i}" for i in range(90)]
                cache = api.fill(f"{folder}/cache.jsonl.gz", keys, get, limit=90, deadline=1e18, workers=2)
            # Stopped after the first batch of 80 despite only 1 error (< 10).
            self.assertEqual(len(calls), 80)
            self.assertEqual(len(cache), 79)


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

    def test_supply_bad_and_zero_areas(self):
        for bad in (0, -10, "", None, "abc", float("nan"), float("inf")):
            self.assertIsNone(supply.unit_supply(self.unit("1", bad, ("계단실", 20.0))))
        # Missing "area" key entirely
        self.assertIsNone(supply.unit_supply([
            {"mgmBldrgstPk": "1", "hoNm": "1", "exposPubuseGbCd": "1", "etcPurps": "아파트"},
            {"mgmBldrgstPk": "1", "hoNm": "1", "exposPubuseGbCd": "2", "etcPurps": "계단실"},
        ]))
        # Own=0 with shared=0 must not ZeroDivisionError
        self.assertIsNone(supply.unit_supply(self.unit("1", 0, ("계단실", 0))))
        # Bad/non-positive shared rows are ignored safely while valid positive shared rows still count
        rows = self.unit("1", 84.9, ("계단실", 20.0), ("복도", "bad"), ("승강기", None), ("벽체", -5.0), ("현관", 0))
        self.assertEqual(supply.unit_supply(rows), (84.9, 104.9))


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


class MainLoop(unittest.TestCase):
    def test_look_up_returns_newly_cached_count(self):
        records = [
            {"type": "apt", "region": "11590", "bjd": "1159010500", "jibun": "1",
             "units": 100, "parking": None, "kapt": "A1"},
            {"type": "apt", "region": "11590", "bjd": "1159010500", "jibun": "2",
             "units": 200, "parking": None, "kapt": "A2"},
        ]
        with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print"):
            # Pre-seed kapt-11 fallback so A1 is already known and must not be counted as newly added.
            api.write_cache(f"{folder}/kapt-11.jsonl.gz", {"A1": {"kaptdPcnt": "10", "kaptdPcntu": "90"}})
            with mock.patch.object(api, "kapt_detail", return_value={"kaptdPcnt": "20", "kaptdPcntu": "180"}), \
                 mock.patch.object(api, "register", return_value=[[], []]), \
                 mock.patch.object(api, "supply_table", return_value={"84.00": 108.0}):
                added = cli.look_up(mock.Mock(), records, folder, limit=10, minutes=5)
                # 1 new kapt (A2) + 2 new register + 2 new supply = 5
                self.assertEqual(added, 5)
                # Second call with everything cached adds 0
                self.assertEqual(cli.look_up(mock.Mock(), records, folder, limit=10, minutes=5), 0)

    def test_collect_multi_round_rollover_villa_and_publish(self):
        year = datetime.datetime.now(cli.KST).year
        id_rows = [
            id_row("a", "서울특별시 동작구 가상동 1", "하나아파트", "가상로 1", kind="1", units="100"),
            id_row("b", "서울특별시 동작구 가상동 2", "공유아파트", "가상로 2", kind="1", units="80"),
            id_row("v", "서울특별시 동작구 가상동 2", "공유빌라", "가상로 2", kind="3", units="10"),
        ]
        seoul_rows = [seoul_row(f"더미{i}", "딴길", str(i + 100)) for i in range(2000)]

        fake_sources = mock.Mock()
        fake_sources.ID_FILE = "id"
        fake_sources.SHOPS = "shops"
        fake_sources.ZONE_FILE = "zone"
        fake_sources.LINK_TABLE = "link"
        fake_sources.portal_file.side_effect = lambda ds, *_: (f"{ds}-2026.zip", b"raw")
        fake_sources.portal_info.return_value = ("shops-2026", "url")
        fake_sources.rows.return_value = id_rows
        fake_sources.file_date.return_value = "2026-01-01"
        fake_sources.seoul_list.return_value = seoul_rows
        fake_sources.portal_standard.return_value = []

        fake_zones = mock.Mock()
        fake_zones.at.return_value = None
        fake_zones.near.return_value = None
        fake_schools = mock.Mock()
        fake_schools.Zones.return_value = fake_zones
        fake_schools.merge.return_value = None

        fake_shapes = mock.Mock()
        fake_shapes.files.return_value = []
        fake_shapes.homes_of.return_value = ()

        fake_facilities = mock.Mock()
        fake_facilities.playgrounds.return_value = []
        fake_facilities.chargers.return_value = []
        fake_facilities.collect.return_value = places.Places()
        fake_facilities.name_check.return_value = {}
        fake_facilities.apply_names.return_value = {}

        with tempfile.TemporaryDirectory() as folder:
            # Previous-year rent-only apartment must be picked up across year rollover.
            enrich.save(f"{folder}/apt-rent-11-{year - 1}.jsonl.gz", [{
                "region": "11590", "month": f"{year - 1}12",
                "items": [{"umdNm": "가상동", "jibun": "77", "aptNm": "작년전세단지", "buildYear": "2025"}],
            }])
            # Pre-seed shop/facility caches so those paths stay local.
            places.Places().save(f"{folder}/shop-points.jsonl.gz", "shops-2026")
            places.Places().save(f"{folder}/facility-points.jsonl.gz", cli.FACILITIES)

            call_idx = {"n": 0}
            round_results = [2, 1, 0]

            def fake_look_up(client, recs, fld, lim, mins):
                idx = call_idx["n"]
                call_idx["n"] += 1
                if idx == 1:
                    # On round 2, add register parking for lot 2 (shared by apt + villa).
                    # Because villa stays in all_records across rounds, apply_register must NOT assign it!
                    api.write_cache(f"{fld}/register.jsonl.gz", {
                        "11590 10500 0 0002 0000": [[], [{"hhldCnt": "80", "totPkngCnt": "90"}]],
                    })
                return round_results[idx]

            fake_modules = {
                "buildings.sources": fake_sources,
                "buildings.schools": fake_schools,
                "buildings.shapes": fake_shapes,
                "buildings.facilities": fake_facilities,
            }
            out_path = f"{folder}/buildings.jsonl.gz"
            with mock.patch.dict(os.environ, {"DATA_GO_KR_KEY": "test-key"}), \
                 mock.patch.dict(sys.modules, fake_modules), \
                 mock.patch.object(api.Client, "reachable", return_value=True), \
                 mock.patch.object(api, "smoke", return_value=True), \
                 mock.patch.object(api, "fill", return_value={}), \
                 mock.patch.object(cli, "look_up", side_effect=fake_look_up) as mocked_lookup, \
                 mock.patch.object(cli.subprocess, "run") as mocked_run, \
                 mock.patch("builtins.print"):
                cli.collect(out_path, limit=100, minutes=35, rounds=5, publish=True)

            # Public files downloaded once (ID_FILE + ZONE_FILE), NOT repeated per round.
            self.assertEqual(fake_sources.portal_file.call_count, 2)
            # Early-stopped after round 3 returned 0 (3 calls total, not 5).
            self.assertEqual(mocked_lookup.call_count, 3)
            # Published only for rounds 0 and 1 (not round 2 when added == 0).
            self.assertEqual(mocked_run.call_count, 2)
            expected_cmd = ["sh", ".github/buildings-publish.sh",
                            "kapt", "kapt-list", "kapt-base", "register", "supply", "buildings"]
            mocked_run.assert_called_with(expected_cmd, check=True)

            saved = enrich.load(out_path)
            self.assertTrue(all(r["type"] in cli.USED for r in saved))
            self.assertTrue(any("작년전세단지" in r["names"] for r in saved))
            shared_apt = next(r for r in saved if "공유아파트" in r["names"])
            self.assertIsNone(shared_apt["parking"])

    def test_collect_round0_publish_gate(self):
        id_rows = [id_row("a", "서울특별시 동작구 가상동 1", "하나아파트", "가상로 1", kind="1", units="100")]
        seoul_rows = [seoul_row(f"더미{i}", "딴길", str(i + 100)) for i in range(2000)]

        def run_once(base_added_items):
            fake_sources = mock.Mock()
            fake_sources.ID_FILE, fake_sources.SHOPS, fake_sources.ZONE_FILE, fake_sources.LINK_TABLE = "id", "sh", "z", "l"
            fake_sources.portal_file.side_effect = lambda ds, *_: (f"{ds}.zip", b"raw")
            fake_sources.portal_info.return_value = ("shops-2026", "url")
            fake_sources.rows.return_value = id_rows
            fake_sources.file_date.return_value = "2026-01-01"
            fake_sources.seoul_list.return_value = seoul_rows
            fake_sources.portal_standard.return_value = []
            fake_zones = mock.Mock(at=mock.Mock(return_value=None), near=mock.Mock(return_value=None))
            fake_schools = mock.Mock(Zones=mock.Mock(return_value=fake_zones), merge=mock.Mock(return_value=None))
            fake_shapes = mock.Mock(files=mock.Mock(return_value=[]), homes_of=mock.Mock(return_value=()))
            fake_modules = {
                "buildings.sources": fake_sources,
                "buildings.schools": fake_schools,
                "buildings.shapes": fake_shapes,
                "buildings.facilities": mock.Mock(name_check=mock.Mock(return_value={}), apply_names=mock.Mock(return_value={})),
            }

            def fake_fill(path, *args, **kwargs):
                if path.endswith("kapt-base.jsonl.gz"):
                    return base_added_items
                return {}

            with tempfile.TemporaryDirectory() as folder:
                places.Places().save(f"{folder}/shop-points.jsonl.gz", "shops-2026")
                places.Places().save(f"{folder}/facility-points.jsonl.gz", cli.FACILITIES)
                with mock.patch.dict(os.environ, {"DATA_GO_KR_KEY": "k"}), \
                     mock.patch.dict(sys.modules, fake_modules), \
                     mock.patch.object(api.Client, "reachable", return_value=True), \
                     mock.patch.object(api, "smoke", return_value=True), \
                     mock.patch.object(api, "fill", side_effect=fake_fill), \
                     mock.patch.object(cli, "look_up", return_value=0) as mocked_lookup, \
                     mock.patch.object(cli.subprocess, "run") as mocked_run, \
                     mock.patch("builtins.print"):
                    cli.collect(f"{folder}/buildings.jsonl.gz", limit=100, minutes=35, rounds=4, publish=True)
                return mocked_lookup.call_count, mocked_run.call_count

        # added == 0 and base_added == 0: 1 round, 0 publishes
        self.assertEqual(run_once({}), (1, 0))
        # added == 0 and base_added > 0: 1 round, 1 publish
        self.assertEqual(run_once({"K1": {}}), (1, 1))

    def test_main_cli_rounds_and_publish(self):
        argv = ["buildings", "collect", "--limit", "2000", "--minutes", "35", "--rounds", "8", "--publish"]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(cli, "collect") as mocked_collect:
            cli.main()
        mocked_collect.assert_called_once_with("raw/buildings.jsonl.gz", 2000, 35.0, 8, True)


if __name__ == "__main__":
    unittest.main()

import unittest

from pipeline.rates import latest, pick


def item(code, name, parent=None):
    return {"ITEM_CODE": code, "ITEM_NAME": name, "P_ITEM_CODE": parent}


class Rates(unittest.TestCase):
    items = [item("A", "가계대출"), item("B", "주택담보대출", "A"), item("C", "고정형", "B"), item("D", "변동형", "B"), item("E", "고정형", "A")]

    def test_picks_series_by_name(self):
        self.assertEqual(pick(self.items), {"all": "B", "fixed": "C", "variable": "D"})

    def test_a_missing_series_stops_the_update(self):
        with self.assertRaises(SystemExit):
            pick(self.items[:3])

    def test_newest_month_that_all_series_have(self):
        def rows(*values):
            return [{"TIME": month, "DATA_VALUE": value} for month, value in values]
        self.assertEqual(latest({"all": rows(("202610", "4.1"), ("202611", "4.2")), "fixed": rows(("202610", "4.3")), "variable": rows(("202610", "4"), ("202611", "4"))}),
                         {"month": "2026-10", "all": 4.1, "fixed": 4.3, "variable": 4.0})


if __name__ == "__main__":
    unittest.main()

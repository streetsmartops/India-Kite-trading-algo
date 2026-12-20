"""Positions -> Protected stocks: read from a simulated Kite (no network), into a temporary folder."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine import protected as pr

TODAY = dt.datetime(2026, 12, 21, 10, 30)


class FakeKite:
    def __init__(self, holdings):
        self.h, self.calls = holdings, []

    def holdings(self):
        self.calls.append("holdings")
        if isinstance(self.h, Exception):
            raise self.h
        return self.h

    def __getattr__(self, name):  # anything else (orders, place_order, ...) must never be called
        raise AssertionError(f"Protected stocks tab called kite.{name}")


def h(sym, qty, avg, last, close, t1=0, exch="NSE"):
    return {"tradingsymbol": sym, "exchange": exch, "quantity": qty, "t1_quantity": t1,
            "average_price": avg, "last_price": last, "close_price": close}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.prot = ["CORE1", "CORE2", "CORE3"]
        self.kite = None
        for name, val in (("SNAP", self.tmp / "snap.json"), ("HISTORY", self.tmp / "hist.json"), ("SINCE", self.tmp / "since.json"),
                          ("load_config", lambda: {"protected_symbols": self.prot}), ("kite_client", lambda: self.kite),
                          ("now_ist", lambda: TODAY)):
            p = mock.patch.object(pr, name, val)
            p.start()
            self.addCleanup(p.stop)

    def holdings(self):
        return [h("CORE1", 10, 100.0, 120.0, 118.0), h("CORE2", 5, 200.0, 190.0, 195.0, t1=5),
                h("OTHER", 50, 10.0, 12.0, 11.0)]  # OTHER isn't protected: never shown


class LiveRead(Base):
    def test_lists_only_protected_with_day_change_and_total_profit(self):
        self.kite = FakeKite(self.holdings())
        d = pr.read()
        self.assertTrue(d["live"])
        rows = {r["symbol"]: r for r in d["rows"]}
        self.assertEqual(set(rows), {"CORE1", "CORE2"})
        c1, c2 = rows["CORE1"], rows["CORE2"]
        self.assertEqual((c1["qty"], c1["value"], c1["pnl"], c1["day_change"]), (10, 1200.0, 200.0, 20.0))
        self.assertEqual((c1["pnl_pct"], c1["day_change_pct"]), (20.0, 1.69))
        self.assertEqual((c2["qty"], c2["pnl"], c2["day_change"]), (10, -100.0, -50.0))  # T1 shares counted
        self.assertEqual(d["totals"], {"stocks": 2, "invested": 3000.0, "value": 3100.0, "pnl": 100.0, "pnl_pct": 3.33,
                                       "day_change": -30.0, "day_change_pct": -0.96})
        self.assertEqual(d["not_held"], ["CORE3"])
        self.assertEqual(self.kite.calls, ["holdings"])  # read-only

    def test_same_stock_on_two_exchanges_is_one_row(self):
        self.kite = FakeKite([h("CORE1", 10, 100.0, 120.0, 118.0), h("CORE1", 10, 110.0, 120.0, 118.0, exch="BSE")])
        r = pr.read()["rows"]
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["qty"], r[0]["avg_price"], r[0]["pnl"]), (20, 105.0, 300.0))

    def test_saves_one_value_per_day_for_the_chart(self):
        self.kite = FakeKite(self.holdings())
        pr.read(); pr.read()
        self.assertEqual(pr.read()["history"], [{"date": "2026-12-21", "value": 3100.0, "invested": 3000.0}])


class NotLoggedIn(Base):
    def test_shows_the_last_read_with_its_time(self):
        self.kite = FakeKite(self.holdings())
        pr.read()
        self.kite = None
        d = pr.read()
        self.assertFalse(d["live"])
        self.assertEqual(d["as_of"], "2026-12-21T10:30:00")
        self.assertEqual(len(d["rows"]), 2)

    def test_nothing_read_yet(self):
        d = pr.read()
        self.assertEqual((d["live"], d["rows"], d["not_held"], d["as_of"]), (False, [], [], None))

    def test_kite_error_keeps_the_last_read(self):
        self.kite = FakeKite(self.holdings())
        pr.read()
        self.kite = FakeKite(ConnectionError("timeout"))
        d = pr.read()
        self.assertFalse(d["live"])
        self.assertIn("timeout", d["error"])
        self.assertEqual(len(d["rows"]), 2)

    def test_a_stock_removed_from_the_list_drops_out(self):
        self.kite = FakeKite(self.holdings())
        pr.read()
        self.kite, self.prot = None, ["CORE1"]
        self.assertEqual([r["symbol"] for r in pr.read()["rows"]], ["CORE1"])


class HeldSince(Base):
    def test_days_held_from_the_date_you_set(self):
        self.kite = FakeKite(self.holdings())
        self.assertTrue(pr.set_since("core1", "2025-12-21")["ok"])
        rows = {r["symbol"]: r for r in pr.read()["rows"]}
        self.assertEqual((rows["CORE1"]["held_since"], rows["CORE1"]["days_held"]), ("2025-12-21", 365))
        self.assertIsNone(rows["CORE2"]["days_held"])

    def test_refuses_bad_input(self):
        for sym, date in (("OTHER", "2025-01-01"), ("CORE1", "2027-01-01"), ("CORE1", "21/12/2025")):
            self.assertFalse(pr.set_since(sym, date)["ok"], (sym, date))
        self.assertEqual(json.loads((self.tmp / "since.json").read_text()) if (self.tmp / "since.json").exists() else {}, {})

    def test_clear(self):
        pr.set_since("CORE1", "2025-12-21")
        self.assertTrue(pr.set_since("CORE1", "")["ok"])
        self.assertEqual(json.loads((self.tmp / "since.json").read_text()), {})


if __name__ == "__main__":
    unittest.main()

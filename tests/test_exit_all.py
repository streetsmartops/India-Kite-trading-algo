"""Offline tests for "Exit all trades" (Positions tab kill switch). Same simulated Kite as the exit-today
tests, plus your Kite holdings: no network, no real orders, a temporary folder instead of data/."""
import unittest

from engine import exit_today as ex, store
from test_exit_today import Base, FakeKite


class FakeKiteWithHoldings(FakeKite):
    def __init__(self, day):
        super().__init__(day)
        self.hold = {}  # symbol -> (settled quantity, T1 quantity)

    def holdings(self):
        return [{"exchange": "NSE", "tradingsymbol": s, "quantity": q, "t1_quantity": t1}
                for s, (q, t1) in self.hold.items()]


class Live(Base):
    def setUp(self):
        super().setUp()
        self.kite.__class__ = FakeKiteWithHoldings
        self.kite.hold = {}

    def older(self, sym, qty=10, in_kite=None, t1=0, days_ago=5):
        self.bought(sym, qty, days_ago=days_ago)
        self.kite.hold[sym] = (qty if in_kite is None else in_kite, t1)

    def reasons(self):
        with store.conn() as c:
            return {r["reason"] for r in c.execute("SELECT reason FROM orders WHERE side='SELL'")}

    def test_sells_every_position_except_protected_and_stays_paused(self):
        self.bought("NEW"); self.older("OLD"); self.older("OLDER", 5, days_ago=40)
        self.bought("MYCORE"); self.kite.hold["MYCORE"] = (50, 0)
        r = ex.exit_all("EXIT ALL")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.held(), {"MYCORE": 10})
        self.assertEqual(sorted((o["tradingsymbol"], o["quantity"]) for o in self.kite.sells()),
                         [("NEW", 10), ("OLD", 10), ("OLDER", 5)])
        self.assertTrue(self.kill.exists())
        self.assertEqual(self.reasons(), {"EXIT ALL (kill switch)"})

    def test_needs_exit_all_typed(self):
        self.older("OLD")
        for wrong in ("", "EXIT", "exit al"):
            self.assertFalse(ex.exit_all(wrong)["ok"])
        self.assertFalse(self.kill.exists())
        self.assertEqual(self.kite.sells(), [])
        self.assertTrue(ex.exit_all(" exit all ")["ok"])  # case and spaces don't matter

    def test_your_own_extra_shares_are_kept(self):
        self.older("OLD", 10, in_kite=25)  # you hold 15 more yourself
        self.assertTrue(ex.exit_all("EXIT ALL")["ok"])
        self.assertEqual([o["quantity"] for o in self.kite.sells("OLD")], [10])

    def test_never_sells_more_than_kite_shows(self):
        self.older("PART", 10, in_kite=4)   # 6 sold by hand
        self.older("GONE", 10, in_kite=0)   # all sold by hand
        self.older("MISSING", 10); del self.kite.hold["MISSING"]
        r = ex.exit_all("EXIT ALL")
        self.assertFalse(r["ok"])
        self.assertEqual([(o["tradingsymbol"], o["quantity"]) for o in self.kite.sells()], [("PART", 4)])
        why = {x["symbol"]: x["why"] for x in r["rows"]}
        self.assertIn("Kite shows 4 of 10 share(s) in your account", why["PART"])

    def test_counts_t1_shares_and_todays_sells(self):
        self.older("YDAY", 10, in_kite=0, t1=10, days_ago=1)  # bought yesterday: still T1 in Kite
        self.older("HALF", 10); self.kite.day["HALF"] = -6     # 6 sold by hand today
        self.assertFalse(ex.exit_all("EXIT ALL")["ok"])
        self.assertEqual(sorted((o["tradingsymbol"], o["quantity"]) for o in self.kite.sells()), [("HALF", 4), ("YDAY", 10)])

    def test_preview_lists_everything_with_dates(self):
        self.bought("NEW"); self.older("OLD")
        p = ex.preview("all")
        self.assertTrue(p["allowed"], p)
        self.assertEqual((p["scope"], p["older"], sorted(x["symbol"] for x in p["sell"])), ("all", 0, ["NEW", "OLD"]))
        self.assertTrue(all(x["entry_date"] for x in p["sell"]))
        self.assertEqual(sorted(x["symbol"] for x in ex.preview()["sell"]), ["NEW", "OLD"])  # the top button lists the same

    def test_nothing_to_sell(self):
        self.bought("MYCORE")
        p = ex.preview("all")
        self.assertFalse(p["allowed"])
        self.assertIn("holds no positions", p["blockers"][0])
        self.assertFalse(ex.exit_all("EXIT ALL")["ok"])
        self.assertFalse(self.kill.exists())

    def test_top_button_sells_the_same_as_exit_all(self):
        self.bought("NEW"); self.older("OLD"); self.bought("MYCORE")
        self.assertFalse(ex.exit_today("EXIT ALL")["ok"])  # the top button's word is EXIT
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        self.assertEqual(self.held(), {"MYCORE": 10})
        self.assertEqual(self.reasons(), {"EXIT ALL (kill switch)"})

    def test_refused_order_is_recorded_as_exit_all(self):
        self.older("OLD"); self.kite.script["OLD"] = ["refuse"]
        r = ex.exit_all("EXIT ALL")
        self.assertFalse(r["ok"])
        with store.conn() as c:
            row = c.execute("SELECT status, reason FROM orders WHERE symbol='OLD' AND side='SELL'").fetchone()
        self.assertEqual(row["status"], "REJECTED")
        self.assertTrue(row["reason"].startswith("EXIT ALL (kill switch)"))


class Paper(Base):
    mode = "paper"

    def test_paper_sells_everything_without_kite(self):
        self.bought("NEW"); self.bought("OLD", days_ago=9); self.bought("MYCORE")
        r = ex.exit_all("EXIT ALL")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.held(), {"MYCORE": 10})
        self.assertEqual(self.kite.sells(), [])
        self.assertTrue(r["message"].startswith("Exit all: 2 of 2"))


if __name__ == "__main__":
    unittest.main()

"""Two promises, tested on every path that can sell (scan, Exit today's trades, Exit all trades, Test run):

1. Protected holdings (settings.json protected_symbols) are never bought or sold.
2. Shares you buy yourself in Kite, outside the app, are never sold: the app only sells what it bought,
   and never imports your Kite holdings as its own positions.

A simulated Kite is used: no network and no real orders."""
import json
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from engine import backtest, broker, exit_today as ex, runner, store
from engine.config import SETTINGS_TEMPLATE, ProtectedSymbolError
from engine.data import KiteData
from test_exit_all import FakeKiteWithHoldings
from test_exit_today import Base

CFG = {"strategy": {"high_lookback_days": 252}, "exit": {"profit_target_pct": {"large": 4.98, "mid": 9.98, "small": 19.98}},
       "execution": {"limit_buffer_pct": 0.5, "max_orders_per_day": 50, "stop_loss_pct": 5}}


def flat(days=300, px=100.0):
    idx = pd.bdate_range("2025-01-01", periods=days)
    return pd.DataFrame({"open": px, "high": px, "low": px, "close": px, "volume": 1e6}, index=idx)


def rising(days=520):
    """A fall, a base, then a firm rise below the old high: a clean buy crossover."""
    idx = pd.bdate_range("2024-01-01", periods=days)
    close = pd.Series(list(np.full(200, 200.0)) + list(np.linspace(200, 100, 150)) + list(np.linspace(100, 95, 80))
                      + list(np.linspace(98, 150, 90)), index=idx)[:days]
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 5e6}, index=idx)


class Setup(Base):
    def setUp(self):
        super().setUp()
        self.kite.__class__ = FakeKiteWithHoldings
        self.kite.hold = {}
        self.cfg.update(CFG)

    def mine(self, sym, qty, today=False):
        """Shares you bought yourself in Kite: they are in Kite, never in the app's own records."""
        if today:
            self.kite.day[sym] = self.kite.day.get(sym, 0) + qty
        else:
            q, t1 = self.kite.hold.get(sym, (0, 0))
            self.kite.hold[sym] = (q + qty, t1)

    def algo_older(self, sym, qty=10):
        self.bought(sym, qty, days_ago=10)  # also puts it in the simulated Kite holdings

    def scan_sells(self, price, protected=frozenset({"MYCORE"})):
        """Run the scan's sell step in live mode with every stock at `price`."""
        syms = set(self.kite.hold) | set(self.kite.day) | {p["symbol"] for p in store.positions()}
        self.kite.prices = {s: price for s in syms}
        lb = broker.KiteBroker(self.kite, KiteData(self.kite), self.cfg)
        runner._sell_check(self.cfg, KiteData(self.kite), lb, {s: flat() for s in syms}, {}, set(protected))

    def sold(self):
        return sorted((o["tradingsymbol"], o["quantity"]) for o in self.kite.sells())


class Protected(Setup):
    def test_scan_never_sells_protected_at_target_high_or_stop(self):
        self.algo_older("MYCORE")  # e.g. bought before it was protected
        for price in (130.0, 200.0, 50.0):  # above target, above 52-week high, below stop-loss
            self.scan_sells(price)
        self.assertEqual(self.sold(), [])
        self.assertEqual(self.held(), {"MYCORE": 10})

    def test_order_guard_blocks_protected_even_if_asked(self):
        self.algo_older("MYCORE")
        self.kite.prices["MYCORE"] = 100.0
        for b in (broker.KiteBroker(self.kite, KiteData(self.kite), self.cfg), broker.PaperBroker()):
            with self.assertRaises(ProtectedSymbolError):
                b.sell("MYCORE", 10, 100.0, "test")
            with self.assertRaises(ProtectedSymbolError):
                b.buy("MYCORE", 1, 100.0, "test")
        self.assertEqual(self.kite.book, {})

    def test_kill_switches_never_sell_protected(self):
        self.bought("MYCORE"); self.algo_older("OTHER"); self.mine("MYCORE", 100)
        self.assertTrue(ex.exit_all("EXIT ALL")["ok"])
        self.assertTrue(all(p["symbol"] == "MYCORE" for p in store.positions()))
        self.assertEqual(self.sold(), [("OTHER", 10)])
        self.assertIn("MYCORE", [s["symbol"] for s in ex.preview("today")["skip"]])

    def test_test_run_never_trades_protected(self):
        df = rising()  # two identical stocks with a clean crossover
        cfg = json.loads(SETTINGS_TEMPLATE.read_text())
        traded = {}
        for prot in ([], ["MYCORE"]):
            cfg["protected_symbols"] = prot
            with mock.patch.object(backtest, "cap_classes", return_value={}), mock.patch.object(backtest, "DATA", self.tmp):
                res = backtest.run(cfg, {"MYCORE": df.copy(), "OTHER": df.copy()})
            traded[bool(prot)] = ({t["symbol"] for t in res["trades"]}, res["symbols_tested"])
        self.assertEqual(traded[False], ({"MYCORE", "OTHER"}, 2))  # unprotected, both trade
        self.assertEqual(traded[True], ({"OTHER"}, 1))             # protected, never traded


class YourOwnShares(Setup):
    def test_scan_never_sells_a_stock_only_you_hold(self):
        self.mine("MANUAL", 50); self.mine("TODAYBUY", 20, today=True)
        for price in (130.0, 200.0, 50.0):
            self.scan_sells(price)
        self.assertEqual(self.sold(), [])
        self.assertEqual(self.held(), {})  # never imported as an algo position

    def test_scan_sells_only_the_algos_shares_of_a_stock_you_also_hold(self):
        self.algo_older("SHARED", 10); self.mine("SHARED", 30)   # Kite shows 40
        self.scan_sells(130.0)                                    # above the target
        self.assertEqual(self.sold(), [("SHARED", 10)])
        self.assertEqual(self.kite.hold["SHARED"][0] + self.kite.day.get("SHARED", 0), 30)  # yours are left

    def test_exit_today_keeps_your_shares(self):
        self.bought("SHARED", 10); self.mine("SHARED", 20, today=True)  # both bought today: day shows 30
        self.mine("MANUAL", 15, today=True)
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        self.assertEqual(self.sold(), [("SHARED", 10)])
        self.assertEqual(self.kite.day, {"SHARED": 20, "MANUAL": 15})

    def test_exit_all_keeps_your_shares(self):
        self.algo_older("SHARED", 10); self.mine("SHARED", 30)
        self.bought("NEW", 5); self.mine("NEW", 7, today=True)
        self.mine("MANUAL", 50); self.mine("MANUALTODAY", 8, today=True)
        self.assertTrue(ex.exit_all("EXIT ALL")["ok"])
        self.assertEqual(self.sold(), [("NEW", 5), ("SHARED", 10)])
        self.assertEqual(self.held(), {})
        left = {s: self.kite.hold.get(s, (0, 0))[0] + self.kite.day.get(s, 0) for s in ("SHARED", "NEW", "MANUAL", "MANUALTODAY")}
        self.assertEqual(left, {"SHARED": 30, "NEW": 7, "MANUAL": 50, "MANUALTODAY": 8})

    def test_kill_switches_with_only_your_shares_sell_nothing(self):
        self.mine("MANUAL", 50); self.mine("MANUALTODAY", 8, today=True)
        for scope in ("today", "all"):
            p = ex.preview(scope)
            self.assertFalse(p["allowed"]); self.assertEqual(p["sell"], [])
        self.assertFalse(ex.exit_all("EXIT ALL")["ok"])
        self.assertEqual(self.sold(), [])


class ProtectedInYourPortfolio(Setup):
    """A protected stock you bought directly in Kite (not through the app): never sold, on any path."""

    def setUp(self):
        super().setUp()
        self.mine("MYCORE", 100)              # bought in Kite on earlier days
        self.mine("MYCORE", 20, today=True)   # and more bought in Kite today
        self.algo_older("OTHER")              # one ordinary algo position, so the sell paths have work to do

    def test_scan_never_sells_it_at_target_high_or_stop(self):
        for price in (130.0, 200.0, 50.0):    # above target, above 52-week high, below stop-loss
            self.scan_sells(price)
            self.assertNotIn("MYCORE", [o["tradingsymbol"] for o in self.kite.sells()])
        self.assertIn("OTHER", [o["tradingsymbol"] for o in self.kite.sells()])  # the scan did sell something

    def test_scan_never_sells_it_even_if_the_protected_list_is_emptied(self):
        # The app never adopted it as a position, so it can't sell it even without the protected list.
        self.scan_sells(200.0, protected=frozenset())
        self.assertNotIn("MYCORE", [o["tradingsymbol"] for o in self.kite.sells()])

    def test_kill_switches_never_list_or_sell_it(self):
        for scope in ("today", "all"):
            self.assertNotIn("MYCORE", [x["symbol"] for x in ex.preview(scope)["sell"]])
        self.assertTrue(ex.exit_today("EXIT")["ok"])          # top button: sells the algo's OTHER
        self.assertFalse(ex.exit_all("EXIT ALL")["ok"])       # then nothing is left to sell
        self.assertEqual(self.sold(), [("OTHER", 10)])
        self.assertEqual(self.kite.hold["MYCORE"][0] + self.kite.day["MYCORE"], 120)  # all 120 still yours

    def test_never_becomes_an_algo_position(self):
        self.scan_sells(130.0)
        ex.exit_all("EXIT ALL")
        self.assertNotIn("MYCORE", self.held())
        with store.conn() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM orders WHERE symbol='MYCORE'").fetchone()[0], 0)

    def test_never_bought_on_a_crossover(self):
        # MYCORE has a fresh crossover: unprotected it is a buy candidate, protected it is skipped.
        cfg = json.loads(SETTINGS_TEMPLATE.read_text())
        cfg["verification"]["max_crossover_age_sessions"] = 400  # count any crossover in this short history
        hist = {"MYCORE": rising()}
        self.kite.prices["MYCORE"] = float(hist["MYCORE"]["close"].iloc[-1])
        found = {}
        for prot in (set(), {"MYCORE"}):
            candidates, _ = runner._find_signals(cfg, KiteData(self.kite), hist, ["MYCORE"], prot, set())
            found[bool(prot)] = candidates
        self.assertEqual(found, {False: ["MYCORE"], True: []})


if __name__ == "__main__":
    unittest.main()

"""The 52-week high is a sell level only every 90 minutes (adjustable, or off); the profit target always sells."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import pandas as pd

from engine import backtest, runner, settings_editor as se
from engine.broker import KiteBroker
from engine.config import SETTINGS_TEMPLATE
from engine.data import KiteData
from engine.market_hours import IST
from engine.strategy import high_52w_minutes, should_exit
from test_exit_today import Base

POS = {"symbol": "X", "avg_price": 100.0, "cap_class": "large"}  # target +4.98%


def cfg_with(minutes="missing"):
    cfg = json.loads(SETTINGS_TEMPLATE.read_text())
    cfg["exit"]["high_52w_check_minutes"] = minutes
    if minutes == "missing":  # a settings file from before v1.18.0
        cfg["exit"].pop("high_52w_check_minutes")
    return cfg


def at(hhmm, day=22):
    return datetime(2026, 12, day, int(hhmm[:2]), int(hhmm[3:]), tzinfo=IST)


class Rule(unittest.TestCase):
    def test_minutes_default_off_and_custom(self):
        self.assertEqual([high_52w_minutes(cfg_with(v)) for v in ("missing", None, 0, 45)], [90, None, None, 45])
        self.assertEqual(high_52w_minutes({}), 90)

    def test_the_high_sells_only_during_a_check(self):
        self.assertIsNone(should_exit(POS, 103.0, 102.0, cfg_with()))
        self.assertTrue(should_exit(POS, 102.0, 102.0, cfg_with(), check_52w=True).startswith("52W_HIGH"))
        self.assertIsNone(should_exit(POS, 101.9, 102.0, cfg_with(), check_52w=True))

    def test_the_target_comes_first_and_never_waits(self):
        for check in (False, True):
            self.assertTrue(should_exit(POS, 104.98, 102.0, cfg_with(), check).startswith("TARGET LARGECAP +4.98%"))


class Scan(Base):
    """Real scans' sell step on a simulated Kite, with a set clock. AAA's 52-week high is 101; its target is 110."""
    def setUp(self):
        super().setUp()
        self.cfg.update(exit={"profit_target_pct": {"large": 10, "mid": 10, "small": 10}},
                        strategy={"high_lookback_days": 252},
                        execution={"limit_buffer_pct": 0.5, "max_orders_per_day": 50})
        self.broker = KiteBroker(self.kite, KiteData(self.kite), self.cfg)
        self.src = self.broker.data

    def scan(self, hhmm, price, day=22, broker="live", **prices):
        self.kite.prices.update(AAA=price, **prices)
        flat = pd.DataFrame({"high": [101.0] * 5})
        with mock.patch.object(runner, "now_ist", lambda: at(hhmm, day)):
            runner._sell_check(self.cfg, self.src, self.broker if broker else None,
                               {s: flat for s in self.held()}, {}, {"MYCORE"})
        return "AAA" in self.held()

    def test_waits_for_the_check_time(self):
        self.bought("AAA")
        self.assertTrue(all(self.scan(t, 103.0) for t in ("09:15", "10:00", "10:40")))
        self.assertFalse(self.scan("10:45", 103.0))

    def test_a_high_that_faded_before_the_check_is_kept(self):
        self.bought("AAA")
        self.assertTrue(self.scan("10:40", 103.0) and self.scan("10:45", 100.0) and self.scan("10:50", 103.0)
                        and self.scan("12:10", 103.0))
        self.assertFalse(self.scan("12:15", 103.0))

    def test_the_target_sells_between_checks(self):
        self.bought("AAA")
        self.assertFalse(self.scan("09:50", 110.5))

    def test_a_late_or_missed_check_runs_once_at_the_next_scan(self):
        self.bought("AAA")
        self.assertTrue(self.scan("12:50", 100.0))   # first scan of the day, after a restart: does the 12:15 check
        self.assertTrue(self.scan("12:55", 103.0))   # already done
        self.assertFalse(self.scan("13:45", 103.0))

    def test_starts_afresh_each_day(self):
        self.bought("AAA")
        self.assertTrue(self.scan("10:45", 100.0) and self.scan("09:15", 103.0, day=23))
        self.assertFalse(self.scan("10:45", 103.0, day=23))

    def test_while_paused_the_check_waits(self):
        self.bought("AAA")
        self.assertTrue(self.scan("10:45", 103.0, broker=None))
        self.assertFalse(self.scan("11:00", 103.0))

    def test_failed_sell_is_retried_at_the_next_scan_for_that_stock_only(self):
        self.bought("AAA"); self.bought("BBB")
        self.kite.script["AAA"] = ["none", "fill"]
        self.assertTrue(self.scan("10:45", 103.0, BBB=100.0))
        self.assertFalse(self.scan("10:50", 103.0, BBB=103.0))
        self.assertIn("BBB", self.held())

    def test_failed_sell_is_not_retried_below_the_high_or_the_next_day(self):
        self.bought("AAA"); self.kite.script["AAA"] = ["none", "none", "fill"]
        self.assertTrue(self.scan("10:45", 103.0) and self.scan("10:50", 100.0) and self.scan("10:55", 103.0))
        self.assertTrue(self.scan("12:15", 103.0) and self.scan("09:20", 103.0, day=23))
        self.assertEqual(len(self.kite.sells()), 2)

    def test_order_cap_and_protected_and_off(self):
        self.bought("AAA"); self.bought("MYCORE")
        self.cfg["execution"]["max_orders_per_day"] = 2
        self.assertTrue(self.scan("10:45", 103.0, MYCORE=500.0))
        self.cfg["execution"]["max_orders_per_day"] = 50
        self.cfg["exit"]["high_52w_check_minutes"] = None
        self.assertTrue(all(self.scan(t, 103.0) for t in ("10:50", "12:15", "15:15")))
        self.assertEqual(self.kite.sells(), [])

    def test_changing_the_interval_applies_the_same_day(self):
        self.bought("AAA")
        self.assertTrue(self.scan("10:45", 100.0) and self.scan("10:50", 103.0))
        self.cfg["exit"]["high_52w_check_minutes"] = 30
        self.assertFalse(self.scan("10:55", 103.0))


class TestRun(unittest.TestCase):
    def sell(self, minutes, closes, highs):
        idx = pd.bdate_range("2026-01-05", periods=2 + len(closes))
        df = pd.DataFrame({"open": 100.0, "high": [101.0, 101.0] + highs, "low": 99.0, "close": [100.0, 100.0] + closes,
                           "volume": 1e6}, index=idx)
        book = {"cash": 0.0, "trades": [], "exits_by": {"target": 0, "52w_high": 0},
                "pos": {"X": {"qty": 1, "px": 100.0, "date": "2026-01-05", "buy_ch": 0.0, "cap": "large", "target": 104.98}}}
        for day in idx[2:]:
            if book["pos"]:
                backtest._sell_at_exits(cfg_with(minutes), {"X": df}, book, day)
        return [(t["exit_reason"], t["exit_px"]) for t in book["trades"]]

    def test_52w_high_needs_the_close_and_the_target_only_a_touch(self):
        self.assertEqual(self.sell(90, [102.5], [103.0]), [("52w_high", 102.5)])
        self.assertEqual(self.sell(90, [100.5], [103.0]), [])                  # touched, then fell back
        self.assertEqual(self.sell(90, [102.5], [106.0]), [("target", 104.98)])
        self.assertEqual(self.sell(None, [102.5, 104.0], [103.0, 106.0]), [("target", 104.98)])

    def test_52w_exits_are_listed_only_when_on(self):
        idx = pd.bdate_range("2025-01-01", periods=300)
        df = pd.DataFrame({"open": 100, "high": 101, "low": 99, "close": 100, "volume": 1e6}, index=idx)
        with mock.patch.object(backtest, "cap_classes", return_value={}), \
                mock.patch.object(backtest, "DATA", Path(tempfile.mkdtemp())):
            self.assertEqual(set(backtest.run(cfg_with(None), {"X": df})["exits_by"]), {"target"})
            self.assertEqual(set(backtest.run(cfg_with(), {"X": df})["exits_by"]), {"target", "52w_high"})


class Settings(unittest.TestCase):
    def check(self, change, saved="missing"):
        cfg = cfg_with(saved)
        path = Path(tempfile.mkdtemp()) / "settings.json"
        path.write_text(json.dumps(cfg))
        with mock.patch.object(se, "load_config", return_value=cfg), mock.patch.object(se, "settings_path", return_value=path), \
                mock.patch.object(se, "_account", return_value={"capital": None, "cash": None, "invested": 0, "held": []}):
            values = se.current()["values"]
            values.update(change)
            return se.check({k: v for k, v in values.items() if v != "missing"})

    def test_change_switch_off_and_limits(self):
        r = self.check({"high_52w_check_minutes": 45})
        self.assertEqual([(c["key"]) for c in r["changes"]], ["high_52w_check_minutes"])
        self.assertIn("Every 45 minutes", " ".join(r["warnings"]))
        self.assertIsNone(self.check({"high_52w_check_minutes": None})["values"]["high_52w_check_minutes"])
        for bad in (4, 361, 7.5, "abc"):
            self.assertFalse(self.check({"high_52w_check_minutes": bad})["ok"], bad)

    def test_nothing_changes_for_older_files_or_older_pages(self):
        self.assertEqual(self.check({})["changes"], [])
        r = self.check({"high_52w_check_minutes": "missing"}, saved=None)
        self.assertEqual((r["changes"], r["values"]["high_52w_check_minutes"]), ([], None))

    def test_blank_target_warns_what_still_sells(self):
        self.assertIn("held until you sell them yourself", " ".join(self.check({"target_small": None}, saved=None)["warnings"]))
        self.assertIn("only at the 52-week high", " ".join(self.check({"target_small": None})["warnings"]))


del Base
if __name__ == "__main__":
    unittest.main()

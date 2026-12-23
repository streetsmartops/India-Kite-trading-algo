"""The optional stop-loss: the live sell check, the test run, and the Settings tab's checks."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from engine import backtest
from engine.config import SETTINGS_TEMPLATE
from engine.strategy import should_exit, stop_loss_pct


def cfg_with(**execution):
    cfg = json.loads(SETTINGS_TEMPLATE.read_text())
    cfg["execution"].update(execution)
    return cfg


POS = {"symbol": "X", "avg_price": 100.0, "cap_class": "large"}


class LiveRule(unittest.TestCase):
    def test_off_by_default(self):
        self.assertIsNone(stop_loss_pct(cfg_with()))
        self.assertIsNone(should_exit(POS, 50.0, 200.0, cfg_with()))

    def test_sells_at_the_level(self):
        cfg = cfg_with(stop_loss_pct=4.5)
        self.assertIsNone(should_exit(POS, 95.6, 200.0, cfg))
        self.assertEqual(should_exit(POS, 95.5, 200.0, cfg), "STOP_LOSS 4.5%: 95.50")

    def test_targets_still_come_first(self):
        self.assertTrue(should_exit(POS, 105.0, 200.0, cfg_with(stop_loss_pct=4.5)).startswith("TARGET"))


def history(opens, lows, highs, closes, start="2026-01-05"):
    idx = pd.bdate_range(start, periods=len(opens))
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes, "volume": 1e6}, index=idx)


class TestRun(unittest.TestCase):
    def book_with(self, df):
        return {"cash": 0.0, "trades": [], "exits_by": {"52w_high": 0, "target": 0, "stop_loss": 0},
                "pos": {"X": {"qty": 10, "px": 100.0, "date": str(df.index[0].date()), "buy_ch": 0.0,
                              "cap": "large", "target": None}}}

    def run_days(self, cfg, df):
        book = self.book_with(df)
        for day in df.index[1:]:
            backtest._sell_at_exits(cfg, {"X": df}, book, day)
        return book

    def test_filled_at_the_stop(self):
        df = history([100, 99, 98], [99, 96, 94], [101, 100, 99], [99, 97, 95])
        t = self.run_days(cfg_with(stop_loss_pct=5), df)["trades"][0]
        self.assertEqual((t["exit_reason"], t["exit"], t["exit_px"]), ("stop_loss", str(df.index[2].date()), 95.0))

    def test_gap_down_filled_at_the_open(self):
        df = history([100, 99, 90], [99, 96, 88], [101, 100, 91], [99, 97, 89])
        self.assertEqual(self.run_days(cfg_with(stop_loss_pct=5), df)["trades"][0]["exit_px"], 90.0)

    def test_no_stop_when_off(self):
        df = history([100, 60], [99, 50], [101, 61], [99, 55])
        self.assertEqual(self.run_days(cfg_with(), df)["trades"], [])

    def test_exit_counts_and_params(self):
        df = history([100] * 300, [99] * 300, [101] * 300, [100] * 300, start="2025-01-01")
        with mock.patch.object(backtest, "cap_classes", return_value={}), \
                mock.patch.object(backtest, "DATA", Path(tempfile.mkdtemp())):  # don't touch data/backtest.json
            off = backtest.run(cfg_with(), {"X": df})
            on = backtest.run(cfg_with(stop_loss_pct=5), {"X": df})
        self.assertEqual(set(off["exits_by"]), {"target", "52w_high"})  # no stop-loss when off
        self.assertEqual(set(on["exits_by"]), {"target", "52w_high", "stop_loss"})
        self.assertEqual((off["params"]["stop_loss_pct"], on["params"]["stop_loss_pct"]), (None, 5.0))


class Settings(unittest.TestCase):
    def check(self, change, mode="paper", **saved):
        from engine import settings_editor as se
        cfg = json.loads(SETTINGS_TEMPLATE.read_text())
        cfg["mode"] = mode
        for k, v in saved.items():
            se._set(cfg, se.FIELDS[k][0], v)
        vals = {k: se._get(cfg, p) for k, (p, _) in se.FIELDS.items()}
        cur = {"values": vals, "file_values": dict(vals), "mode": mode, "per_position_pct": cfg["per_position_pct"],
               "min_history_days": 260, "account": {"capital": None, "cash": None, "invested": 0, "held": []}}
        with mock.patch.object(se, "current", return_value=cur), mock.patch.object(se, "_known_symbols", return_value=set()):
            return se.check({**vals, **change}) if change is not None else se.check({k: v for k, v in vals.items() if k != "stop_loss_pct"})

    def test_no_stop_loss_is_the_default(self):
        r = self.check({})
        self.assertTrue(r["ok"], r["errors"])
        self.assertIsNone(r["values"]["stop_loss_pct"])
        self.assertEqual(r["changes"], [])

    def test_set_then_switch_off(self):
        r = self.check({"stop_loss_pct": 8})
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual([(c["key"], c["to"]) for c in r["changes"]], [("stop_loss_pct", 8)])
        self.assertTrue(any("applies at the next scan" in w for w in r["warnings"]))
        r = self.check({"stop_loss_pct": None}, stop_loss_pct=8)
        self.assertTrue(r["ok"], r["errors"])
        self.assertTrue(any(w.startswith("No stop-loss") for w in r["warnings"]))

    def test_limits(self):
        for bad in (0.2, 95, "x"):
            self.assertFalse(self.check({"stop_loss_pct": bad})["ok"], bad)
        self.assertTrue(self.check({"stop_loss_pct": 4.5})["ok"])

    def test_live_needs_confirmation_to_turn_on_not_off(self):
        on = self.check({"stop_loss_pct": 8}, mode="live")
        self.assertTrue(any("real sell order" in c for c in on["confirm"]))
        off = self.check({"stop_loss_pct": None}, mode="live", stop_loss_pct=8)
        self.assertFalse(any("real sell order" in c for c in off["confirm"]))

    def test_request_without_the_field_keeps_the_saved_stop(self):
        r = self.check(None, stop_loss_pct=8)  # e.g. a dashboard page opened before this version
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual((r["values"]["stop_loss_pct"], r["changes"]), (8, []))

    def test_older_file_without_the_setting(self):
        from engine import settings_editor as se
        cfg = json.loads(SETTINGS_TEMPLATE.read_text())
        del cfg["execution"]["stop_loss_pct"]
        self.assertIsNone(se._get(cfg, ("execution", "stop_loss_pct")))


if __name__ == "__main__":
    unittest.main()

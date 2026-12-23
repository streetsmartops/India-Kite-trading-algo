"""Offline tests for the price check between scans, on a simulated Kite."""
import time
import unittest
from unittest import mock

from engine import broker, store, watch
from engine.broker import KiteBroker
from engine.data import KiteData, YahooData
from test_exit_today import Base


class WatchBase(Base):
    def setUp(self):
        super().setUp()
        self.cfg.update(exit={"profit_target_pct": {"large": 5, "mid": 10, "small": 20}},
                        execution={"limit_buffer_pct": 0.5, "max_orders_per_day": 50, "watch_seconds": 3})
        self.src = KiteData(self.kite)
        self.broker = KiteBroker(self.kite, self.src, self.cfg)
        self.w = watch.Watcher()
        self.enter(mock.patch.object(watch, "KILL_SWITCH", self.kill))
        self.enter(mock.patch.object(watch, "is_market_open", lambda: True))
        self.enter(mock.patch.object(watch, "get_source", lambda cfg: self.src))
        self.enter(mock.patch.object(watch, "live_enabled", lambda cfg: True))

    def bought(self, sym, cap="large", **kw):
        super().bought(sym, **kw)
        with store.conn() as c:
            c.execute("UPDATE positions SET cap_class=?, high_52w=101 WHERE symbol=?", (cap, sym))

    def check(self):
        self.w.check(self.cfg, self.src, self.broker)

    def logs(self):
        with store.conn() as c:
            return " | ".join(r["msg"] for r in c.execute("SELECT msg FROM events ORDER BY id"))


class Check(WatchBase):
    def test_sells_only_what_reached_its_own_target(self):
        for s, cap in (("BIG", "large"), ("MID", "mid"), ("SML", "small")):
            self.bought(s, cap); self.kite.prices[s] = 106.0
        self.check()
        self.assertEqual(self.held(), {"MID": 10, "SML": 10})
        self.assertIn("TARGET LARGECAP", self.logs())

    def test_52_week_high_and_stop_loss_do_not_sell_here(self):
        self.cfg["execution"]["stop_loss_pct"] = 5
        self.bought("AAA"); self.bought("BBB")
        self.kite.prices.update(AAA=102.0, BBB=80.0)  # above the 52-week high of 101; far below the stop
        self.check()
        self.assertEqual(self.kite.sells(), [])

    def test_never_sells_protected_or_while_paused_or_over_the_cap(self):
        self.bought("MYCORE"); self.bought("AAA"); self.kite.prices.update(MYCORE=200.0, AAA=200.0)
        self.kill.touch(); self.check()
        self.kill.unlink(); self.cfg["execution"]["max_orders_per_day"] = 2; self.check()
        self.assertEqual(self.kite.sells(), [])
        self.cfg["execution"]["max_orders_per_day"] = 3; self.check()
        self.assertEqual(self.held(), {"MYCORE": 10})

    def test_refused_sell_is_not_repeated_for_five_minutes(self):
        self.bought("AAA"); self.kite.prices["AAA"] = 106.0
        self.kite.script["AAA"] = ["refuse", "fill"]
        self.check(); self.check(); self.check()
        self.assertEqual((self.kite.sells(), self.held()), ([], {"AAA": 10}))
        now = time.monotonic()
        with mock.patch.object(watch.time, "monotonic", lambda: now + watch.RETRY_SECONDS + 1):
            self.check()
        self.assertEqual(self.held(), {})

    def test_a_sell_that_found_no_buyer_may_try_again(self):
        self.bought("AAA"); self.kite.prices["AAA"] = 106.0; self.kite.script["AAA"] = ["none", "fill"]
        self.check(); self.check()
        self.assertEqual((len(self.kite.sells()), len(self.kite.cancelled), self.held()), (2, 1, {}))


class Wait(WatchBase):
    """wait() with a simulated clock: time moves only when the code sleeps."""
    def setUp(self):
        super().setUp()
        self.now, self.on_tick = 0.0, lambda t: None
        clock = mock.Mock()
        clock.monotonic = lambda: self.now
        clock.sleep = self.sleep
        self.enter(mock.patch.object(watch, "time", clock))

    def sleep(self, s):
        self.now += s
        self.on_tick(self.now)

    def spike(self, start, stop):
        self.on_tick = lambda t: self.kite.prices.update(AAA=106.0 if start <= t < stop else 100.0)

    def test_catches_a_spike_between_scans_and_logs_it(self):
        self.bought("AAA"); self.spike(60, 70)
        self.w.wait(self.cfg, 300)
        self.assertEqual((self.held(), self.now), ({}, 300))
        self.assertIn("5-minute scan alone would have missed", self.logs())

    def test_says_when_the_scan_would_have_sold_it_too(self):
        self.bought("AAA"); self.spike(60, 999)
        self.w.wait(self.cfg, 300)
        self.assertIn("would have sold it too", self.logs())

    def test_kite_down_never_stops_the_day(self):
        self.bought("AAA")
        with mock.patch.object(self.src, "ltp", side_effect=ConnectionError("down")) as ltp:
            self.w.wait(self.cfg, 300)
        self.assertEqual((ltp.call_count, self.now), (3, 300))
        self.assertIn("next scan carries on", self.logs())

    def test_off_or_without_kite_it_only_waits(self):
        self.bought("AAA"); self.kite.prices["AAA"] = 200.0
        self.cfg["execution"]["watch_seconds"] = 0
        self.w.wait(self.cfg, 300)
        self.cfg["execution"]["watch_seconds"] = 10
        with mock.patch.object(watch, "get_source", lambda cfg: mock.Mock(spec=YahooData)):
            self.w.wait(self.cfg, 300)
        with mock.patch.object(watch, "live_enabled", lambda cfg: False):
            self.w.wait(self.cfg, 300)
        self.assertEqual((self.kite.sells(), self.now), ([], 900))

    def test_paper_mode_sends_nothing_to_kite(self):
        self.cfg["mode"] = "paper"
        self.bought("AAA", mode="paper"); self.kite.prices["AAA"] = 106.0
        self.w.wait(self.cfg, 300)
        self.assertEqual((self.held(), self.kite.sells()), ({}, []))


class Interval(unittest.TestCase):
    def test_default_off_and_minimum(self):
        self.assertEqual([watch.watch_seconds({"execution": e}) for e in ({}, {"watch_seconds": 0}, {"watch_seconds": 1})], [10, 0, 3])


del Base, WatchBase
if __name__ == "__main__":
    unittest.main()

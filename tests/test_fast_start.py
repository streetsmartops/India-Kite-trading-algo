"""Offline tests for the morning price-history download, on a simulated slow Kite: progress is kept, a timeout is
retried, and the stocks held are still checked while it runs."""
import pickle
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

import pandas as pd
from kiteconnect import exceptions as kx

from engine import data, runner, store, watch
from engine.market_hours import IST
from test_watch import WatchBase

SYMS = [f"S{i:03}" for i in range(60)] + ["AAA"]


class Download(WatchBase):
    def setUp(self):
        super().setUp()
        self.asked, self.fail, self.on_ask = [], {}, lambda sym: None
        self.kite.instruments = lambda _: [{"tradingsymbol": s, "segment": "NSE", "instrument_type": "EQ",
                                            "instrument_token": s, "tick_size": 0.05} for s in SYMS]
        self.kite.historical_data = self.candles
        self.cache = self.tmp / "cache"
        for name, val in (("CACHE", self.cache), ("HISTORY_GAP", 0), ("HISTORY_RETRIES", (0, 0, 0))):
            self.enter(mock.patch.object(data, name, val))

    def candles(self, sym, *_):
        self.asked.append(sym)
        self.on_ask(sym)
        if self.fail.get(sym):
            raise self.fail[sym].pop(0)
        return [{"date": pd.Timestamp("2026-12-01"), "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]

    def load(self, **kw):
        return data.daily_history(self.src, SYMS, **kw)

    def saved(self):
        files = list(self.cache.glob("*.pkl"))
        self.assertLessEqual(len(files), 1)
        return set(pickle.loads(files[0].read_bytes())) if files else set()


class Progress(Download):
    def test_downloads_each_stock_once_then_uses_the_saved_file(self):
        self.assertEqual(set(self.load()), set(SYMS))
        self.assertEqual(sorted(self.asked), sorted(SYMS))
        self.load()
        self.assertEqual(len(self.asked), len(SYMS))

    def test_a_timeout_is_asked_again(self):
        self.fail["S007"] = [ConnectionError("Read timed out")] * 3
        self.assertEqual(set(self.load()), set(SYMS))
        self.assertEqual(self.asked.count("S007"), 4)

    def test_the_stock_list_is_asked_again_too(self):
        real, left = self.kite.instruments, [ConnectionError("Read timed out")]
        def flaky(x):
            if left:
                raise left.pop()
            return real(x)
        self.kite.instruments = flaky
        self.assertEqual(set(self.load()), set(SYMS))

    def test_an_expired_login_is_not_repeated(self):
        for s in SYMS:
            self.fail[s] = [kx.TokenException("Incorrect access_token")] * 9
        with self.assertRaises(kx.TokenException):
            self.load()
        self.assertEqual(len(self.asked), 1)

    def test_after_an_error_only_the_rest_is_downloaded(self):
        def down(sym):
            if len(self.asked) > 55:
                raise ConnectionError("down")
        self.on_ask = down
        with self.assertRaises(ConnectionError):
            self.load()
        self.assertEqual(len(self.saved()), 50)
        self.asked.clear(); self.on_ask = lambda sym: None
        self.assertEqual(set(self.load()), set(SYMS))
        self.assertEqual(len(self.asked), len(SYMS) - 50)

    def test_two_scans_at_once_keep_each_others_stocks(self):
        gate = threading.Barrier(2, timeout=10)
        def first_together(sym):
            if len(self.asked) <= 2:
                gate.wait()
        self.on_ask = first_together
        out, errors = [], []
        def run():
            try:
                out.append(set(self.load()))
            except Exception as e:
                errors.append(e)
        ts = [threading.Thread(target=run) for _ in range(2)]
        [t.start() for t in ts]; [t.join(20) for t in ts]
        self.assertEqual((errors, out, self.saved()), ([], [set(SYMS)] * 2, set(SYMS)))

    def test_yesterdays_file_is_removed(self):
        self.cache.mkdir(); (self.cache / "hist_kite_2y_2020-01-01.pkl").write_bytes(b"old")
        self.load()
        self.assertEqual(self.saved(), set(SYMS))


class Holdings(Download):
    """The clock moves 1 second per stock downloaded."""
    def setUp(self):
        super().setUp()
        self.now = 0.0
        clock = mock.Mock(); clock.monotonic = lambda: self.now
        self.enter(mock.patch.object(watch, "time", clock))
        self.cfg["execution"]["watch_seconds"] = 10

    def run_download(self, prices=lambda n: 100.0):
        def step(sym):
            self.now += 1
            self.kite.prices["AAA"] = prices(self.now)
        self.on_ask = step
        return self.load(between=self.w.during_download(self.cfg))

    def test_a_spike_during_the_download_is_sold(self):
        self.bought("AAA")
        self.assertEqual(set(self.run_download(lambda t: 106.0 if 20 <= t < 32 else 100.0)), set(SYMS))
        self.assertEqual((self.held(), len(self.kite.sells())), ({}, 1))

    def test_checked_every_ten_seconds(self):
        self.bought("AAA")
        with mock.patch.object(self.w, "check") as check:
            self.run_download()
        self.assertEqual(check.call_count, 7)  # 61 stocks, 1 second each

    def test_paused_protected_and_market_closed_sell_nothing(self):
        self.bought("MYCORE"); self.kite.prices["MYCORE"] = 500.0
        self.run_download()
        self.bought("AAA"); self.kill.touch()
        for f in self.cache.glob("*.pkl"): f.unlink()
        self.run_download(lambda t: 200.0)
        self.kill.unlink()
        for f in self.cache.glob("*.pkl"): f.unlink()
        with mock.patch.object(watch, "is_market_open", lambda: False):
            self.run_download(lambda t: 200.0)
        self.assertEqual((self.held(), self.kite.sells()), ({"MYCORE": 10, "AAA": 10}, []))

    def test_a_failed_price_check_does_not_stop_the_download(self):
        self.bought("AAA")
        with mock.patch.object(self.src, "ltp", side_effect=ConnectionError("down")):
            self.assertEqual(set(self.run_download()), set(SYMS))
        self.assertEqual(self.logs().count("Price check during the download failed"), 1)

    def test_nothing_to_check(self):
        self.assertIsNone(self.w.during_download(self.cfg))
        self.bought("AAA")
        with mock.patch.object(watch, "live_enabled", lambda cfg: False):
            self.assertIsNone(self.w.during_download(self.cfg))


class WholeScan(Download):
    def scan(self, paused=False):
        self.bought("AAA")
        self.cfg["universe"] = {"indices": ["X"], "refresh_days": 7}
        if paused:
            self.kill.touch()
        spy = mock.Mock(wraps=self.w.during_download)
        self.w.during_download = spy
        stop = RuntimeError("far enough")
        with mock.patch.object(runner, "get_source", lambda cfg: self.src), \
             mock.patch.object(runner, "_pick_broker", lambda cfg, src: self.broker), \
             mock.patch.object(runner, "KILL_SWITCH", self.kill), \
             mock.patch.object(runner, "protected_symbols", lambda cfg: {"MYCORE"}), \
             mock.patch.object(runner, "build_universe", lambda *a, **k: {"symbols": [{"symbol": s} for s in SYMS], "sources": {}}), \
             mock.patch.object(runner, "cap_classes", side_effect=stop), self.assertRaises(RuntimeError):
            runner.cycle(self.cfg, watcher=self.w)
        return spy

    def test_the_scan_checks_holdings_while_it_downloads(self):
        self.on_ask = lambda sym: self.kite.prices.update(AAA=106.0)
        self.assertEqual(self.scan().call_count, 1)
        self.assertEqual((self.held(), self.saved()), ({}, set(SYMS)))

    def test_not_while_paused(self):
        self.on_ask = lambda sym: self.kite.prices.update(AAA=106.0)
        self.assertEqual(self.scan(paused=True).call_count, 0)
        self.assertEqual(self.held(), {"AAA": 10})


class BeforeOpen(Download):
    OPEN = datetime(2026, 12, 28, 9, 15, tzinfo=IST)

    def setUp(self):
        super().setUp()
        self.clock = self.OPEN - timedelta(minutes=5)
        fake = mock.Mock(); fake.sleep = self.sleep
        for name, val in (("time", fake), ("now_ist", lambda: self.clock), ("load_config", lambda: self.cfg),
                          ("get_source", lambda cfg: self.src), ("protected_symbols", lambda cfg: {"MYCORE"}),
                          ("build_universe", lambda *a, **k: {"symbols": [{"symbol": s} for s in SYMS], "sources": {}})):
            self.enter(mock.patch.object(runner, name, val))
        self.cfg["universe"] = {"indices": ["X"], "refresh_days": 7}

    def sleep(self, s):
        self.clock += timedelta(seconds=s)

    def test_downloads_before_the_open_and_starts_exactly_then(self):
        runner._prepare(self.OPEN)
        self.assertEqual((self.saved(), self.clock), (set(SYMS), self.OPEN))
        self.assertIn("Ready for the open: price history of 61 stocks", self.logs())

    def test_waits_for_a_late_login(self):
        login = self.OPEN - timedelta(minutes=2)
        with mock.patch.object(runner, "get_source", lambda cfg: self.src if self.clock >= login else data.YahooData.__new__(data.YahooData)):
            runner._prepare(self.OPEN)
        self.assertEqual((self.saved(), self.clock), (set(SYMS), self.OPEN))

    def test_a_slow_download_never_delays_the_open(self):
        self.on_ask = lambda sym: self.sleep(10)
        runner._prepare(self.OPEN)
        self.assertLess(abs((self.clock - self.OPEN).total_seconds()), 11)
        self.assertEqual(len(self.saved()), 25)

    def test_errors_never_stop_the_day(self):
        with mock.patch.object(runner, "get_source", side_effect=RuntimeError("no login")):
            runner._prepare(self.OPEN)
        self.assertEqual(self.clock, self.OPEN)
        self.assertEqual(self.logs().count("Preparing for the open: no login"), 1)


del WatchBase, Download
if __name__ == "__main__":
    unittest.main()

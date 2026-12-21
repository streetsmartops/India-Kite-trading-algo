"""Offline tests for "Exit today's trades". A simulated Kite is used: no network, no real orders, and
a temporary folder instead of data/.   Run:  .venv/bin/python -W ignore -m unittest discover -s tests"""
import contextlib
import io
import os
import tempfile
import threading
import time
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from kiteconnect import exceptions as kx

from engine import broker, config, exit_today as ex, lock, runner, store
from engine.data import KiteData
from engine.market_hours import now_ist


class FakeKite:
    VARIETY_REGULAR, EXCHANGE_NSE, PRODUCT_CNC, ORDER_TYPE_LIMIT, VALIDITY_DAY = "regular", "NSE", "CNC", "LIMIT", "DAY"

    def __init__(self, day):
        self.day, self.book, self.prices = day, {}, {}
        self.low = {}         # symbol -> lower circuit limit; orders under it are rejected
        self.quote_fails = False
        self.hold = {}        # your Kite holdings: symbol -> (settled quantity, T1 quantity)
        self.script = {}      # symbol -> list of behaviours, one per order; the default is "fill"
        self.cancelled = []
        self.hook = None

    def place_order(self, **o):
        if self.hook:
            self.hook(o)
        sym, side, qty = o["tradingsymbol"], o["transaction_type"], o["quantity"]
        todo = self.script.get(sym) or ["fill"]
        what = todo.pop(0) if sym in self.script and todo else "fill"
        if what == "refuse":
            raise kx.InputException("not allowed")
        if what == "lost":
            raise ConnectionError("timeout")
        if side == "SELL" and o["price"] < self.low.get(sym, 0):
            what = "reject"
        oid = f"o{len(self.book) + 1}"
        fill = {"fill": qty, "timeout_but_filled": qty, "none": 0, "late": 0, "stuck": 0, "reject": 0}.get(what)
        if fill is None:
            fill = int(what)  # partial
        st = "COMPLETE" if fill == qty else "REJECTED" if what == "reject" else "OPEN"
        self.book[oid] = {"order_id": oid, "tradingsymbol": sym, "transaction_type": side, "quantity": qty, "price": o["price"],
                          "filled_quantity": fill, "average_price": o["price"], "status": st, "tag": o["tag"],
                          "status_message": "T2T stock" if what == "reject" else None, "what": what}
        self.day[sym] = self.day.get(sym, 0) + (fill if side == "BUY" else -fill)
        if what == "timeout_but_filled":
            raise ConnectionError("read timed out")
        return oid

    def cancel_order(self, variety, oid):
        o = self.book[oid]
        self.cancelled.append(oid)
        if o["what"] == "stuck":
            raise ConnectionError("no answer")
        if o["what"] == "late":  # filled just before the cancel arrived
            o.update(status="COMPLETE", filled_quantity=o["quantity"])
            self.day[o["tradingsymbol"]] -= o["quantity"]
        elif o["status"] == "OPEN":
            o["status"] = "CANCELLED"

    def orders(self):
        return [dict(o) for o in self.book.values()]

    def order_history(self, oid):
        return [dict(self.book[oid])]

    def positions(self):
        return {"day": [{"exchange": "NSE", "product": "CNC", "tradingsymbol": s, "quantity": q} for s, q in self.day.items()]}

    def holdings(self):
        return [{"exchange": "NSE", "tradingsymbol": s, "quantity": q, "t1_quantity": t1} for s, (q, t1) in self.hold.items()]

    def ltp(self, keys):
        return {k: {"last_price": self.prices.get(k[4:], 100.0)} for k in keys}

    def quote(self, keys):
        if self.quote_fails:
            raise ConnectionError("timeout")
        return {k: {"last_price": v["last_price"], "lower_circuit_limit": self.low.get(k[4:], 0)}
                for k, v in self.ltp(keys).items()}

    def instruments(self, _):
        return []

    def sells(self, sym=None):
        return [o for o in self.book.values() if o["transaction_type"] == "SELL" and sym in (None, o["tradingsymbol"])]


class Base(unittest.TestCase):
    mode = "live"

    def setUp(self):
        self.tmp = Path(self.enter(tempfile.TemporaryDirectory()))
        self.cfg = {"mode": self.mode, "protected_symbols": ["MYCORE"], "starting_capital": 100000,
                    "execution": {"limit_buffer_pct": 0.5}}
        self.kite = FakeKite({})
        kill = self.tmp / "PAUSED"
        real_sleep = time.sleep
        for target, name, val in ((store, "DB_PATH", self.tmp / "t.db"), (config, "DATA", self.tmp),
                                  (broker, "KILL_SWITCH", kill), (ex, "KILL_SWITCH", kill), (ex, "FILL_WAIT", 0.05),
                                  (ex, "load_config", lambda: self.cfg), (ex, "is_market_open", lambda: True),
                                  (ex, "kite_client", lambda: self.kite), (broker, "protected_symbols", lambda *a: {"MYCORE"}),
                                  (ex, "get_source", lambda cfg: KiteData(self.kite)), (runner, "notify", lambda *a: None),
                                  (broker.time, "sleep", lambda s: real_sleep(min(s, 0.005)))):
            self.enter(mock.patch.object(target, name, val))
        self.enter(mock.patch.dict(os.environ, {"KITE_LIVE_CONFIRM": config.LIVE_CONFIRM_PHRASE}))
        self.enter(contextlib.redirect_stdout(io.StringIO()))
        orig = ex._wait
        self.enter(mock.patch.object(ex, "_wait", lambda k, s, sec: orig(k, s, min(sec, 0.05))))
        self.kill = kill
        store.init(100000)

    def enter(self, cm):
        v = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        return v

    def bought(self, sym, qty=10, px=100.0, days_ago=0, mode=None, in_kite=True):
        broker._book_fill(mode or self.mode, sym, "BUY", qty, px, px, "test", f"b-{sym}")
        with store.conn() as c:
            c.execute("UPDATE positions SET entry_date=? WHERE symbol=?",
                      ((now_ist().date() - timedelta(days=days_ago)).isoformat(), sym))
        if in_kite and not days_ago:
            self.kite.day[sym] = self.kite.day.get(sym, 0) + qty
        elif in_kite:  # bought on an earlier day: now in your Kite holdings
            q, t1 = self.kite.hold.get(sym, (0, 0))
            self.kite.hold[sym] = (q + qty, t1)

    def held(self):
        return {p["symbol"]: p["qty"] for p in store.positions()}


class Live(Base):
    def test_top_button_sells_everything_except_protected_and_stays_paused(self):
        # From v1.15.0 the top button sells every position, not just today's buys.
        self.bought("AAA"); self.bought("BBB", 5); self.bought("OLD", days_ago=1); self.bought("OLDER", days_ago=60)
        self.bought("MYCORE")
        r = ex.exit_today("EXIT")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.held(), {"MYCORE": 10})
        self.assertEqual({o["tradingsymbol"] for o in self.kite.sells()}, {"AAA", "BBB", "OLD", "OLDER"})
        self.assertTrue(self.kill.exists())

    def test_needs_the_word(self):
        self.bought("AAA")
        self.assertFalse(ex.exit_today("")["ok"])
        self.assertFalse(self.kill.exists())
        self.assertEqual(self.kite.sells(), [])

    def test_works_when_already_paused_and_past_the_daily_cap(self):
        self.bought("AAA"); self.kill.touch()
        self.cfg["execution"]["max_orders_per_day"] = 1
        self.assertTrue(ex.exit_today("EXIT")["ok"])

    def test_blocked_when_closed_not_logged_in_or_not_confirmed(self):
        self.bought("AAA")
        for patch in (mock.patch.object(ex, "is_market_open", lambda: False), mock.patch.object(ex, "kite_client", lambda: None),
                      mock.patch.dict(os.environ, {"KITE_LIVE_CONFIRM": ""})):
            with patch:
                self.assertFalse(ex.exit_today("EXIT")["ok"])
        self.assertFalse(self.kill.exists())
        self.assertEqual(self.kite.sells(), [])

    def test_never_sells_more_than_kite_shows_from_today(self):
        self.bought("AAA"); self.kite.day["AAA"] = 4   # 6 sold by hand
        self.bought("BBB"); self.kite.day["BBB"] = 0   # all sold by hand
        r = ex.exit_today("EXIT")
        self.assertFalse(r["ok"])
        self.assertEqual([(o["tradingsymbol"], o["quantity"]) for o in self.kite.sells()], [("AAA", 4)])

    def test_unfilled_order_is_cancelled_then_retried_lower(self):
        self.bought("AAA"); self.kite.script["AAA"] = ["none", "3", "fill"]
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        s = self.kite.sells("AAA")
        self.assertEqual([o["quantity"] for o in s], [10, 10, 7])
        self.assertEqual([o["price"] for o in s], [99.5, 99.0, 98.0])
        self.assertEqual(self.kite.day["AAA"], 0)

    def test_price_never_goes_under_the_lower_circuit_limit(self):
        self.bought("AAA"); self.kite.low["AAA"] = 99.8   # 0.5% below 100 would be rejected
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        self.assertEqual([o["price"] for o in self.kite.sells("AAA")], [99.8])

    def test_retries_stop_at_the_lower_circuit_limit(self):
        self.bought("AAA"); self.kite.low["AAA"] = 98.7; self.kite.script["AAA"] = ["none", "none", "fill"]
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        self.assertEqual([o["price"] for o in self.kite.sells("AAA")], [99.5, 99.0, 98.7])

    def test_locked_at_lower_circuit_says_so(self):
        self.bought("AAA"); self.bought("BBB")
        self.kite.low["AAA"] = 100.0; self.kite.script["AAA"] = ["none"] * 3
        r = ex.exit_today("EXIT")
        self.assertEqual(self.held(), {"AAA": 10})
        self.assertIn("no buyer at the lower circuit limit", {x["symbol"]: x["why"] for x in r["rows"]}["AAA"])

    def test_still_sells_when_the_circuit_limit_cannot_be_read(self):
        self.bought("AAA"); self.kite.quote_fails = True
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        self.assertEqual([o["price"] for o in self.kite.sells("AAA")], [99.5])

    def test_order_that_fills_during_cancel_is_not_sold_twice(self):
        self.bought("AAA"); self.kite.script["AAA"] = ["late"]
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        self.assertEqual(len(self.kite.sells()), 1)
        self.assertEqual(self.held(), {})

    def test_no_buyer_at_all(self):
        self.bought("AAA"); self.bought("BBB"); self.kite.script["AAA"] = ["none"] * 3
        r = ex.exit_today("EXIT")
        self.assertFalse(r["ok"])
        self.assertEqual(self.held(), {"AAA": 10})
        self.assertEqual(len(self.kite.cancelled), 3)

    def test_refused_or_rejected_does_not_stop_the_others(self):
        for s in ("AAA", "BBB", "CCC"):
            self.bought(s)
        self.kite.script = {"AAA": ["refuse"], "BBB": ["reject"]}
        r = ex.exit_today("EXIT")
        self.assertEqual(self.held(), {"AAA": 10, "BBB": 10})
        why = {x["symbol"]: x["why"] for x in r["rows"]}
        self.assertIn("not allowed", why["AAA"]); self.assertIn("T2T", why["BBB"])

    def test_lost_answer_is_looked_up_not_resent(self):
        self.bought("AAA"); self.kite.script["AAA"] = ["timeout_but_filled"]
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        self.assertEqual(len(self.kite.sells()), 1)
        self.bought("BBB"); self.kite.script["BBB"] = ["lost"]
        r = ex.exit_today("EXIT")
        self.assertIn("CHECK KITE", r["rows"][0]["why"])
        self.assertEqual(len(self.kite.sells("BBB")), 0)

    def test_unconfirmed_order_is_not_retried_and_next_exit_waits_for_it(self):
        self.bought("AAA"); self.kite.script["AAA"] = ["stuck"]
        r = ex.exit_today("EXIT")
        self.assertIn("CHECK KITE", r["rows"][0]["why"])
        self.assertEqual(len(self.kite.sells()), 1)
        self.assertIn("still open", ex.exit_today("EXIT")["message"])
        self.kite.book["o1"].update(status="COMPLETE", filled_quantity=10); self.kite.day["AAA"] = 0
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        self.assertEqual(len(self.kite.sells()), 1)   # recorded, not sold again
        self.assertEqual(self.held(), {})

    def test_paper_trades_are_never_sold_for_real(self):
        self.bought("AAA", mode="paper", in_kite=False)
        self.assertFalse(ex.exit_today("EXIT")["ok"])
        self.assertEqual(self.kite.sells(), [])

    def test_engine_waits_for_the_exit_then_is_blocked(self):
        """A scan already running must not sell the same shares again or buy something new."""
        self.bought("AAA")
        eng, got, threads = broker.KiteBroker(self.kite, KiteData(self.kite), self.cfg), {}, []

        def engine_tries(o):
            self.kite.hook = None
            for side, f in (("sell", lambda: eng.sell("AAA", 10, 100.0, "target")), ("buy", lambda: eng.buy("NEW", 1, 100.0, "x"))):
                t = threading.Thread(target=lambda side=side, f=f: got.update({side: f()}))
                t.start(); threads.append(t)
        self.kite.hook = engine_tries
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        [t.join(10) for t in threads]
        self.assertEqual(got, {"sell": False, "buy": False})
        self.assertEqual(len(self.kite.book), 1)

    def test_includes_a_buy_that_was_in_progress_when_clicked(self):
        self.bought("AAA")
        held, go = threading.Event(), threading.Event()

        def engine_buy():
            with lock.order_lock():
                held.set(); go.wait(5)
                self.bought("BBB")
        t = threading.Thread(target=engine_buy); t.start(); held.wait(5)
        threading.Timer(0.3, go.set).start()
        self.assertTrue(ex.exit_today("EXIT")["ok"])
        t.join(5)
        self.assertEqual({o["tradingsymbol"] for o in self.kite.sells()}, {"AAA", "BBB"})


class EngineOrders(Base):
    """The scheduled engine's own orders: fills around the 60-second cancel are now recorded."""
    def eng(self):
        return broker.KiteBroker(self.kite, KiteData(self.kite), self.cfg)

    def test_normal_buy_and_sell(self):
        self.assertTrue(self.eng().buy("AAA", 10, 100.0, "x"))
        self.assertEqual(self.held(), {"AAA": 10})
        self.assertTrue(self.eng().sell("AAA", 10, 100.0, "x"))
        self.assertEqual(self.held(), {})

    def test_partial_fills(self):
        self.kite.script["AAA"] = ["4", "1"]
        self.eng().buy("AAA", 10, 100.0, "x")
        self.assertEqual(self.held(), {"AAA": 4})
        self.eng().sell("AAA", 4, 100.0, "x")
        self.assertEqual(self.held(), {"AAA": 3})

    def test_not_filled_and_paused(self):
        self.kite.script["AAA"] = ["none"]
        self.assertFalse(self.eng().buy("AAA", 10, 100.0, "x"))
        self.kill.touch()
        self.assertFalse(self.eng().buy("BBB", 10, 100.0, "x"))
        self.assertEqual((self.held(), len(self.kite.book)), ({}, 1))


class Paper(Base):
    mode = "paper"

    def test_paper_exit(self):
        self.bought("AAA"); self.bought("OLD", days_ago=2); self.bought("REAL", mode="live"); self.bought("MYCORE")
        with mock.patch.object(ex, "is_market_open", lambda: False):
            r = ex.exit_today("EXIT")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.held(), {"REAL": 10, "MYCORE": 10})  # a real-money position isn't paper-sold
        self.assertEqual(self.kite.book, {})


if __name__ == "__main__":
    unittest.main()

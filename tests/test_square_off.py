"""Offline tests for "Square off" (sell one position from the Positions tab), on a simulated Kite."""
import threading
import time
import unittest
from unittest import mock

from engine import broker, exit_today as ex, lock, store
from test_exit_today import Base


class SquareOff(Base):
    def test_sells_only_the_picked_stock_and_does_not_pause(self):
        self.bought("AAA"); self.bought("BBB"); self.bought("OLD", days_ago=5)
        r = ex.square_off("OLD", True)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.held(), {"AAA": 10, "BBB": 10})
        self.assertEqual([(o["tradingsymbol"], o["quantity"], o["price"]) for o in self.kite.sells()], [("OLD", 10, 99.5)])
        self.assertFalse(self.kill.exists())

    def test_money_and_slot_are_free_for_the_next_scan(self):
        self.bought("AAA")
        before = store.cash()
        ex.square_off("AAA", True)
        self.assertGreater(store.cash(), before + 900)
        self.assertEqual(store.positions(), [])

    def test_needs_confirmation(self):
        self.bought("AAA")
        for c in (False, None, "yes", 1):
            self.assertFalse(ex.square_off("AAA", c)["ok"])
        self.assertEqual(self.kite.sells(), [])

    def test_never_sells_protected_unknown_or_your_own_stock(self):
        self.bought("MYCORE"); self.kite.hold["MINE"] = (50, 0)
        for s in ("MYCORE", "mycore", "MINE", "", None):
            r = ex.square_off(s, True)
            self.assertFalse(r["ok"], s)
        self.assertEqual(self.kite.sells(), [])

    def test_never_sells_more_than_kite_shows(self):
        self.bought("AAA"); self.kite.day["AAA"] = 4
        r = ex.square_off("AAA", True)
        self.assertFalse(r["ok"])
        self.assertEqual([o["quantity"] for o in self.kite.sells()], [4])

    def test_blocked_when_closed_or_not_logged_in(self):
        self.bought("AAA")
        for patch in (mock.patch.object(ex, "is_market_open", lambda: False), mock.patch.object(ex, "kite_client", lambda: None)):
            with patch:
                self.assertFalse(ex.square_off("AAA", True)["ok"])
        self.assertEqual(self.kite.sells(), [])

    def test_works_while_paused_and_stays_paused(self):
        self.bought("AAA"); self.kill.touch()
        r = ex.square_off("AAA", True)
        self.assertTrue(r["ok"]); self.assertIn("paused", r["message"]); self.assertTrue(self.kill.exists())

    def test_another_stocks_open_order_does_not_get_in_the_way(self):
        self.bought("AAA"); self.bought("BBB")
        self.kite.book["x1"] = {"order_id": "x1", "tradingsymbol": "BBB", "transaction_type": "SELL", "status": "OPEN",
                                "filled_quantity": 0, "tag": ex.EXIT_TAG + "1", "price": 99, "what": "none"}
        self.assertTrue(ex.square_off("AAA", True)["ok"])
        self.assertEqual(self.held(), {"BBB": 10})

    def test_waits_for_the_order_lock_then_reads_the_position_again(self):
        self.bought("AAA")
        ready = threading.Event()

        def scan_sells_first():
            with lock.order_lock():
                ready.set(); time.sleep(0.2)
                broker._book_fill("live", "AAA", "SELL", 10, 100, 100, "target", "s1")
        t = threading.Thread(target=scan_sells_first); t.start(); ready.wait()
        r = ex.square_off("AAA", True); t.join()
        self.assertFalse(r["ok"]); self.assertEqual(self.kite.sells(), [])


class OrderCap(Base):
    def counts(self):
        return store.orders_today(), store.orders_today(include_rejected=True)

    def test_todays_buy_and_the_square_off_are_taken_off(self):
        self.bought("AAA"); self.bought("BBB")
        self.assertEqual(self.counts(), (2, 2))
        ex.square_off("AAA", True)
        self.assertEqual(self.counts(), (1, 1))

    def test_an_older_buy_leaves_the_count_alone(self):
        self.bought("BBB"); self.bought("OLD", days_ago=3)
        with store.conn() as c:
            c.execute("UPDATE orders SET ts='2020-01-01T10:00:00' WHERE symbol='OLD'")
        ex.square_off("OLD", True)
        self.assertEqual(self.counts(), (1, 1))

    def test_part_sold_keeps_the_buy_until_the_rest_is_sold(self):
        self.bought("AAA"); self.kite.script["AAA"] = ["3", "none", "none", "fill"]
        self.assertFalse(ex.square_off("AAA", True)["ok"])
        self.assertEqual((self.held(), self.counts()), ({"AAA": 7}, (1, 1)))
        self.assertTrue(ex.square_off("AAA", True)["ok"])
        self.assertEqual(self.counts(), (0, 0))

    def test_the_algos_own_sells_still_count(self):
        self.bought("AAA")
        broker._book_fill("live", "AAA", "SELL", 10, 100, 100, "profit target", "s1")
        self.assertEqual(self.counts(), (2, 2))

    def test_buying_back_after_a_square_off_counts_again(self):
        self.bought("AAA"); ex.square_off("AAA", True); self.bought("AAA")
        self.assertEqual(self.counts(), (1, 1))

    def test_kill_switch_orders_count_as_before(self):
        self.bought("AAA"); ex.exit_today("EXIT")
        self.assertEqual(self.counts(), (2, 2))


class Paper(Base):
    mode = "paper"

    def test_paper_square_off_sends_nothing_to_kite(self):
        self.bought("AAA"); self.bought("BBB")
        with mock.patch.object(ex, "is_market_open", lambda: False):
            self.assertTrue(ex.square_off("AAA", True)["ok"])
        self.assertEqual((self.held(), self.kite.sells()), ({"BBB": 10}, []))


del Base  # its own tests run in test_exit_today
if __name__ == "__main__":
    unittest.main()

"""Offline tests: adding or withdrawing capital must not count as profit in the weekly report."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from engine import report, store

CFG = {"mode": "paper", "starting_capital": 20000}


class WeeklyReturn(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for target, name, val in ((store, "DB_PATH", self.dir / "t.db"), (report, "REPORTS", self.dir)):
            p = mock.patch.object(target, name, val)
            p.start()
            self.addCleanup(p.stop)
        store.init(20000)

    def point(self, ts, equity, capital):
        with store.conn() as c:
            c.execute("INSERT INTO equity(ts,equity,capital) VALUES(?,?,?)", (ts, equity, capital))

    def week(self, d=date(2026, 12, 18)):
        path = report.weekly_report(CFG, d)
        self.html = path.read_text()
        return json.loads(path.with_suffix(".json").read_text())

    def test_capital_added_mid_week_is_not_profit(self):
        self.point("2026-12-16T13:25+05:30", 20000, 20000)
        self.point("2026-12-18T15:30+05:30", 50125, 50000)
        w = self.week()
        self.assertEqual((w["week_pnl"], w["capital_added"], w["week_return_pct"]), (125, 30000, 0.25))
        self.assertIn("₹30,000 capital added", self.html)

    def test_capital_withdrawn_is_not_a_loss(self):
        self.point("2026-12-11T15:30+05:30", 50000, 50000)
        self.point("2026-12-18T15:30+05:30", 20500, 20000)
        w = self.week()
        self.assertEqual((w["week_pnl"], w["week_return_pct"]), (500, 1.0))
        self.assertIn("₹30,000 capital withdrawn", self.html)

    def test_ordinary_week_is_measured_from_last_weeks_close(self):
        self.point("2026-12-11T15:30+05:30", 20400, 20000)
        self.point("2026-12-14T09:20+05:30", 20100, 20000)
        self.point("2026-12-18T15:30+05:30", 20808, 20000)
        w = self.week()
        self.assertEqual((w["week_pnl"], w["week_return_pct"], w["total_return_pct"]), (408, 2.0, 4.04))
        self.assertNotIn("not counted", self.html)

    def test_no_history_yet(self):
        self.assertEqual(self.week()["week_return_pct"], 0)

    def test_snapshot_records_capital_before_and_after_a_change(self):
        for ts, change in (("2026-12-17T13:35+05:30", None), ("2026-12-17T13:36+05:30", 50000)):
            if change:
                store.adjust_capital(change)
            with mock.patch.object(store, "now_ist", lambda: mock.Mock(isoformat=lambda **k: ts)):
                store.snapshot_equity()
        with store.conn() as c:
            self.assertEqual([tuple(r) for r in c.execute("SELECT equity, capital FROM equity ORDER BY ts")],
                             [(20000, 20000), (50000, 50000)])

    def test_older_database_gets_its_capital_from_the_settings_log(self):
        with store.conn() as c:
            c.execute("ALTER TABLE equity DROP COLUMN capital")
            c.executemany("INSERT INTO equity(ts,equity) VALUES(?,1)",
                          [("2026-12-16T10:00+05:30",), ("2026-12-17T13:35+05:30",), ("2026-12-17T13:36+05:30",),
                           ("2026-12-19T10:00+05:30",)])
            c.executemany("INSERT INTO events(ts,msg) VALUES(?,?)", [
                ("2026-12-17T13:35:41+05:30", "Settings changed from dashboard: Algo capital 20,000 → 50,000; Max positions 10 → 13"),
                ("2026-12-18T10:00:00+05:30", "Settings changed from dashboard: Algo capital 50,000 → 60,000")])
            c.execute("UPDATE meta SET value='60000' WHERE key='starting_capital'")
        store.init(20000)
        with store.conn() as c:
            self.assertEqual([r["capital"] for r in c.execute("SELECT capital FROM equity ORDER BY ts")],
                             [20000, 20000, 50000, 60000])


if __name__ == "__main__":
    unittest.main()

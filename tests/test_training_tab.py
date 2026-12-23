"""Training Model tab (dashboard/training.js): what it shows, how it fails, and its feature flag."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from engine import settings_editor as se

DASH = Path(__file__).resolve().parent.parent / "dashboard"


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TrainingView(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for d in ("sigmodel", "models", "data/daily", "logs"):
            (self.dir / d).mkdir(parents=True)
        self.put("config.json", {"retrain_every_days": 14})

    def put(self, name, value):
        (self.dir / name).write_text(value if isinstance(value, str) else json.dumps(value))

    def fill(self):
        for day in ("2026-12-09", "2026-12-23"):
            self.put(f"models/{day}.json", {"trained": day, "rows": 9, "data_from": "a", "data_to": "b", "rules": [],
                                            "clearly_beats": {"x": False}, "top_features": []})
        self.put("models/2026-12-23-profit.txt", "a model file, not a result")
        self.put("data/daily/2026-12-23.json", {"day": "2026-12-23", "last_session": "2026-12-23", "new_signals": [1, 2],
                                                "failed": [], "track_record": {"saved": 60, "finished": 0}})
        self.put("data/forecasts.jsonl", "".join(json.dumps({"symbol": f"S{i}"}) + "\n" for i in range(60)) + '{"half a li')
        self.put("logs/daily.log", "one\ntwo\n")

    def view(self, due="2026-12-23", folder=None):
        js = (f"console.log(JSON.stringify(require({json.dumps(str(DASH / 'training.js'))})"
              f".trainingView({json.dumps(str(folder or self.dir))}, {json.dumps(due)})))")
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=20, check=True).stdout)

    def test_shows_the_newest_results(self):
        self.fill()
        before = sorted((str(p), p.stat().st_mtime_ns) for p in self.dir.rglob("*"))
        r = self.view()
        self.assertTrue(r["ok"])
        self.assertEqual((r["model"]["trained"], r["model"]["next"], r["day"]["signals"], r["late"]),
                         ("2026-12-23", "2027-01-06", 2, False))
        self.assertEqual((r["forecasts"][0]["symbol"], len(r["forecasts"])), ("S59", 39))  # newest first, broken line skipped
        self.assertEqual(r["log"], ["two", "one"])
        self.assertEqual(before, sorted((str(p), p.stat().st_mtime_ns) for p in self.dir.rglob("*")))  # only reads

    def test_account_is_shown_when_there_is_one(self):
        self.fill()
        self.assertIsNone(self.view()["account"])
        self.put("data/account.json", {"capital": 50000, "value": 51000})
        r = self.view()
        self.assertEqual((r["account"]["value"], r["repo"]), (51000, "https://github.com/streetsmartops/India-Kite-signal-model"))
        self.put("data/account.json", "{broken")
        self.assertFalse(self.view()["ok"])

    def gain(self, points, a, b):
        rows = json.dumps([dict(zip(("ts", "equity", "capital"), p)) for p in points])
        js = f"console.log(JSON.stringify(require({json.dumps(str(DASH / 'training.js'))}).gain({rows}, '{a}', '{b}')))"
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=20, check=True).stdout)

    def test_gain_between_two_closes_leaves_out_added_money(self):
        pts = [("2026-12-23T10:00+05:30", 1, 20000), ("2026-12-23T15:30+05:30", 19900, 20000),
               ("2026-12-24T15:30+05:30", 50400, 50000), ("2026-12-28T15:30+05:30", 60000, 50000)]
        r = self.gain(pts, "2026-12-23", "2026-12-25")  # the 25th has no points: the last close before it counts
        self.assertEqual((r["value"], r["profit"], r["pct"]), (50400, 500, 1))
        self.assertEqual(self.gain(pts, "2026-12-23", "2026-12-23")["profit"], 0)
        self.assertIsNone(self.gain(pts, "2026-12-22", "2026-12-24"))
        self.assertIsNone(self.gain([(pts[0][0], 5, None)], "2026-12-23", "2026-12-24"))

    def test_says_when_it_is_behind(self):
        self.fill()
        self.assertTrue(self.view(due="2026-12-24")["late"])

    def test_missing_new_or_broken_project(self):
        self.assertIn("not found", self.view(folder=self.dir / "nowhere")["error"])
        r = self.view()  # installed, nothing run yet
        self.assertEqual((r["ok"], r["model"], r["day"], r["late"], r["forecasts"]), (True, None, None, True, []))
        self.put("models/2026-12-23.json", "{broken")
        self.assertIn("could not be read", self.view()["error"])


class Flag(unittest.TestCase):
    def test_off_by_default_and_locks_nothing(self):
        self.assertIs(se.FLAG_DEFAULTS["training_model"], False)
        self.assertEqual(se.FLAGS["training_model"][1], [])
        template = json.loads((DASH.parent / "settings.template.json").read_text())
        self.assertIs(template["features"]["training_model"], False)


if __name__ == "__main__":
    unittest.main()

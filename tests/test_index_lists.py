"""Size lists (large / mid / small) from NSE: a failed download must not mislabel a whole size class."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from engine import universe

class SizeLists(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.p = mock.patch.object(universe, "UDIR", self.dir)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def fetch(self, fail=()):
        lists = {"NIFTY100": ["L1"], "NIFTY_MIDCAP150": ["M1", "M2"], "NIFTY_SMALLCAP250": ["S1"]}
        def f(idx):
            if idx in fail:
                raise OSError("NSE down")
            return [{"Symbol": s} for s in lists[idx]]
        return mock.patch.object(universe, "_fetch_index", side_effect=f)

    def test_a_failed_list_keeps_the_last_good_one_and_retries_soon(self):
        with self.fetch():
            universe.cap_classes()
        old = time.time() - 8 * 86400
        os.utime(self.dir / "cap_classes.json", (old, old))  # a week old: due for refresh
        with self.fetch(fail=("NIFTY_MIDCAP150",)):
            got = universe.cap_classes()
        self.assertEqual(got, {"L1": "large", "M1": "mid", "M2": "mid", "S1": "small"})
        age = time.time() - (self.dir / "cap_classes.json").stat().st_mtime
        self.assertGreater(age, 7 * 86400 - 3700)  # expires again in about an hour, not a week

    def test_first_download_with_a_failure_is_not_kept_for_a_week(self):
        with self.fetch(fail=("NIFTY_MIDCAP150",)):
            got = universe.cap_classes()
        self.assertNotIn("M1", got)
        f = self.dir / "cap_classes.json"
        with self.fetch():
            self.assertNotIn("M1", universe.cap_classes())  # within the hour: the saved lists are used
            later = f.stat().st_mtime - 3601
            os.utime(f, (later, later))  # an hour later
            self.assertEqual(universe.cap_classes()["M1"], "mid")  # retried, and now complete


if __name__ == "__main__":
    unittest.main()

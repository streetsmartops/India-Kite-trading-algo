"""Test run -> Paper trial (dashboard/paper.js): what it shows, what it refuses, and that it only ever reads."""
import json
import shutil
import subprocess
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

DASH = Path(__file__).resolve().parent.parent / "dashboard"
STATE = {"version": "0.6.1", "paused": False, "kpi": {"equity": 1}, "positions": [], "meta": {"last_cycle": "x"},
         "config": {"mode": "paper", "max_positions": 5, "protected_symbols": ["SECRET"], "strategy": {"name": "momentum"}},
         "kite": {"user": "SECRET"}}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PaperView(unittest.TestCase):
    def serve(self, state=STATE, raw=None, delay=0):
        self.seen = seen = []

        class H(BaseHTTPRequestHandler):
            def answer(self):
                seen.append((self.command, self.path))
                time.sleep(delay)
                body = raw if raw is not None else json.dumps(state if self.path == "/api/state" else [{"ts": "t", "equity": 1}])
                self.send_response(200)
                self.end_headers()
                try:
                    self.wfile.write(body.encode())
                except OSError:
                    pass  # the view gave up waiting
            do_GET = do_POST = answer

            def log_message(self, *a):
                pass
        s = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s.server_port

    def view(self, port, own=1):
        js = f"require({json.dumps(str(DASH / 'paper.js'))}).paperView({port}, {own}).then(r => console.log(JSON.stringify(r)))"
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=20, check=True).stdout)

    def test_shows_a_paper_app_with_reads_only(self):
        r = self.view(self.serve())
        self.assertTrue(r["ok"])
        self.assertEqual((r["version"], r["config"]["strategy"]["name"]), ("0.6.1", "momentum"))
        self.assertEqual({m for m, _ in self.seen}, {"GET"})
        self.assertEqual({p for _, p in self.seen}, {"/api/state", "/api/orders", "/api/equity", "/api/events"})
        self.assertNotIn("SECRET", json.dumps(r))  # no account details or protected list

    def test_never_shows_a_live_app(self):
        for mode in ("live", None):
            r = self.view(self.serve({**STATE, "config": {**STATE["config"], "mode": mode}}))
            self.assertFalse(r["ok"])
            self.assertIn("not in paper mode", r["error"])
            self.assertEqual([p for _, p in self.seen], ["/api/state"])  # its orders weren't even read

    def test_clear_message_when_off_wrong_or_slow(self):
        s = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        free = s.server_port
        s.server_close()
        self.assertIn("No paper app is running", self.view(free)["error"])
        self.assertIn("did not answer with data", self.view(self.serve(raw="<html>"))["error"])
        self.assertIn("not a Kite algo app", self.view(self.serve(raw="{}"))["error"])
        self.assertIn("took too long", self.view(self.serve(delay=5))["error"])

    def test_own_port_is_refused(self):
        self.assertIn("own port", self.view(5006, 5006)["error"])


if __name__ == "__main__":
    unittest.main()

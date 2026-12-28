"""Between two scans, check the live price of the stocks held every few seconds and sell any that reached
their profit target, so a short spike isn't missed.

Only selling at a target happens here. Buying, the stop-loss and the 52-week high stay on the scan.
It sells through the same broker code as the scan, so protected stocks, Pause, the daily order cap and the
one-order-at-a-time lock all apply. It needs Kite prices: with Yahoo Finance it just waits for the next scan.
"""
import time

from . import store
from .broker import KiteBroker, PaperBroker
from .config import KILL_SWITCH, live_enabled, protected_symbols
from .data import KiteData, get_source
from .market_hours import is_market_open
from .strategy import should_exit

DEFAULT_SECONDS = 10
RETRY_SECONDS = 300  # after Kite refuses a sell, leave that stock alone this long (the scan still tries)


def watch_seconds(cfg):
    """Seconds between price checks. 0 = off. At least 3, to stay well inside Kite's request limits."""
    v = cfg["execution"].get("watch_seconds", DEFAULT_SECONDS)
    return max(3.0, float(v)) if v else 0


class Watcher:
    def __init__(self):
        self.retry_at = {}  # symbol -> when it may be tried again
        self.touched = {}   # symbol -> (target reason, price) for stocks sold since the last scan

    def wait(self, cfg, seconds):
        """Use in place of time.sleep(seconds) between scans. Never raises: the next scan must always run."""
        end = time.monotonic() + seconds
        try:
            self._watch(cfg, end)
        except Exception as e:
            store.log(f"Price check between scans stopped: {e}. The next scan carries on as usual.", "WARN")
        time.sleep(max(0, end - time.monotonic()))

    def during_download(self, cfg):
        """A function for daily_history to call after every stock, so holdings are still checked every few seconds
        while a long download runs. None if there is nothing to check."""
        every, (src, broker) = watch_seconds(cfg), self._source(cfg)
        if not broker:
            return None
        state = {"next": 0.0, "told": False}

        def tick():
            if time.monotonic() < state["next"]:
                return
            state["next"] = time.monotonic() + every
            if KILL_SWITCH.exists() or not is_market_open():
                return
            try:
                self.check(cfg, src, broker)
                state["next"] = time.monotonic() + every
            except Exception as e:  # never stops the download; try again a little later
                state["next"] = time.monotonic() + 3 * every
                if not state["told"]:
                    state["told"] = True
                    store.log(f"Price check during the download failed: {e}. Trying again.", "WARN")
        return tick

    def _source(self, cfg):
        """(prices, broker) for checking, or (None, None) when there is nothing to check or no way to sell."""
        src = get_source(cfg) if watch_seconds(cfg) and store.positions() else None
        if not isinstance(src, KiteData):
            return None, None
        if cfg.get("mode") != "live":
            return src, PaperBroker()
        return (src, KiteBroker(src.kite, src, cfg)) if live_enabled(cfg) else (None, None)

    def _watch(self, cfg, end):
        every, (src, broker) = watch_seconds(cfg), self._source(cfg)
        if not broker:
            return
        failed = 0
        while time.monotonic() + every < end:
            time.sleep(every)
            if KILL_SWITCH.exists() or not is_market_open():
                continue
            try:
                self.check(cfg, src, broker)
                failed = 0
            except Exception:
                failed += 1
                if failed >= 3:  # Kite is not answering: say so once and leave it to the next scan
                    raise
        self._compare_with_scan(src)

    def check(self, cfg, src, broker):
        """One price check of every stock held."""
        protected = protected_symbols(cfg)
        held = [p for p in store.positions() if p["symbol"].upper() not in protected]
        prices = src.ltp(sorted(p["symbol"] for p in held)) if held else {}
        for p in held:
            sym, ltp = p["symbol"], prices.get(p["symbol"])
            reason = should_exit(p, ltp, None, cfg)
            if not reason or reason.startswith("STOP_LOSS") or time.monotonic() < self.retry_at.get(sym, 0):
                continue
            if KILL_SWITCH.exists() or store.orders_today() >= cfg["execution"]["max_orders_per_day"]:
                return
            broker.last_error = ""
            if broker.sell(sym, p["qty"], ltp, reason):
                self.touched[sym] = (reason, ltp)
            elif "not filled" not in broker.last_error:  # refused or unclear; a sell that just missed may try again
                self.retry_at[sym] = time.monotonic() + RETRY_SECONDS

    def _compare_with_scan(self, src):
        """Log whether the 5-minute scan alone would have caught each sale, to show what this check is worth."""
        touched, self.touched = self.touched, {}
        prices = src.ltp(sorted(touched)) if touched else {}
        for sym, (reason, ltp) in touched.items():
            now = prices.get(sym)
            if now:
                level = float(reason.split(">= ")[1].split()[0])
                store.log(f"Price check: {sym} reached {ltp:.2f} between scans; now {now:.2f}. "
                          + ("The 5-minute scan alone would have missed this sale." if now < level else
                             "The 5-minute scan would have sold it too."))

"""One scan cycle + the all-day loop launchd starts on weekdays."""
import json
import math
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timedelta

from . import store
from .broker import PaperBroker, KiteBroker
from .config import KILL_SWITCH, live_enabled, load_config, protected_symbols
from .data import get_source, daily_history, KiteData
from .market_hours import now_ist, is_trading_day, is_market_open, in_window, IST, CLOSE, OPEN
from .strategy import evaluate_entry, find_crossover, high_52w, high_52w_minutes, should_exit
from .universe import build_universe, cap_classes
from .watch import Watcher


def notify(title, msg):
    """Desktop pop-up: macOS Notification Center, or notify-send on a Linux desktop. Best effort (none on Windows)."""
    try:
        if sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{title}"'], timeout=5)
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", title, msg], timeout=5)
    except Exception:
        pass


def _last_signal(sym, date):
    with store.conn() as c:
        r = c.execute("SELECT verified, action FROM signals WHERE symbol=? AND signal_date=? ORDER BY id DESC LIMIT 1",
                      (sym, date)).fetchone()
        return dict(r) if r else None


BUY_RETRY_MINUTES = 15  # after a failed buy, wait this long before sending buy orders again


def _block_buys(why, skipped, kind="margin"):
    """Buys stopped (no money, or the broker refused an order): log it, show it on the dashboard,
    notify once a day. Sells still run."""
    prev = store.get_meta("buy_block", "")
    store.set_meta("buy_block", json.dumps({"why": why, "kind": kind, "at": now_ist().isoformat(timespec="minutes")}))
    if not prev:  # log when buys first stop, not on every 5-minute scan
        store.log(f"No new buys - {why}. {skipped} verified signal(s) skipped; sells continue.", "WARN")
    today = now_ist().date().isoformat()
    if store.get_meta("buy_block_notified") != today:
        store.set_meta("buy_block_notified", today)
        notify("Kite SMA Algo: buys stopped", why[:120])


def cycle(cfg, force=False, watcher=None):
    """One scan, run every 5 minutes while the market is open:

      1. pick the broker: paper, live, or none (live without a login or confirmation = watch only)
      2. load the stock list and two years of daily prices
      3. SELL any position that reached its profit target (or stop-loss, if on), and every
         90 minutes any at its 52-week high
      4. BUY verified crossovers, while there are free slots, money and order budget
      5. save the account value and the scan's details for the dashboard

    watcher: checks the holdings' prices while step 2 downloads, which takes minutes once a day.
    Returns the account value (cash + holdings at the latest price)."""
    store.init(cfg["starting_capital"])
    started = time.time()
    src = get_source(cfg)
    broker = _pick_broker(cfg, src)
    paused = KILL_SWITCH.exists()
    if paused:
        store.log("Engine PAUSED (kill switch) - monitoring only.", "WARN")
    can_trade = broker is not None and not paused

    protected = protected_symbols(cfg)
    uni, syms, wanted = _stocks(cfg, protected)
    hist = daily_history(src, wanted, between=watcher.during_download(cfg) if watcher and can_trade else None)
    caps = cap_classes()

    _sell_check(cfg, src, broker if can_trade else None, hist, caps, protected)
    if can_trade and (force or in_window(*cfg["execution"]["entry_window_ist"])):
        _buy_check(cfg, src, broker, hist, caps, syms, protected)

    equity = store.snapshot_equity()
    store.set_meta("last_cycle", now_ist().isoformat(timespec="seconds"))
    store.set_meta("data_source", src.name)
    store.set_meta("mode", "live" if isinstance(broker, KiteBroker) else ("paper" if broker else "live-monitor"))
    store.set_meta("universe_size", len(syms))
    store.set_meta("universe_sources", json.dumps(uni["sources"]))
    store.set_meta("last_cycle_secs", round(time.time() - started, 1))
    return equity


def _stocks(cfg, protected):
    """(the stock lists, the symbols to scan, those plus the ones held)"""
    uni = build_universe(cfg["universe"].get("indices") or ["NIFTY50"], cfg["universe"]["refresh_days"], exclude=protected)
    syms = [u["symbol"] for u in uni["symbols"]]
    return uni, syms, sorted(set(syms) | {p["symbol"] for p in store.positions()})


class _MarketOpened(Exception):
    pass


def _prepare(open_dt):
    """Before the open: download the day's price history as soon as you have logged in to Kite, so the first scan
    is quick. Whatever is missing at the open is downloaded by that scan."""
    def stop_at_open():
        if now_ist() >= open_dt:
            raise _MarketOpened

    told = False
    while now_ist() < open_dt:
        try:
            cfg = load_config()
            src = get_source(cfg)
            if isinstance(src, KiteData):
                hist = daily_history(src, _stocks(cfg, protected_symbols(cfg))[2], between=stop_at_open)
                store.log(f"Ready for the open: price history of {len(hist)} stocks downloaded.")
                break
        except _MarketOpened:
            break
        except Exception as e:  # e.g. no login yet; keep trying until the open
            if not told:
                told = True
                store.log(f"Preparing for the open: {e}. Trying again.", "WARN")
        time.sleep(max(0, min(20, (open_dt - now_ist()).total_seconds())))
    time.sleep(max(0, (open_dt - now_ist()).total_seconds()))


def _pick_broker(cfg, src):
    """PaperBroker in paper mode. KiteBroker only when live mode, KITE_LIVE_CONFIRM and today's Kite
    login are all in place. None means "live, but watch only": prices update, no orders."""
    if cfg.get("mode") != "live":
        return PaperBroker()
    if live_enabled(cfg) and isinstance(src, KiteData):
        return KiteBroker(src.kite, src, cfg)
    store.log("LIVE mode requested but Kite login/confirmation missing - monitoring only, no orders.", "WARN")
    return None


# ---------- step 3: sells
def _52w_check_due(cfg, now=None):
    """Name of the 52-week-high check that is due now, or None.

    Checks fall every N minutes after the 09:15 open: 10:45, 12:15, 13:45 and 15:15 for 90. The first scan at or
    after each time does it, once. The last one done is saved, so a restart neither repeats nor skips a check."""
    every, now = high_52w_minutes(cfg), now or now_ist()
    if not every:
        return None
    since_open = (now - datetime.combine(now.date(), OPEN, IST)).total_seconds() + 2  # 2 s: a scan a hair early
    n = int(since_open // (every * 60))
    name = f"{now.date()} every {every:g} min, no. {n}"
    return name if n >= 1 and store.get_meta("high_52w_check") != name else None


def _sell_check(cfg, src, broker, hist, caps, protected):
    """Update every position's price and 52-week high, and sell those that reached an exit.
    broker=None (paused or watch only): prices are still updated, nothing is sold."""
    positions = store.positions()
    for p in positions:  # positions bought before v1.7 get their size class now
        if not p.get("cap_class"):
            p["cap_class"] = caps.get(p["symbol"], "small")
            with store.conn() as c:
                c.execute("UPDATE positions SET cap_class=? WHERE symbol=?", (p["cap_class"], p["symbol"]))
    held = sorted(p["symbol"] for p in positions)
    prices = src.ltp(held) if held else {}
    lookback = cfg["strategy"]["high_lookback_days"]
    due = _52w_check_due(cfg)
    today = now_ist().date().isoformat()
    # stocks at their high whose sell didn't go through: tried again at every scan that day, without a 90-minute wait
    day, _, names = (store.get_meta("high_52w_unsold") or "").partition(" ")
    unsold = set(names.split()) if day == today and high_52w_minutes(cfg) else set()
    at_high, still_unsold = [], []
    for p in positions:
        sym, ltp = p["symbol"], prices.get(p["symbol"])
        if sym.upper() in protected:
            continue  # CORE holding: never sold, at any price
        if sym not in hist or ltp is None:
            continue
        h52 = high_52w(hist[sym], lookback)
        with store.conn() as c:
            c.execute("UPDATE positions SET last_price=?, high_52w=?, updated_at=? WHERE symbol=?",
                      (ltp, h52, now_ist().isoformat(), sym))
        reason = should_exit(p, ltp, h52, cfg, check_52w=bool(due) or sym in unsold)
        if reason and broker:
            sold = False
            if store.orders_today() < cfg["execution"]["max_orders_per_day"]:  # accepted orders only
                sold = broker.sell(sym, p["qty"], ltp, reason)
            if reason.startswith("52W_HIGH"):
                at_high.append(sym)
                if not sold:
                    still_unsold.append(sym)
    if broker:  # while paused or watching only, a due check waits for the first scan that may sell
        store.set_meta("high_52w_unsold", f"{today} {' '.join(still_unsold)}")
        if due:
            store.set_meta("high_52w_check", due)
            if positions:
                store.log(f"52-week-high check: {', '.join(at_high) or 'no position'} at the high.")


# ---------- step 4: buys
def _buy_check(cfg, src, broker, hist, caps, syms, protected):
    """Find verified crossovers, then buy the strongest ones while there is room, money and order budget.
    Ends with one "Scan: ..." log line saying how many were found, verified and bought, and why it stopped."""
    positions = store.positions()
    slots = cfg["max_positions"] - len(positions)
    candidates, signals = _find_signals(cfg, src, hist, syms, protected, {p["symbol"] for p in positions})
    n_verified = len(signals)
    equity = store.snapshot_equity()

    note, blocked = _why_no_buys(cfg, signals, slots, len(positions))
    funds, bought = None, 0
    if signals and not note:
        funds, blocked = _money_to_spend(cfg, broker, len(signals))
        if not blocked:
            bought, note, blocked = _place_buys(cfg, broker, signals, slots, funds, equity, caps)

    store.log(f"Scan: {len(candidates)} crossover candidates, {n_verified} verified, {bought} bought{note}.")
    if not blocked and funds is not None:  # money was available and no order failed this scan
        if store.get_meta("buy_block", ""):
            store.log("Buys resumed.")
        store.set_meta("buy_block", "")


def _find_signals(cfg, src, hist, syms, protected, held):
    """Stocks with a fresh fast/slow SMA crossover, each run through the 9 checks.
    Every new or changed result goes to the Signals tab. Returns (candidates, verified signals,
    strongest first). A signal already bought is skipped, so it is never bought twice."""
    fast, slow = cfg["strategy"]["fast_sma"], cfg["strategy"]["slow_sma"]
    max_age = cfg["verification"]["max_crossover_age_sessions"]
    candidates = [s for s in syms
                  if s not in held and s.upper() not in protected and s in hist and len(hist[s]) > slow + 2
                  and find_crossover(hist[s], fast, slow, max_age) is not None]
    prices = src.ltp(candidates) if candidates else {}
    verified = []
    for s in candidates:
        sig = evaluate_entry(s, hist[s], prices.get(s), cfg, now_ist().date())
        prev = _last_signal(s, sig["date"])
        if prev and prev["action"] in ("BUY",):
            continue
        sig["action"] = "VERIFIED" if sig["verified"] else "REJECTED"
        if not prev or prev["verified"] != int(sig["verified"]):
            store.record_signal(s, sig)
        if sig["verified"]:
            verified.append(sig)
    verified.sort(key=lambda x: x["spread_pct"], reverse=True)
    return candidates, verified


def _why_no_buys(cfg, signals, slots, n_held):
    """Reasons not to buy this scan, checked before asking for money. Returns (note for the log, blocked)."""
    if signals and slots <= 0:
        return f" (no free slots: {n_held}/{cfg['max_positions']} positions held)", False
    retry_at = store.get_meta("buy_retry_after", "")
    if signals and retry_at and now_ist().isoformat() < retry_at:
        return f" (buys on hold until {retry_at[11:16]} after a failed order)", True
    return "", False


def _money_to_spend(cfg, broker, n_signals):
    """Free money minus margin_reserve: the algo's cash in paper mode; the smaller of that and the free
    Kite margin in live mode. Returns (funds, blocked). Blocked when Kite can't be asked or nothing is left."""
    reserve = float(cfg["execution"].get("margin_reserve", 0) or 0)
    raw = broker.available_funds()
    funds = None if raw is None else raw - reserve
    if funds is not None and funds > 0:
        return funds, False
    why = ("Kite margin could not be read" if funds is None else
           f"margin exhausted: ₹{max(raw, 0):,.0f} free, reserve ₹{reserve:,.0f}")
    _block_buys(why, n_signals)
    return funds, True


def _place_buys(cfg, broker, signals, slots, funds, equity, caps):
    """Buy the signals in order. Stops at the first of: no slots left, trading paused, daily order cap,
    money used up, or a failed order (then no buys for BUY_RETRY_MINUTES).
    Returns (number bought, note for the log, blocked)."""
    ex = cfg["execution"]
    fast, slow = cfg["strategy"]["fast_sma"], cfg["strategy"]["slow_sma"]
    bought = 0
    for i, sig in enumerate(signals):
        left = len(signals) - i  # this signal and the ones after it
        if slots <= 0:
            break
        if KILL_SWITCH.exists():  # paused after this scan started
            return bought, " (stopped: trading was paused during the scan)", True
        if store.orders_today(include_rejected=True) >= ex["max_orders_per_day"]:
            return bought, f" (daily order cap {ex['max_orders_per_day']} reached, rejected orders included)", False

        sym, ltp = sig["symbol"], sig["ltp"] or sig["close"]
        per_stock = min(equity * cfg["per_position_pct"] / 100, ex["max_order_value"])
        qty = math.floor(min(funds, per_stock) / (ltp * broker.cost_factor))
        if qty < 1:
            if funds < ltp * broker.cost_factor:  # the money is what ran out, not the per-stock limit
                _block_buys(f"margin exhausted: ₹{funds:,.0f} left can't buy 1 share of {sym} @ {ltp:,.2f}", left)
                return bought, "", True
            store.log(f"Skip {sym}: per-stock limit ₹{per_stock:,.0f} can't buy 1 share @ {ltp:,.2f}")
            continue

        ok = broker.buy(sym, qty, ltp, f"SMA{fast}/{slow} cross {sig['date']} verified ({len(sig['checks'])} checks)",
                        sig["high_52w"])
        sig["action"] = "BUY" if ok else "BUY_FAILED"
        store.record_signal(sym, sig)
        if not ok:  # don't fire the rest of the list at a broker that is refusing orders
            why = getattr(broker, "last_error", "") or f"buy of {sym} failed"
            until = (now_ist() + timedelta(minutes=BUY_RETRY_MINUTES)).isoformat(timespec="seconds")
            store.set_meta("buy_retry_after", until)
            _block_buys(f"{why} - next try at {until[11:16]}", left - 1, kind="rejected")
            return bought, f" (stopped after a failed order; retry at {until[11:16]})", True

        with store.conn() as c:
            c.execute("UPDATE positions SET cap_class=? WHERE symbol=?", (caps.get(sym, "small"), sym))
        slots -= 1
        bought += 1
        funds -= qty * ltp * broker.cost_factor
    return bought, "", False


def _keep_awake():
    """Windows: stop the PC sleeping while this process runs (macOS: caffeinate, Linux: systemd-inhibit)."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        except Exception:
            pass


def run_day(cfg):
    _keep_awake()
    store.init(cfg["starting_capital"])
    if not is_trading_day():
        store.log(f"{now_ist().date()} is not a trading day - nothing to do.")
        return
    if cfg.get("mode") == "live" and not live_enabled(cfg):
        notify("Kite SMA Algo", "Live mode not confirmed - running monitor-only.")
    close_dt = datetime.combine(now_ist().date(), CLOSE, IST)
    open_dt = datetime.combine(now_ist().date(), OPEN, IST)
    if now_ist() < open_dt:
        _prepare(open_dt)
    store.set_meta("engine_state", "running")
    store.log("Trading day started.")
    interval = cfg["execution"]["scan_interval_minutes"] * 60
    watcher = Watcher()
    while now_ist() < close_dt:
        try:
            try:  # pick up Settings-tab changes at every scan, as the dashboard promises
                cfg = load_config()
            except Exception as e:  # half-edited or broken file: keep the last good settings
                store.log(f"settings.json could not be read ({e}); using the previous settings.", "WARN")
            if is_market_open():
                cycle(cfg, watcher=watcher)
        except Exception as e:
            store.log(f"Cycle error: {e}\n{traceback.format_exc()[-800:]}", "ERROR")
            if "token" in str(e).lower():
                notify("Kite SMA Algo", "Kite session invalid - open the dashboard and log in.")
        watcher.wait(cfg, max(30, interval - (time.time() % interval)))  # sells at a target meanwhile
    store.snapshot_equity()
    store.set_meta("engine_state", "idle")
    store.log("Market closed - day loop finished.")
    nxt = now_ist().date() + timedelta(days=1)
    while not is_trading_day(nxt):
        nxt += timedelta(days=1)
    if nxt.isocalendar()[1] != now_ist().date().isocalendar()[1]:  # last trading day of the week
        from .report import weekly_report
        path = weekly_report(cfg)
        notify("Kite SMA Algo", f"Weekly report ready: {path.name}")

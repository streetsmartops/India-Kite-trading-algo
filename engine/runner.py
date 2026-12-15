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
from .strategy import evaluate_entry, find_crossover, high_52w, should_exit
from .universe import build_universe, cap_classes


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


def cycle(cfg, force=False):
    store.init(cfg["starting_capital"])
    t0 = time.time()
    src = get_source(cfg)
    want_live = cfg.get("mode") == "live"
    if want_live and live_enabled(cfg) and isinstance(src, KiteData):
        broker = KiteBroker(src.kite, src, cfg)
    elif want_live:
        broker = None
        store.log("LIVE mode requested but Kite login/confirmation missing - monitoring only, no orders.", "WARN")
    else:
        broker = PaperBroker()
    paused = KILL_SWITCH.exists()
    if paused:
        store.log("Engine PAUSED (kill switch) - monitoring only.", "WARN")

    protected = protected_symbols(cfg)
    uni = build_universe(cfg["universe"].get("indices") or ["NIFTY50"], cfg["universe"]["refresh_days"], exclude=protected)
    syms = [u["symbol"] for u in uni["symbols"]]
    pos = store.positions()
    held = {p["symbol"] for p in pos}
    hist = daily_history(src, sorted(set(syms) | held))
    lb = cfg["strategy"]["high_lookback_days"]

    # ---- exits: 52-week high OR market-cap profit target ----------------------
    caps = cap_classes()
    for p in pos:  # positions bought before v1.7 get their class now
        if not p.get("cap_class"):
            p["cap_class"] = caps.get(p["symbol"], "small")
            with store.conn() as c:
                c.execute("UPDATE positions SET cap_class=? WHERE symbol=?", (p["cap_class"], p["symbol"]))
    ltps = src.ltp(sorted(held)) if held else {}
    for p in pos:
        sym, ltp = p["symbol"], ltps.get(p["symbol"])
        if sym.upper() in protected:
            continue  # CORE holding: never sold, not even at the 52-week high
        if sym not in hist or ltp is None:
            continue
        h52 = high_52w(hist[sym], lb)
        with store.conn() as c:
            c.execute("UPDATE positions SET last_price=?, high_52w=?, updated_at=? WHERE symbol=?",
                      (ltp, h52, now_ist().isoformat(), sym))
        reason = should_exit(p, ltp, h52, cfg)
        if reason and broker and not paused:
            if store.orders_today() < cfg["execution"]["max_orders_per_day"]:  # accepted orders only: exits first
                broker.sell(sym, p["qty"], ltp, reason)

    # ---- entries: verified SMA crossover ------------------------------------
    ex = cfg["execution"]
    bought = 0
    if (force or in_window(*ex["entry_window_ist"])) and broker and not paused:
        pos = store.positions()
        held = {p["symbol"] for p in pos}
        slots = cfg["max_positions"] - len(pos)
        fast, slow = cfg["strategy"]["fast_sma"], cfg["strategy"]["slow_sma"]
        age = cfg["verification"]["max_crossover_age_sessions"]
        cands = [s for s in syms if s not in held and s.upper() not in protected and s in hist and len(hist[s]) > slow + 2
                 and find_crossover(hist[s], fast, slow, age) is not None]
        cltp = src.ltp(cands) if cands else {}
        sigs = []
        for s in cands:
            sig = evaluate_entry(s, hist[s], cltp.get(s), cfg, now_ist().date())
            prev = _last_signal(s, sig["date"])
            if prev and prev["action"] in ("BUY",):
                continue
            sig["action"] = "VERIFIED" if sig["verified"] else "REJECTED"
            if not prev or prev["verified"] != int(sig["verified"]):
                store.record_signal(s, sig)
            if sig["verified"]:
                sigs.append(sig)
        sigs.sort(key=lambda x: x["spread_pct"], reverse=True)
        n_verified = len(sigs)
        equity = store.snapshot_equity()
        funds, blocked, note = None, False, ""
        retry_at = store.get_meta("buy_retry_after", "")
        if sigs and slots <= 0:
            note = f" (no free slots: {len(pos)}/{cfg['max_positions']} positions held)"
        elif sigs and retry_at and now_ist().isoformat() < retry_at:
            note = f" (buys on hold until {retry_at[11:16]} after a failed order)"
            blocked, sigs = True, []
        if sigs and slots > 0:
            raw = broker.available_funds()
            funds = None if raw is None else raw - float(ex.get("margin_reserve", 0) or 0)
            if funds is None or funds <= 0:
                why = ("Kite margin could not be read" if funds is None else
                       f"margin exhausted: ₹{max(raw, 0):,.0f} free, reserve ₹{float(ex.get('margin_reserve', 0) or 0):,.0f}")
                _block_buys(why, len(sigs))
                blocked, sigs = True, []
        for sig in sigs:
            if slots <= 0:
                break
            if KILL_SWITCH.exists():  # paused after this scan started
                note, blocked = " (stopped: trading was paused during the scan)", True
                break
            if store.orders_today(include_rejected=True) >= ex["max_orders_per_day"]:
                note = f" (daily order cap {ex['max_orders_per_day']} reached, rejected orders included)"
                break
            ltp = sig["ltp"] or sig["close"]
            cap = min(equity * cfg["per_position_pct"] / 100, ex["max_order_value"])
            alloc = min(funds, cap)
            qty = math.floor(alloc / (ltp * broker.cost_factor))
            if qty < 1:
                if funds < ltp * broker.cost_factor:  # the money is what ran out, not the per-stock limit
                    _block_buys(f"margin exhausted: ₹{funds:,.0f} left can't buy 1 share of {sig['symbol']} @ {ltp:,.2f}",
                                len(sigs) - sigs.index(sig))
                    blocked = True
                    break
                store.log(f"Skip {sig['symbol']}: per-stock limit ₹{cap:,.0f} can't buy 1 share @ {ltp:,.2f}")
                continue
            ok = broker.buy(sig["symbol"], qty, ltp,
                            f"SMA{fast}/{slow} cross {sig['date']} verified ({len(sig['checks'])} checks)", sig["high_52w"])
            sig["action"] = "BUY" if ok else "BUY_FAILED"
            store.record_signal(sig["symbol"], sig)
            if not ok:  # stop here: don't fire the rest of the list at a broker that is refusing orders
                why = getattr(broker, "last_error", "") or f"buy of {sig['symbol']} failed"
                until = (now_ist() + timedelta(minutes=BUY_RETRY_MINUTES)).isoformat(timespec="seconds")
                store.set_meta("buy_retry_after", until)
                _block_buys(f"{why} - next try at {until[11:16]}", len(sigs) - sigs.index(sig) - 1, kind="rejected")
                note = f" (stopped after a failed order; retry at {until[11:16]})"
                blocked = True
                break
            if ok:
                with store.conn() as c:
                    c.execute("UPDATE positions SET cap_class=? WHERE symbol=?",
                              (caps.get(sig["symbol"], "small"), sig["symbol"]))
                slots -= 1
                bought += 1
                funds -= qty * ltp * broker.cost_factor
        store.log(f"Scan: {len(cands)} crossover candidates, {n_verified} verified, {bought} bought{note}.")
        if not blocked and funds is not None:
            if store.get_meta("buy_block", ""):
                store.log("Buys resumed.")
            store.set_meta("buy_block", "")  # money was available and no order failed this scan

    eq = store.snapshot_equity()
    store.set_meta("last_cycle", now_ist().isoformat(timespec="seconds"))
    store.set_meta("data_source", src.name)
    store.set_meta("mode", "live" if isinstance(broker, KiteBroker) else ("paper" if broker else "live-monitor"))
    store.set_meta("universe_size", len(syms))
    store.set_meta("universe_sources", json.dumps(uni["sources"]))
    store.set_meta("last_cycle_secs", round(time.time() - t0, 1))
    return eq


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
        time.sleep((open_dt - now_ist()).total_seconds())
    store.set_meta("engine_state", "running")
    store.log("Trading day started.")
    interval = cfg["execution"]["scan_interval_minutes"] * 60
    while now_ist() < close_dt:
        try:
            try:  # pick up Settings-tab changes at every scan, as the dashboard promises
                cfg = load_config()
            except Exception as e:  # half-edited or broken file: keep the last good settings
                store.log(f"settings.json could not be read ({e}); using the previous settings.", "WARN")
            if is_market_open():
                cycle(cfg)
        except Exception as e:
            store.log(f"Cycle error: {e}\n{traceback.format_exc()[-800:]}", "ERROR")
            if "token" in str(e).lower():
                notify("Kite SMA Algo", "Kite session invalid - open the dashboard and log in.")
        time.sleep(max(30, interval - (time.time() % interval)))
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

"""One scan cycle + the all-day loop launchd starts on weekdays."""
import json
import math
import subprocess
import time
import traceback
from datetime import datetime, timedelta

from . import store
from .broker import PaperBroker, KiteBroker
from .config import KILL_SWITCH, live_enabled, protected_symbols
from .data import get_source, daily_history, KiteData
from .market_hours import now_ist, is_trading_day, is_market_open, in_window, IST, CLOSE, OPEN
from .strategy import evaluate_entry, find_crossover, high_52w, should_exit
from .universe import build_universe


def notify(title, msg):
    try:
        subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{title}"'], timeout=5)
    except Exception:
        pass


def _last_signal(sym, date):
    with store.conn() as c:
        r = c.execute("SELECT verified, action FROM signals WHERE symbol=? AND signal_date=? ORDER BY id DESC LIMIT 1",
                      (sym, date)).fetchone()
        return dict(r) if r else None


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
    uni = build_universe(cfg["universe"]["indices"], cfg["universe"]["refresh_days"], exclude=protected)
    syms = [u["symbol"] for u in uni["symbols"]]
    pos = store.positions()
    held = {p["symbol"] for p in pos}
    hist = daily_history(src, sorted(set(syms) | held))
    lb = cfg["strategy"]["high_lookback_days"]

    # ---- exits: 52-week high ------------------------------------------------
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
            if store.orders_today() < cfg["execution"]["max_orders_per_day"]:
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
        equity = store.snapshot_equity()
        for sig in sigs:
            if slots <= 0:
                break
            if store.orders_today() >= ex["max_orders_per_day"]:
                store.log("Daily order cap reached.", "WARN")
                break
            ltp = sig["ltp"] or sig["close"]
            alloc = min(store.cash(), equity * cfg["per_position_pct"] / 100, ex["max_order_value"])
            qty = math.floor(alloc / (ltp * 1.002))
            if qty < 1:
                store.log(f"Skip {sig['symbol']}: ₹{alloc:.0f} can't buy 1 share @ {ltp:.2f}")
                continue
            ok = broker.buy(sig["symbol"], qty, ltp,
                            f"SMA{fast}/{slow} cross {sig['date']} verified ({len(sig['checks'])} checks)", sig["high_52w"])
            sig["action"] = "BUY" if ok else "BUY_FAILED"
            store.record_signal(sig["symbol"], sig)
            if ok:
                slots -= 1
                bought += 1
        store.log(f"Scan: {len(cands)} crossover candidates, {len(sigs)} verified, {bought} bought.")

    eq = store.snapshot_equity()
    store.set_meta("last_cycle", now_ist().isoformat(timespec="seconds"))
    store.set_meta("data_source", src.name)
    store.set_meta("mode", "live" if isinstance(broker, KiteBroker) else ("paper" if broker else "live-monitor"))
    store.set_meta("universe_size", len(syms))
    store.set_meta("universe_sources", json.dumps(uni["sources"]))
    store.set_meta("last_cycle_secs", round(time.time() - t0, 1))
    return eq


def run_day(cfg):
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

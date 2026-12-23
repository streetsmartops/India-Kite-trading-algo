"""Chart data for the dashboard's Trading view: price, SMA6, SMA30, 52-week high,
crossover points, the algo's trades and the 9 verification checks for one symbol."""
import json

from . import store
from .config import load_config, protected_symbols
from .data import get_source, daily_history
from .market_hours import now_ist
from .strategy import evaluate_entry, high_52w_minutes, profit_target_pct, target_price
from .universe import cap_class, CAP_LABEL


def chart(sym, days=180):
    cfg = load_config()
    st = cfg["strategy"]
    fast, slow, lb = st["fast_sma"], st["slow_sma"], st["high_lookback_days"]
    src = get_source(cfg)
    hist = daily_history(src, [sym])
    if sym not in hist:
        return {"symbol": sym, "error": "no price history available"}
    df = hist[sym].copy()
    df["sma_fast"] = df["close"].rolling(fast).mean()
    df["sma_slow"] = df["close"].rolling(slow).mean()
    df["high_52w"] = df["high"].rolling(lb, min_periods=1).max()
    above = df["sma_fast"] > df["sma_slow"]
    df["cross"] = 0
    df.loc[above & ~above.shift(1, fill_value=False) & df["sma_slow"].notna(), "cross"] = 1   # bullish
    df.loc[~above & above.shift(1, fill_value=False) & df["sma_slow"].notna(), "cross"] = -1  # bearish
    view = df.iloc[-days:]
    rnd = lambda v: None if v != v else round(float(v), 2)
    candles = [{"d": str(i.date()), "o": rnd(r.open), "h": rnd(r.high), "l": rnd(r.low), "c": rnd(r.close),
                "f": rnd(r.sma_fast), "s": rnd(r.sma_slow), "h52": rnd(r.high_52w), "x": int(r.cross)}
               for i, r in view.iterrows()]

    with store.conn() as c:
        trades = [dict(r) for r in c.execute(
            "SELECT ts, side, qty, fill_price, pnl, mode, reason FROM orders WHERE symbol=? AND status='COMPLETE' ORDER BY ts", (sym,))]
        sig = c.execute("SELECT * FROM signals WHERE symbol=? ORDER BY id DESC LIMIT 1", (sym,)).fetchone()
        pos = c.execute("SELECT * FROM positions WHERE symbol=?", (sym,)).fetchone()
    stored = None
    if sig:
        stored = {"seen": sig["ts"], "signal_date": sig["signal_date"], "action": sig["action"],
                  "verified": bool(sig["verified"]), "checks": json.loads(sig["checks"])}
    # Fresh re-evaluation on today's data (no live price -> uses last close)
    fresh = evaluate_entry(sym, hist[sym], None, cfg, now_ist().date())
    return {
        "symbol": sym, "source": src.name, "fast": fast, "slow": slow,
        "protected": sym.upper() in protected_symbols(cfg),
        "candles": candles, "trades": trades,
        "position": dict(pos) if pos else None,
        "cap_class": (dict(pos).get("cap_class") if pos else None) or cap_class(sym),
        "target": (lambda p: {"price": round(target_price(p, cfg), 2), "pct": profit_target_pct(cfg, p.get("cap_class"))}
                   if p and target_price(p, cfg) else None)(dict(pos) if pos else None),
        "sells_at_52w_high": high_52w_minutes(cfg) is not None,
        "signal_at_entry": stored,
        "checks_now": {"verified": fresh["verified"], "checks": fresh["checks"], "date": fresh["date"]},
        "last_bullish_cross": next((c["d"] for c in reversed(candles) if c["x"] == 1), None),
    }

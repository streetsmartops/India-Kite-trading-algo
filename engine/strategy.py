"""Strategy: BUY on a verified 6/30-day SMA bullish crossover. SELL at the profit target for the
stock's market-cap class (large / mid / small). It also sells at the 52-week high,
checked only every 90 minutes (adjustable, or off) to leave room for a breakout.

All signal math uses COMPLETED daily candles only (today's in-progress candle is never used for
the crossover itself); the live price is used only for the verification gates and the exit trigger.
"""
import numpy as np
import pandas as pd


def _sma_numpy(x, n):
    """Independent SMA (cumulative-sum method) used to cross-check the pandas result."""
    c = np.cumsum(np.insert(np.asarray(x, dtype=float), 0, 0.0))
    out = np.full(len(x), np.nan)
    out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def high_52w(df, lookback=252):
    return float(df["high"].iloc[-lookback:].max())


def find_crossover(df, fast=6, slow=30, max_age=1):
    """Return age (0 = on last completed candle) of the most recent bullish crossover, or None.
    Requires the fast SMA to have stayed above the slow SMA since the cross."""
    f = df["close"].rolling(fast).mean()
    s = df["close"].rolling(slow).mean()
    above = (f > s).to_numpy()
    for age in range(0, max_age + 1):
        i = len(df) - 1 - age
        if i < slow:
            return None
        if above[i] and not above[i - 1] and above[i:].all():
            return age
    return None


def evaluate_entry(sym, df, ltp, cfg, today=None):
    """Full signal + verification. Returns a dict with every check and a verified flag."""
    st, vf = cfg["strategy"], cfg["verification"]
    fast, slow, lb = st["fast_sma"], st["slow_sma"], st["high_lookback_days"]
    checks = []

    def chk(name, ok, detail):
        checks.append({"name": name, "pass": bool(ok), "detail": detail})

    n = len(df)
    chk("history", n >= st["min_history_days"], f"{n} completed sessions (need {st['min_history_days']})")
    if n < slow + 2:
        return {"symbol": sym, "verified": False, "checks": checks, "date": "", "close": None,
                "sma_fast": None, "sma_slow": None, "high_52w": None}

    last_date = df.index[-1].date()
    if today is not None:
        stale = (today - last_date).days
        chk("data_fresh", stale <= 4, f"last completed candle {last_date} ({stale}d old)")

    age = find_crossover(df, fast, slow, vf["max_crossover_age_sessions"])
    chk("crossover_confirmed", age is not None,
        f"bullish {fast}/{slow} cross {'%d session(s) ago' % age if age is not None else 'not found'} on closed candles")

    close = df["close"]
    f_pd = close.rolling(fast).mean().iloc[-1]
    s_pd = close.rolling(slow).mean().iloc[-1]
    f_np = _sma_numpy(close.values, fast)[-1]
    s_np = _sma_numpy(close.values, slow)[-1]
    chk("sma_recompute_match", abs(f_pd - f_np) < 1e-6 * max(1, f_pd) and abs(s_pd - s_np) < 1e-6 * max(1, s_pd),
        f"pandas vs numpy SMA agree (fast {f_pd:.2f}, slow {s_pd:.2f})")

    spread = (f_pd / s_pd - 1) * 100
    chk("sma_spread", spread >= vf["min_sma_spread_pct"], f"fast above slow by {spread:.2f}% (min {vf['min_sma_spread_pct']}%)")

    last_close = float(close.iloc[-1])
    if vf.get("require_close_above_slow", True):
        chk("close_above_slow", last_close > s_pd, f"close {last_close:.2f} vs SMA{slow} {s_pd:.2f}")
    if vf.get("require_ltp_above_slow", True) and ltp:
        chk("ltp_above_slow", ltp > s_pd, f"live {ltp:.2f} vs SMA{slow} {s_pd:.2f}")

    turnover_cr = float((df["close"] * df["volume"]).iloc[-20:].mean() / 1e7)
    chk("liquidity", turnover_cr >= vf["min_avg_turnover_cr"], f"20d avg turnover ₹{turnover_cr:.1f} Cr (min {vf['min_avg_turnover_cr']})")

    h52 = high_52w(df, lb)
    px = ltp or last_close
    pct = px / h52 * 100
    chk("headroom_to_52w_high", pct <= vf["max_pct_of_52w_high"],
        f"price is {pct:.1f}% of 52w high {h52:.2f} (max {vf['max_pct_of_52w_high']}%)")

    return {"symbol": sym, "date": str(last_date), "close": last_close, "ltp": ltp,
            "sma_fast": float(f_pd), "sma_slow": float(s_pd), "high_52w": h52, "spread_pct": spread,
            "turnover_cr": turnover_cr, "verified": all(c["pass"] for c in checks), "checks": checks}


DEFAULT_TARGETS = {"large": 4.98, "mid": 9.98, "small": 19.98}


def profit_target_pct(cfg, cap):
    """% gain over the buy price that triggers a sell for this market-cap class (None = off)."""
    t = cfg.get("exit", {}).get("profit_target_pct", DEFAULT_TARGETS)
    v = t.get(cap or "small")
    return float(v) if v not in (None, "", 0) else None


def target_price(position, cfg):
    pct = profit_target_pct(cfg, position.get("cap_class"))
    return None if pct is None else round(position["avg_price"] * (1 + pct / 100), 2)  # to the paisa


DEFAULT_52W_MINUTES = 90


def high_52w_minutes(cfg):
    """Minutes between checks of the 52-week high. 90 when the setting is missing; None = never sell there."""
    v = cfg.get("exit", {}).get("high_52w_check_minutes", DEFAULT_52W_MINUTES)
    return float(v) if v not in (None, "", 0) else None


def should_exit(position, ltp, h52, cfg, check_52w=False):
    """Why this position should be sold at this price, or None. The first match wins:
      1. the profit target for its market-cap class (large/mid/small, % above the buy price)
      2. the 52-week high, only when check_52w is set (the scan sets it every 90 minutes)
      3. the stop-loss, if one is set (off by default)"""
    if ltp is None:
        return None
    tp = target_price(position, cfg)
    if tp is not None and ltp >= tp:
        cap = position.get("cap_class") or "small"
        pct = profit_target_pct(cfg, cap)
        return f"TARGET {cap.upper()}CAP +{pct:g}%: {ltp:.2f} >= {tp:.2f} (bought {position['avg_price']:.2f})"
    if check_52w and ltp >= h52:
        return f"52W_HIGH hit: {ltp:.2f} >= {h52:.2f}"
    sl = stop_loss_pct(cfg)
    if sl and ltp <= position["avg_price"] * (1 - sl / 100):
        return f"STOP_LOSS {sl:g}%: {ltp:.2f}"
    return None


def stop_loss_pct(cfg):
    """% fall from the buy price that sells (None = no stop-loss, the default)."""
    v = cfg.get("execution", {}).get("stop_loss_pct")
    return float(v) if v not in (None, "", 0) else None

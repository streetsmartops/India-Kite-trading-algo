"""Daily-bar backtest of the exact same rules, used for the test run.

Each trading day, in this order:
  1. Sells: a position whose day high reaches the size-class profit target is sold there, or at the open if the
     stock gapped above it. Otherwise, if the day closes at or above the prior 52-week high, it is sold at the
     close. Daily prices can't show the live app's checks every 90 minutes, so this stands in for them.
  2. Buys: crossovers verified on the previous day's close are bought at today's open, strongest first.
  3. With same_day_exit, every stock bought today is sold at today's close ("Exit today's trades"
     used every day). That result is not saved.
  4. The account is valued at today's close.

Size classes use today's NSE index lists for the whole test (a small look-ahead bias).
"""
import json
import math

import pandas as pd

from .broker import delivery_charges
from .config import DATA, protected_symbols
from .strategy import evaluate_entry, high_52w_minutes, profit_target_pct, stop_loss_pct
from .universe import cap_classes

BUY_COST = 1.002  # slippage + buy charges, per rupee, when sizing an order


def run(cfg, hist, start_capital=None, same_day_exit=False):
    """Replay the rules over hist ({symbol: daily OHLCV DataFrame}). Returns the summary, trades and curve."""
    capital = start_capital or cfg["starting_capital"]
    prot = protected_symbols(cfg)  # never bought or sold, here as in live trading (callers drop them too)
    hist = {s: df for s, df in hist.items() if s.upper() not in prot}
    warmup = cfg["strategy"]["min_history_days"]
    dates = sorted(set().union(*[set(df.index) for df in hist.values()]))[warmup:]
    book = {"cash": capital, "pos": {}, "trades": [], "exits_by": {"target": 0}}
    if high_52w_minutes(cfg):
        book["exits_by"]["52w_high"] = 0
    if same_day_exit:
        book["exits_by"]["same_day"] = 0
    if stop_loss_pct(cfg):
        book["exits_by"]["stop_loss"] = 0
    caps = cap_classes()
    curve = []
    for i, day in enumerate(dates):
        _sell_at_exits(cfg, hist, book, day)
        if i > 0 and len(book["pos"]) < cfg["max_positions"]:
            _buy_signals(cfg, hist, book, day, dates[i - 1], caps)
        if same_day_exit:
            _sell_all_at_close(hist, book, day)
        curve.append({"date": str(day.date()), "equity": round(book["cash"] + _market_value(hist, book["pos"], day), 2)})
    res = _summary(cfg, hist, book, curve, capital)
    if not same_day_exit:
        (DATA / "backtest.json").write_text(json.dumps(res, indent=1))
    return res


def _sell(book, sym, day, px, why):
    """Close a position at px and record the trade."""
    p = book["pos"].pop(sym)
    charges = delivery_charges("SELL", px * p["qty"])
    book["cash"] += px * p["qty"] - charges
    book["exits_by"][why] += 1
    book["trades"].append({"symbol": sym, "cap": p["cap"], "exit_reason": why, "entry": p["date"], "exit": str(day.date()),
                           "qty": p["qty"], "entry_px": round(p["px"], 2), "exit_px": round(px, 2),
                           "pnl": round((px - p["px"]) * p["qty"] - charges - p["buy_ch"], 2),
                           "days": (day - pd.Timestamp(p["date"])).days})


def _sell_at_exits(cfg, hist, book, day):
    lookback = cfg["strategy"]["high_lookback_days"]
    for sym in list(book["pos"]):
        df = hist[sym]
        if day not in df.index:
            continue
        j = df.index.get_loc(day)
        row, p = df.iloc[j], book["pos"][sym]
        sl = stop_loss_pct(cfg)
        if sl and row["low"] <= p["px"] * (1 - sl / 100):
            # When a day touches both the stop and a target we can't tell which came first, so assume the
            # stop (the cautious choice). A gap down below the stop is filled at the open.
            _sell(book, sym, day, min(row["open"], p["px"] * (1 - sl / 100)), "stop_loss")
            continue
        if p["target"] is not None and row["high"] >= p["target"]:
            _sell(book, sym, day, max(row["open"], p["target"]), "target")  # gap-up: filled at the open
        elif high_52w_minutes(cfg) and row["close"] >= df["high"].iloc[max(0, j - lookback):j].max():
            _sell(book, sym, day, row["close"], "52w_high")


def _sell_all_at_close(hist, book, day):
    for sym in list(book["pos"]):
        _sell(book, sym, day, float(hist[sym].loc[day, "close"]), "same_day")


def _buy_signals(cfg, hist, book, day, prev, caps):
    """Buy crossovers verified on prev's close at day's open, strongest first, while slots last."""
    st = cfg["strategy"]
    pos = book["pos"]
    equity = book["cash"] + sum(hist[s].loc[:prev]["close"].iloc[-1] * p["qty"] for s, p in pos.items())
    signals = []
    for sym, df in hist.items():
        if sym in pos or day not in df.index or prev not in df.index:
            continue
        past = df.loc[:prev]
        if len(past) < st["min_history_days"]:
            continue
        recent = past["close"].iloc[-st["slow_sma"] - 2:]
        fast, slow = recent.rolling(st["fast_sma"]).mean(), recent.rolling(st["slow_sma"]).mean()
        if not (fast.iloc[-1] > slow.iloc[-1] and fast.iloc[-2] <= slow.iloc[-2]):
            continue  # quick prefilter before the full verification
        sig = evaluate_entry(sym, past.iloc[-(st["high_lookback_days"] + 40):], float(df.loc[day, "open"]), cfg)
        if sig["verified"]:
            signals.append(sig)
    signals.sort(key=lambda x: x["spread_pct"], reverse=True)

    for sig in signals[: cfg["max_positions"] - len(pos)]:
        sym = sig["symbol"]
        px = float(hist[sym].loc[day, "open"])
        budget = min(book["cash"], equity * cfg["per_position_pct"] / 100, cfg["execution"]["max_order_value"])
        qty = math.floor(budget / (px * BUY_COST))
        if qty < 1:
            continue
        charges = delivery_charges("BUY", px * qty)
        book["cash"] -= px * qty + charges
        size = caps.get(sym, "small")
        target_pct = profit_target_pct(cfg, size)
        pos[sym] = {"qty": qty, "px": px, "date": str(day.date()), "buy_ch": charges, "cap": size,
                    "target": None if target_pct is None else px * (1 + target_pct / 100)}


def _market_value(hist, pos, day):
    total = 0
    for sym, p in pos.items():
        past = hist[sym].loc[:day]
        total += (past["close"].iloc[-1] if len(past) else p["px"]) * p["qty"]
    return total


def _max_drawdown(values):
    peak, worst = values[0], 0
    for v in values:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return worst


def _summary(cfg, hist, book, curve, capital):
    st, trades = cfg["strategy"], book["trades"]
    lookback = st["high_lookback_days"]
    still_open = []
    for sym, p in book["pos"].items():
        last = float(hist[sym]["close"].iloc[-1])
        still_open.append({"symbol": sym, "cap": p["cap"], "target_px": round(p["target"], 2) if p["target"] else None,
                           "entry": p["date"], "qty": p["qty"], "entry_px": round(p["px"], 2),
                           "last": round(last, 2), "unrealized": round((last - p["px"]) * p["qty"], 2),
                           "target_52w": round(float(hist[sym]["high"].iloc[-lookback:].max()), 2)
                           if high_52w_minutes(cfg) else None})
    equity = [c["equity"] for c in curve] or [capital]
    wins = [t for t in trades if t["pnl"] > 0]
    return {"start": curve[0]["date"] if curve else None, "end": curve[-1]["date"] if curve else None,
            "starting_capital": capital, "final_equity": equity[-1], "return_pct": round((equity[-1] / capital - 1) * 100, 2),
            "max_drawdown_pct": round(_max_drawdown(equity) * 100, 2), "closed_trades": len(trades),
            "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if trades else None,
            "avg_hold_days": round(sum(t["days"] for t in trades) / len(trades), 1) if trades else None,
            "symbols_tested": len(hist), "exits_by": book["exits_by"],
            "params": {"fast_sma": st["fast_sma"], "slow_sma": st["slow_sma"], "max_positions": cfg["max_positions"],
                       "per_position_pct": cfg["per_position_pct"], "max_order_value": cfg["execution"]["max_order_value"],
                       "indices": cfg["universe"]["indices"],
                       "profit_target_pct": {c: profit_target_pct(cfg, c) for c in ("large", "mid", "small")},
                       "stop_loss_pct": stop_loss_pct(cfg), "high_52w_check_minutes": high_52w_minutes(cfg),
                       "protected_excluded": len(cfg.get("protected_symbols", []))},
            "ran_at": pd.Timestamp.now().isoformat(timespec="minutes"),
            "trades": trades, "open_positions": still_open, "curve": curve}

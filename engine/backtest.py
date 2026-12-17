"""Daily-bar backtest of the exact same rules, used for the test run.
Entry: verified crossover on day d-1's close -> buy at day d open.
Exit : day high reaches the prior-252-session high OR the market-cap profit target
       (large/mid/small % above entry) -> sell at the lower level that was reached, or at the
       open if the stock gapped above it. With same_day_exit, every buy is sold at that day's close
       instead ("Exit today's trades" used every day) and the result is not saved. Cap classes use today's NSE lists (a small look-ahead bias)."""
import json
import math

import pandas as pd

from .broker import delivery_charges
from .config import DATA
from .strategy import evaluate_entry, profit_target_pct
from .universe import cap_classes


def run(cfg, hist, start_capital=None, same_day_exit=False):
    cap = start_capital or cfg["starting_capital"]
    st = cfg["strategy"]
    lb, slow = st["high_lookback_days"], st["slow_sma"]
    dates = sorted(set().union(*[set(df.index) for df in hist.values()]))
    warm = st["min_history_days"]
    dates = dates[warm:]
    cash, pos, trades, curve = cap, {}, [], []
    pct = cfg["per_position_pct"] / 100
    caps = cap_classes()
    exits_by = {"52w_high": 0, "target": 0}
    if same_day_exit:
        exits_by["same_day"] = 0
    for i, d in enumerate(dates):
        # exits
        for s in list(pos):
            df = hist[s]
            if d not in df.index:
                continue
            j = df.index.get_loc(d)
            prior_high = df["high"].iloc[max(0, j - lb):j].max()
            row = df.iloc[j]
            p = pos[s]
            levels = {"52w_high": prior_high}
            if p["target"] is not None:
                levels["target"] = p["target"]
            hit = {k: v for k, v in levels.items() if row["high"] >= v}
            if hit:
                why = min(hit, key=hit.get)          # the lower level is reached first on the way up
                px = max(row["open"], hit[why])      # gap-up: filled at the open
                exits_by[why] += 1
                pos.pop(s)
                ch = delivery_charges("SELL", px * p["qty"])
                pnl = (px - p["px"]) * p["qty"] - ch - p["buy_ch"]
                cash += px * p["qty"] - ch
                trades.append({"symbol": s, "cap": p["cap"], "exit_reason": why, "entry": p["date"], "exit": str(d.date()), "qty": p["qty"],
                               "entry_px": round(p["px"], 2), "exit_px": round(px, 2), "pnl": round(pnl, 2),
                               "days": (d - pd.Timestamp(p["date"])).days})
        # entries: signals on the previous session's close
        if i > 0 and len(pos) < cfg["max_positions"]:
            prev = dates[i - 1]
            mv = sum(hist[s].loc[:prev]["close"].iloc[-1] * p["qty"] for s, p in pos.items())
            equity = cash + mv
            sigs = []
            for s, df in hist.items():
                if s in pos or d not in df.index or prev not in df.index:
                    continue
                sub = df.loc[:prev]
                if len(sub) < warm:
                    continue
                f = sub["close"].iloc[-slow - 2:]
                fs, ss = f.rolling(st["fast_sma"]).mean(), f.rolling(slow).mean()
                if not (fs.iloc[-1] > ss.iloc[-1] and fs.iloc[-2] <= ss.iloc[-2]):
                    continue  # quick prefilter before full verification
                sig = evaluate_entry(s, sub.iloc[-(lb + 40):], float(df.loc[d, "open"]), cfg)
                if sig["verified"]:
                    sigs.append(sig)
            sigs.sort(key=lambda x: x["spread_pct"], reverse=True)
            for sig in sigs[: cfg["max_positions"] - len(pos)]:
                s = sig["symbol"]
                px = float(hist[s].loc[d, "open"])
                alloc = min(cash, equity * pct, cfg["execution"]["max_order_value"])
                qty = math.floor(alloc / (px * 1.002))
                if qty < 1:
                    continue
                ch = delivery_charges("BUY", px * qty)
                cash -= px * qty + ch
                size = caps.get(s, "small")
                tp = profit_target_pct(cfg, size)
                pos[s] = {"qty": qty, "px": px, "date": str(d.date()), "buy_ch": ch, "cap": size,
                          "target": None if tp is None else px * (1 + tp / 100)}
        for s in list(pos) if same_day_exit else ():
            p = pos.pop(s)
            px = float(hist[s].loc[d, "close"])
            ch = delivery_charges("SELL", px * p["qty"])
            cash += px * p["qty"] - ch
            exits_by["same_day"] += 1
            trades.append({"symbol": s, "cap": p["cap"], "exit_reason": "same_day", "entry": p["date"], "exit": p["date"], "qty": p["qty"],
                           "entry_px": round(p["px"], 2), "exit_px": round(px, 2),
                           "pnl": round((px - p["px"]) * p["qty"] - ch - p["buy_ch"], 2), "days": 0})
        mv = 0
        for s, p in pos.items():
            sub = hist[s].loc[:d]
            mv += (sub["close"].iloc[-1] if len(sub) else p["px"]) * p["qty"]
        curve.append({"date": str(d.date()), "equity": round(cash + mv, 2)})
    open_pos = []
    for s, p in pos.items():
        last = float(hist[s]["close"].iloc[-1])
        open_pos.append({"symbol": s, "cap": p["cap"], "target_px": round(p["target"], 2) if p["target"] else None,
                         "entry": p["date"], "qty": p["qty"], "entry_px": round(p["px"], 2),
                         "last": round(last, 2), "unrealized": round((last - p["px"]) * p["qty"], 2),
                         "target_52w": round(float(hist[s]["high"].iloc[-lb:].max()), 2)})
    eq = [c["equity"] for c in curve] or [cap]
    peak, mdd = eq[0], 0
    for v in eq:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    wins = [t for t in trades if t["pnl"] > 0]
    res = {"start": curve[0]["date"] if curve else None, "end": curve[-1]["date"] if curve else None,
           "starting_capital": cap, "final_equity": eq[-1], "return_pct": round((eq[-1] / cap - 1) * 100, 2),
           "max_drawdown_pct": round(mdd * 100, 2), "closed_trades": len(trades),
           "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if trades else None,
           "avg_hold_days": round(sum(t["days"] for t in trades) / len(trades), 1) if trades else None,
           "symbols_tested": len(hist), "exits_by": exits_by,
           "params": {"fast_sma": st["fast_sma"], "slow_sma": st["slow_sma"], "max_positions": cfg["max_positions"],
                      "per_position_pct": cfg["per_position_pct"], "max_order_value": cfg["execution"]["max_order_value"],
                      "indices": cfg["universe"]["indices"],
                      "profit_target_pct": {c: profit_target_pct(cfg, c) for c in ("large", "mid", "small")},
                      "protected_excluded": len(cfg.get("protected_symbols", []))},
           "ran_at": pd.Timestamp.now().isoformat(timespec="minutes"),
           "trades": trades, "open_positions": open_pos, "curve": curve}
    if not same_day_exit:
        (DATA / "backtest.json").write_text(json.dumps(res, indent=1))
    return res

"""Protected stocks: the holdings you bought yourself in Kite and listed in protected_symbols.

Shown on Positions -> Protected stocks. Read-only: nothing here places or changes orders.

- Prices, quantities and average buy prices come from your Kite holdings (settled + T1 shares).
- When Kite isn't logged in, the last good read is shown, with its time.
- Kite doesn't report when you bought a stock, so "held since" is a date you set once per stock.
- One value per day is kept, so the chart of their total value builds up over time.

Files (all in data/, private, git-ignored): protected_holdings.json (last read),
protected_history.json (daily values), protected_since.json (your held-since dates).
"""
import datetime as dt
import json

from .config import DATA, load_config, protected_symbols
from .data import kite_client
from .market_hours import now_ist

SNAP = DATA / "protected_holdings.json"
HISTORY = DATA / "protected_history.json"
SINCE = DATA / "protected_since.json"


def _load(f, default):
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError):
        return default


def _save(f, obj):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1))
    tmp.replace(f)


def _rows(holdings, prot):
    """One row per protected stock you hold, merged across exchanges."""
    rows = {}
    for h in holdings:
        sym = str(h.get("tradingsymbol", "")).upper()
        if sym not in prot:
            continue
        qty = int(h.get("quantity") or 0) + int(h.get("t1_quantity") or 0)
        if qty <= 0:
            continue
        avg, last = float(h.get("average_price") or 0), float(h.get("last_price") or 0)
        close = float(h.get("close_price") or 0) or last
        r = rows.setdefault(sym, {"symbol": sym, "qty": 0, "invested": 0.0, "value": 0.0, "prev_value": 0.0, "last_price": last})
        r["qty"] += qty
        r["invested"] += qty * avg
        r["value"] += qty * last
        r["prev_value"] += qty * close
    out = []
    for r in rows.values():
        r["avg_price"] = r["invested"] / r["qty"]
        r["pnl"] = r["value"] - r["invested"]
        r["pnl_pct"] = r["pnl"] / r["invested"] * 100 if r["invested"] else None
        r["day_change"] = r["value"] - r["prev_value"]
        r["day_change_pct"] = r["day_change"] / r["prev_value"] * 100 if r["prev_value"] else None
        out.append({k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items() if k != "prev_value"})
    return sorted(out, key=lambda r: -r["value"])


def _totals(rows):
    inv, val, day = (sum(r[k] for r in rows) for k in ("invested", "value", "day_change"))
    prev = val - day
    return {"stocks": len(rows), "invested": round(inv, 2), "value": round(val, 2), "pnl": round(val - inv, 2),
            "pnl_pct": round((val - inv) / inv * 100, 2) if inv else None,
            "day_change": round(day, 2), "day_change_pct": round(day / prev * 100, 2) if prev else None}


def read():
    """Everything the Protected stocks tab shows."""
    prot = protected_symbols(load_config())
    k, live, error = kite_client(), False, None
    if k and prot:
        try:
            rows, live = _rows(k.holdings(), prot), True
        except Exception as e:  # keep showing the last good read
            error = f"Kite didn't return your holdings: {e}"
    if live:
        now = now_ist()
        snap = {"as_of": now.isoformat(timespec="seconds"), "rows": rows}
        _save(SNAP, snap)
        hist = _load(HISTORY, {})
        t = _totals(rows)
        hist[now.date().isoformat()] = {"value": t["value"], "invested": t["invested"]}
        _save(HISTORY, hist)
    else:
        snap = _load(SNAP, {"as_of": None, "rows": []})
        snap["rows"] = [r for r in snap["rows"] if r["symbol"] in prot]  # a stock no longer protected drops out

    since, today = _load(SINCE, {}), now_ist().date()
    rows = snap["rows"]
    for r in rows:
        d = since.get(r["symbol"])
        r["held_since"] = d
        r["days_held"] = (today - dt.date.fromisoformat(d)).days if d else None
    held = {r["symbol"] for r in rows}
    return {"live": live, "logged_in": bool(k), "as_of": snap["as_of"], "error": error,
            "protected": sorted(prot), "not_held": sorted(prot - held) if (live or snap["as_of"]) else [],
            "rows": rows, "totals": _totals(rows),
            "history": [{"date": d, **v} for d, v in sorted(_load(HISTORY, {}).items())]}


def set_since(symbol, date):
    """Save (or clear, with an empty date) the date you started holding a protected stock."""
    sym = str(symbol or "").strip().upper()
    if sym not in protected_symbols(load_config()):
        return {"ok": False, "errors": [f"{sym or 'That'} isn't on your protected list."]}
    since = _load(SINCE, {})
    if not date:
        since.pop(sym, None)
    else:
        try:
            d = dt.date.fromisoformat(str(date))
        except ValueError:
            return {"ok": False, "errors": ["Use a date like 2024-03-15."]}
        if d > now_ist().date():
            return {"ok": False, "errors": ["That date is in the future."]}
        since[sym] = d.isoformat()
    _save(SINCE, since)
    return {"ok": True, "symbol": sym, "held_since": since.get(sym)}

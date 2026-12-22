"""Weekly report (HTML + JSON) written to data/reports/. The dashboard lists and renders them."""
import json
from collections import Counter
from datetime import timedelta
from html import escape

from . import store
from .config import REPORTS
from .market_hours import now_ist


def _week_bounds(d):
    start = d - timedelta(days=d.weekday())
    return start, start + timedelta(days=6)


def week_result(eq_start, cap_start, eq_end, cap_end):
    """(capital added, profit, return %) for the week. Capital you add or withdraw is not profit, so it's
    taken out of the change in equity. The return is on the starting equity plus any capital added."""
    added = cap_end - cap_start
    pnl = eq_end - eq_start - added
    base = eq_start + max(added, 0)
    return round(added, 2), round(pnl, 2), round(pnl / base * 100, 2) if base else 0


def weekly_report(cfg, ref_date=None):
    d = ref_date or now_ist().date()
    ws, we = _week_bounds(d)
    yw = f"{d.isocalendar()[0]}-W{d.isocalendar()[1]:02d}"
    with store.conn() as c:
        orders = [dict(r) for r in c.execute(
            "SELECT * FROM orders WHERE substr(ts,1,10) BETWEEN ? AND ? ORDER BY ts", (ws.isoformat(), we.isoformat()))]
        all_sells = [dict(r) for r in c.execute("SELECT pnl FROM orders WHERE side='SELL' AND status='COMPLETE'")]
        sigs = [dict(r) for r in c.execute(
            "SELECT * FROM signals WHERE substr(ts,1,10) BETWEEN ? AND ?", (ws.isoformat(), we.isoformat()))]
        eq = [dict(r) for r in c.execute("SELECT * FROM equity ORDER BY ts")]
    start_cap = float(store.get_meta("starting_capital", cfg["starting_capital"]))
    eq_week = [e for e in eq if ws.isoformat() <= e["ts"][:10] <= we.isoformat()]
    prev = [e for e in eq if e["ts"][:10] < ws.isoformat()]
    if prev:
        eq_start, cap_start = prev[-1]["equity"], prev[-1]["capital"]
    else:  # the first week starts from the capital put in
        eq_start = cap_start = eq_week[0]["capital"] if eq_week else start_cap
    last = eq_week[-1] if eq_week else prev[-1] if prev else {"equity": start_cap, "capital": start_cap}
    eq_end, cap_end = last["equity"], last["capital"]
    added, week_pnl, week_return = week_result(eq_start, cap_start, eq_end, cap_end)
    done = [o for o in orders if o["status"] == "COMPLETE"]
    realized = sum(o["pnl"] or 0 for o in done if o["side"] == "SELL")
    charges = sum(o["charges"] or 0 for o in done)
    wins = [s for s in all_sells if (s["pnl"] or 0) > 0]
    pos = store.positions()
    unreal = sum((p["last_price"] - p["avg_price"]) * p["qty"] for p in pos if p["last_price"])
    rej = Counter()
    for s in sigs:
        if not s["verified"]:
            for ch in json.loads(s["checks"]):
                if not ch["pass"]:
                    rej[ch["name"]] += 1
    data = {
        "week": yw, "from": ws.isoformat(), "to": we.isoformat(), "generated": now_ist().isoformat(timespec="minutes"),
        "mode": store.get_meta("mode", cfg["mode"]), "starting_capital": start_cap,
        "equity_start": round(eq_start, 2), "equity_end": round(eq_end, 2),
        "capital_added": added, "week_pnl": week_pnl, "week_return_pct": week_return,
        "total_return_pct": round((eq_end / cap_end - 1) * 100, 2),
        "realized_week": round(realized, 2), "unrealized": round(unreal, 2), "charges_week": round(charges, 2),
        "buys": sum(1 for o in done if o["side"] == "BUY"), "sells": sum(1 for o in done if o["side"] == "SELL"),
        "failed_orders": sum(1 for o in orders if o["status"] != "COMPLETE"),
        "win_rate_all_time": round(len(wins) / len(all_sells) * 100, 1) if all_sells else None,
        "closed_trades_all_time": len(all_sells),
        "signals_verified": sum(1 for s in sigs if s["verified"]), "signals_rejected": sum(1 for s in sigs if not s["verified"]),
        "top_rejections": rej.most_common(5), "orders": orders, "positions": pos,
    }
    (REPORTS / f"weekly_{yw}.json").write_text(json.dumps(data, indent=1, default=str))
    path = REPORTS / f"weekly_{yw}.html"
    path.write_text(_html(data))
    store.log(f"Weekly report written: {path.name}")
    return path


def _inr(x):
    return "—" if x is None else f"₹{x:,.0f}"


def _html(d):
    rows = "".join(
        f"<tr><td>{escape(o['ts'][:16].replace('T', ' '))}</td><td>{o['side']}</td><td>{escape(o['symbol'])}</td>"
        f"<td class=n>{o['qty']}</td><td class=n>{(o['fill_price'] or o['price'] or 0):,.2f}</td>"
        f"<td class=n>{_inr(o['pnl']) if o['pnl'] is not None else ''}</td><td>{o['status']}</td>"
        f"<td class=r>{escape(o['reason'] or '')}</td></tr>" for o in d["orders"]) or "<tr><td colspan=8>No orders this week</td></tr>"
    prow = "".join(
        f"<tr><td>{escape(p['symbol'])}</td><td class=n>{p['qty']}</td><td class=n>{p['avg_price']:,.2f}</td>"
        f"<td class=n>{(p['last_price'] or 0):,.2f}</td><td class=n>{(p['high_52w'] or 0):,.2f}</td>"
        f"<td class=n>{((p['last_price'] or p['avg_price']) / p['avg_price'] - 1) * 100:+.2f}%</td></tr>"
        for p in d["positions"]) or "<tr><td colspan=6>No open positions</td></tr>"
    rej = ", ".join(f"{escape(k)} ({v})" for k, v in d["top_rejections"]) or "none"
    tiles = [("Equity", _inr(d["equity_end"])), ("Week return", f"{d['week_return_pct']:+.2f}%"),
             ("Since inception", f"{d['total_return_pct']:+.2f}%"), ("Realized (week)", _inr(d["realized_week"])),
             ("Unrealized", _inr(d["unrealized"])), ("Win rate (all-time)",
              f"{d['win_rate_all_time']}%" if d["win_rate_all_time"] is not None else "—")]
    t = "".join(f"<div class=tile><div class=k>{k}</div><div class=v>{v}</div></div>" for k, v in tiles)
    added = d.get("capital_added") or 0
    note = f" · {_inr(abs(added))} capital {'added' if added > 0 else 'withdrawn'}, not counted in the return" if added else ""
    return f"""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Weekly Report {d['week']}</title><style>
:root{{--bg:#f7f7f5;--card:#fff;--ink:#191919;--mut:#666;--line:#e6e6e3}}
@media (prefers-color-scheme:dark){{:root{{--bg:#141414;--card:#1e1e1e;--ink:#efefef;--mut:#9c9c9c;--line:#2e2e2e}}}}
body{{font:14px/1.5 -apple-system,BlinkMacSystemFont,"SF Pro Text",sans-serif;background:var(--bg);color:var(--ink);margin:0;padding:24px}}
h1{{font-size:22px;margin:0}} h2{{font-size:15px;margin:28px 0 8px}} .sub{{color:var(--mut)}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:16px}}
.tile{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}} .k{{color:var(--mut);font-size:12px}} .v{{font-size:20px;font-weight:600}}
table{{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}}
th,td{{padding:7px 10px;border-bottom:1px solid var(--line);text-align:left;font-size:13px}} th{{color:var(--mut);font-weight:500}}
.n{{text-align:right;font-variant-numeric:tabular-nums}} .r{{color:var(--mut);max-width:340px}}
</style></head><body>
<h1>Weekly report · {d['week']}</h1><div class=sub>{d['from']} → {d['to']} · mode <b>{d['mode'].upper()}</b> · generated {d['generated']}{note}</div>
<div class=tiles>{t}</div>
<h2>Signals</h2><div>{d['signals_verified']} verified · {d['signals_rejected']} rejected · top rejection reasons: {rej}</div>
<h2>Orders this week ({d['buys']} buys, {d['sells']} sells, {d['failed_orders']} failed · charges {_inr(d['charges_week'])})</h2>
<table><tr><th>Time</th><th>Side</th><th>Symbol</th><th class=n>Qty</th><th class=n>Price</th><th class=n>P&amp;L</th><th>Status</th><th>Reason</th></tr>{rows}</table>
<h2>Open positions</h2>
<table><tr><th>Symbol</th><th class=n>Qty</th><th class=n>Avg</th><th class=n>Last</th><th class=n>52w high (target)</th><th class=n>Return</th></tr>{prow}</table>
</body></html>"""

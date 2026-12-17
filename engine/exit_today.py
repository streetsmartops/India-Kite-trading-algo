"""Exit today's trades: pause trading, then sell every stock the algo bought today.

Only positions the algo opened today are sold. Older positions, protected holdings and shares you
bought yourself are left alone: in live mode the quantity is also checked against today's positions
in Kite, so if you already sold some by hand it never sells more than is left.

Trading stays paused afterwards until you click Resume. The daily order cap does not apply to this exit.
"""
import secrets
import time

from . import store
from .broker import FINAL, TAG, _book_fill, guard, held_qty, round_tick, tick_for
from .config import KILL_SWITCH, live_enabled, load_config, protected_symbols
from .data import KiteData, get_source, kite_client
from .lock import Busy, order_lock
from .market_hours import is_market_open, now_ist

REASON = "EXIT TODAY (kill switch)"
EXIT_TAG = TAG + "x"
LIMITS_PCT = (0.5, 1.0, 2.0)  # each try may sell this far below the last price
FILL_WAIT = 20                # seconds to wait for fills in each try


def _bought_mode(sym):
    with store.conn() as c:
        r = c.execute("SELECT mode FROM orders WHERE symbol=? AND side='BUY' AND status='COMPLETE' ORDER BY id DESC LIMIT 1",
                      (sym,)).fetchone()
    return r["mode"] if r else None


def _split(cfg):
    """(positions to sell, [symbol + why it is left alone], number of older positions)"""
    today, prot = now_ist().date().isoformat(), protected_symbols(cfg)
    sell, skip, older = [], [], 0
    for p in store.positions():
        if p["entry_date"] != today:
            older += 1
        elif p["symbol"].upper() in prot:
            skip.append({"symbol": p["symbol"], "why": "protected holding, never sold"})
        elif _bought_mode(p["symbol"]) != cfg["mode"]:
            skip.append({"symbol": p["symbol"], "why": "bought with real money, but the app is in paper mode now"
                         if cfg["mode"] != "live" else "a paper trade, not a real one"})
        else:
            sell.append(p)
    return sell, skip, older


def preview():
    cfg = load_config()
    sell, skip, older = _split(cfg)
    blockers = []
    if not sell:
        blockers.append("The algo has bought nothing today that is still held.")
    elif cfg["mode"] == "live":
        if not live_enabled(cfg):
            blockers.append("KITE_LIVE_CONFIRM is not set in .env, so the app may not place real orders. Sell in Kite instead.")
        elif not kite_client():
            blockers.append("Not logged in to Kite today. Log in first, or sell in Kite.")
        if not is_market_open():
            blockers.append("The market is closed (09:15-15:30 IST on trading days). Nothing can be sold now.")
    return {"allowed": not blockers, "blockers": blockers, "mode": cfg["mode"], "older": older, "skip": skip,
            "paused": KILL_SWITCH.exists(),
            "sell": [{"symbol": p["symbol"], "qty": p["qty"], "avg_price": p["avg_price"],
                      "last_price": p["last_price"] or p["avg_price"]} for p in sell]}


def exit_today(confirm_text=""):
    if str(confirm_text).strip().upper() != "EXIT":
        return {"ok": False, "errors": ["Type EXIT to confirm."]}
    p = preview()
    if not p["allowed"]:
        return {"ok": False, "errors": p["blockers"]}
    KILL_SWITCH.touch()  # first: the engine sends nothing new from here on
    store.log(f"EXIT TODAY started by user: trading PAUSED, selling {len(p['sell'])} stock(s) bought today.", "WARN")
    rows = []
    try:
        with order_lock(wait=90):  # let an order already in progress finish and be recorded
            cfg = load_config()
            sell, _, _ = _split(cfg)  # read again: that order may have been one more buy
            src = get_source(cfg)
            if cfg["mode"] != "live":
                _paper(src, sell, rows)
            elif isinstance(src, KiteData):
                _live(src, sell, rows)
            else:
                raise RuntimeError("no Kite connection")
    except Busy:
        return _done(rows, "Another order is still in progress, so nothing was sold. Click Exit again in a minute.")
    except Exception as e:
        return _done(rows, f"Exit stopped early: {e}. Check Kite, then click Exit again to sell what is left.")
    return _done(rows)


def _done(rows, error=None):
    sold = sum(1 for r in rows if r["sold"] and r["sold"] >= r["qty"])
    ok = not error and sold == len(rows)
    msg = f"Exit today: {sold} of {len(rows)} stock(s) fully sold. Trading is PAUSED until you click Resume."
    if error:
        msg = f"{error} Trading is PAUSED until you click Resume."
    store.log(msg + "".join(f" {r['symbol']}: {r['why']}." for r in rows if r.get("why")), "INFO" if ok else "ERROR")
    store.snapshot_equity()
    from .runner import notify
    notify("Kite SMA Algo: exit today", msg)
    return {"ok": ok, "message": msg, "errors": [error] if error else [], "rows": rows, "paused": True}


def _row(p):
    return {"symbol": p["symbol"], "qty": p["qty"], "sold": 0, "value": 0.0, "why": ""}


def _paper(src, sell, rows):
    ltps = src.ltp([p["symbol"] for p in sell])
    for p in sell:
        r = _row(p)
        rows.append(r)
        guard(p["symbol"], "SELL")
        px = ltps.get(p["symbol"]) or p["last_price"]
        fill = round(px * 0.9995, 2)
        _book_fill("paper", p["symbol"], "SELL", p["qty"], px, fill, REASON, "PAPER")
        r.update(sold=p["qty"], value=round(fill * p["qty"], 2))


# ---------- live: send all sells at once, watch them together, retry what did not fill
def _orders(k):
    """Today's orders in Kite by order id, or None if Kite did not answer."""
    try:
        return {o["order_id"]: o for o in k.orders()}
    except Exception:
        return None


def _recorded():
    with store.conn() as c:
        return {r["broker_order_id"] for r in c.execute("SELECT broker_order_id FROM orders WHERE status='COMPLETE'")}


def _book(o, px):
    """Record whatever was filled. Returns the number of shares sold."""
    n = int(o.get("filled_quantity") or 0)
    if n:
        _book_fill("live", o["tradingsymbol"], "SELL", min(n, held_qty(o["tradingsymbol"])), px,
                   float(o["average_price"]), REASON, o["order_id"])
    return n


def _live(src, sell, rows):
    k = src.kite
    before = _orders(k)
    if before is None:
        raise RuntimeError("Kite did not return today's orders")
    # An earlier exit that was cut off after Kite filled the order: record it, don't sell again.
    done = _recorded()
    for oid, o in before.items():
        if str(o.get("tag") or "").startswith(EXIT_TAG) and oid not in done and held_qty(o["tradingsymbol"]):
            if o["status"] not in FINAL:
                raise RuntimeError(f"an earlier exit order for {o['tradingsymbol']} is still open in Kite")
            _book(o, o.get("price"))
    day = {}
    for x in k.positions()["day"]:
        if x["exchange"] == "NSE" and x["product"] == k.PRODUCT_CNC:
            day[x["tradingsymbol"]] = x["quantity"]

    left = {}
    for p in sell:
        sym, have = p["symbol"], held_qty(p["symbol"])
        r = _row(p)
        rows.append(r)
        if not have:
            r.update(sold=p["qty"], why="already sold by an earlier exit, now recorded")
            continue
        n = min(have, max(0, day.get(sym, 0)))
        if n < have:
            r["why"] = f"Kite shows {n} of {have} share(s) left from today, so {have - n} not sold (sold by hand?)"
        if n:
            left[sym] = {"qty": n, "row": r}
    ticks = {}
    for attempt, pct in enumerate(LIMITS_PCT):
        if not left:
            break
        ltps = src.ltp(sorted(left))
        sent = {}
        for sym, x in sorted(left.items()):
            guard(sym, "SELL")
            ltp = ltps.get(sym)
            if not ltp:
                x["row"]["why"] = "no live price from Kite"
                continue
            if sym not in ticks:
                try:
                    ticks[sym] = src.tick_size(sym)
                except Exception:
                    ticks[sym] = None
            px = round_tick(ltp * (1 - pct / 100), ticks[sym] or tick_for(ltp), up=False)
            tag = f"{EXIT_TAG}{secrets.token_hex(5)}"  # unique, and within Kite's 20 characters
            oid = _send(k, sym, x, px, tag)
            if oid:
                sent[oid] = (sym, px)
            else:
                del left[sym]
        _wait(k, sent, FILL_WAIT)
        _settle(k, sent, left, last=attempt == len(LIMITS_PCT) - 1)


def _send(k, sym, x, px, tag):
    from kiteconnect import exceptions as kx
    try:
        return k.place_order(variety=k.VARIETY_REGULAR, exchange=k.EXCHANGE_NSE, tradingsymbol=sym,
                             transaction_type="SELL", quantity=x["qty"], product=k.PRODUCT_CNC,
                             order_type=k.ORDER_TYPE_LIMIT, price=px, validity=k.VALIDITY_DAY, tag=tag)
    except (kx.InputException, kx.OrderException, kx.PermissionException, kx.TokenException) as e:
        _fail(sym, x, px, f"Kite refused the order: {e}")
    except Exception as e:  # no clear answer: the order may have gone through, so look for it by its tag
        for _ in range(5):
            time.sleep(1)
            found = _orders(k)
            if found is not None:
                oid = next((i for i, o in found.items() if o.get("tag") == tag and o["tradingsymbol"] == sym), None)
                if oid:
                    return oid
        _fail(sym, x, px, f"no clear answer from Kite ({e}) - CHECK KITE before trying again")
    return None


def _fail(sym, x, px, why, oid=""):
    x["row"]["why"] = why
    with store.conn() as c:
        c.execute("""INSERT INTO orders(ts,mode,symbol,exchange,side,qty,price,status,broker_order_id,reason)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",
                  (now_ist().isoformat(timespec="seconds"), "live", sym, "NSE", "SELL", x["qty"], px, "REJECTED", oid,
                   f"{REASON} | {why}"))


def _wait(k, sent, seconds):
    """Poll until every order is final or time is up. Returns the last known orders."""
    end, seen = time.monotonic() + seconds, {}
    while sent:
        seen = _orders(k) or seen
        if all(seen.get(i, {}).get("status") in FINAL for i in sent) or time.monotonic() >= end:
            break
        time.sleep(1)
    return seen


def _settle(k, sent, left, last):
    seen = _wait(k, sent, 0)
    for oid in sent:
        if seen.get(oid, {}).get("status") not in FINAL:
            try:
                k.cancel_order(k.VARIETY_REGULAR, oid)
            except Exception:
                pass  # usually: it filled in the meantime
    seen = _wait(k, sent, 10)
    for oid, (sym, px) in sent.items():
        o, x = seen.get(oid, {}), left[sym]
        if o.get("status") not in FINAL:  # never retry while the first order might still fill
            _fail(sym, x, px, "could not confirm the order's final state - CHECK KITE", oid)
            del left[sym]
            continue
        n = _book(o, px)
        x["qty"] -= n
        x["row"]["sold"] += n
        x["row"]["value"] = round(x["row"]["value"] + n * float(o.get("average_price") or 0), 2)
        if x["qty"] <= 0:
            del left[sym]
        elif o["status"] == "REJECTED":
            _fail(sym, x, px, f"rejected: {o.get('status_message')}", oid)
            del left[sym]
        elif last:
            _fail(sym, x, px, f"no buyer within {LIMITS_PCT[-1]:g}% of the last price, {x['qty']} share(s) unsold", oid)

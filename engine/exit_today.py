"""Kill switch: pause trading, then sell every position the algo holds, whenever it was bought,
except protected holdings.

Two buttons run it: "Exit all trades except Protected" at the top of every page (confirm word EXIT, the older
"exit-today" command) and Positions -> "Exit all trades except Protected" (confirm word EXIT ALL). Both sell the same
stocks; the scope argument only picks the confirm word. Until v1.15.0 the top button sold only
today's buys.

Protected holdings and shares you bought yourself are never sold: in live mode each sale is capped at the
smaller of what the algo bought and what Kite shows, so if you already sold some by hand it never sells
more than is left.

Trading stays paused afterwards until you click Resume. The daily order cap does not apply to these exits.

square_off() sells ONE position you pick on the Positions tab, with the same checks and prices. It does
not pause trading, so the next scan can use the money, and it is not counted in the daily order cap
(see store.orders_today).
"""
import secrets
import time

from . import store
from .broker import FINAL, TAG, _book_fill, guard, held_qty, round_tick, tick_for
from .config import KILL_SWITCH, live_enabled, load_config, protected_symbols
from .data import KiteData, get_source, kite_client
from .lock import Busy, order_lock
from .market_hours import is_market_open, now_ist

REASON = "EXIT ALL (kill switch)"
REASONS = {"today": REASON, "all": REASON, "one": store.SQUARE_OFF}
CONFIRM = {"today": "EXIT", "all": "EXIT ALL"}   # "today" = the top button (kept name for older scripts)
NAMES = {"today": "Exit all", "all": "Exit all"}
EXIT_TAG = TAG + "x"
LIMITS_PCT = (0.5, 1.0, 2.0)  # each try may sell this far below the last price
FILL_WAIT = 20                # seconds to wait for fills in each try


def _bought_mode(sym):
    with store.conn() as c:
        r = c.execute("SELECT mode FROM orders WHERE symbol=? AND side='BUY' AND status='COMPLETE' ORDER BY id DESC LIMIT 1",
                      (sym,)).fetchone()
    return r["mode"] if r else None


def _split(cfg, scope="today"):
    """(positions to sell, [symbol + why it is left alone], 0). Every position is sold except protected
    holdings and positions from the other mode (paper vs live). The 0 is kept for older callers."""
    prot = protected_symbols(cfg)
    sell, skip, older = [], [], 0
    for p in store.positions():
        if p["symbol"].upper() in prot:
            skip.append({"symbol": p["symbol"], "why": "protected holding, never sold"})
        elif _bought_mode(p["symbol"]) != cfg["mode"]:
            skip.append({"symbol": p["symbol"], "why": "bought with real money, but the app is in paper mode now"
                         if cfg["mode"] != "live" else "a paper trade, not a real one"})
        else:
            sell.append(p)
    return sell, skip, older


def preview(scope="today"):
    cfg = load_config()
    sell, skip, older = _split(cfg, scope)
    return _preview(cfg, sell, skip, older, scope, "The algo holds no positions it can sell.")


def _preview(cfg, sell, skip, older, scope, nothing):
    blockers = []
    if not sell:
        blockers.append(nothing)
    elif cfg["mode"] == "live":
        if not live_enabled(cfg):
            blockers.append("KITE_LIVE_CONFIRM is not set in .env, so the app may not place real orders. Sell in Kite instead.")
        elif not kite_client():
            blockers.append("Not logged in to Kite today. Log in first, or sell in Kite.")
        if not is_market_open():
            blockers.append("The market is closed (09:15-15:30 IST on trading days). Nothing can be sold now.")
    return {"allowed": not blockers, "blockers": blockers, "mode": cfg["mode"], "older": older, "skip": skip,
            "paused": KILL_SWITCH.exists(), "scope": scope,
            "sell": [{"symbol": p["symbol"], "qty": p["qty"], "avg_price": p["avg_price"], "entry_date": p["entry_date"],
                      "last_price": p["last_price"] or p["avg_price"]} for p in sell]}


def exit_today(confirm_text="", scope="today"):
    if str(confirm_text).strip().upper() != CONFIRM[scope]:
        return {"ok": False, "errors": [f"Type {CONFIRM[scope]} to confirm."]}
    p = preview(scope)
    if not p["allowed"]:
        return {"ok": False, "errors": p["blockers"]}
    KILL_SWITCH.touch()  # first: the engine sends nothing new from here on
    store.log(f"EXIT ALL started by user: trading PAUSED, selling {len(p['sell'])} stock(s) the algo holds.", "WARN")
    rows = []
    try:
        with order_lock(wait=90):  # let an order already in progress finish and be recorded
            cfg = load_config()
            sell, _, _ = _split(cfg, scope)  # read again: that order may have been one more buy
            src = get_source(cfg)
            if cfg["mode"] != "live":
                _paper(src, sell, rows, REASONS[scope])
            elif isinstance(src, KiteData):
                _live(src, sell, rows, scope)
            else:
                raise RuntimeError("no Kite connection")
    except Busy:
        return _done(rows, "Another order is still in progress, so nothing was sold. Click Exit again in a minute.", scope)
    except Exception as e:
        return _done(rows, f"Exit stopped early: {e}. Check Kite, then click Exit again to sell what is left.", scope)
    return _done(rows, scope=scope)


def exit_all(confirm_text=""):
    """Sell every position the algo holds (protected holdings and your own shares excepted)."""
    return exit_today(confirm_text, scope="all")


# ---------- square off one position (Positions -> Open positions)
def _pick(cfg, symbol):
    """The one position to sell, or none, with the reason it can't be sold."""
    sym = str(symbol or "").strip().upper()
    sell, skip, _ = _split(cfg)
    why = next((s["why"] for s in skip if s["symbol"].upper() == sym), "the algo doesn't hold it")
    return [p for p in sell if p["symbol"].upper() == sym], f"{sym or 'This stock'} can't be sold: {why}."


def square_off_preview(symbol):
    cfg = load_config()
    sell, why_not = _pick(cfg, symbol)
    return _preview(cfg, sell, [], 0, "one", why_not)


def square_off(symbol, confirmed=False):
    """Sell one position in full. Trading is not paused: the slot and the money are free for the next scan."""
    if confirmed is not True:
        return {"ok": False, "errors": ["Confirm the sale first."]}
    p = square_off_preview(symbol)
    if not p["allowed"]:
        return {"ok": False, "errors": p["blockers"]}
    sym = p["sell"][0]["symbol"]
    store.log(f"SQUARE OFF started by user: selling {p['sell'][0]['qty']} {sym}.", "WARN")
    rows, error = [], None
    try:
        with order_lock(wait=90):
            cfg = load_config()
            sell, why_not = _pick(cfg, sym)  # read again: a scan may just have sold it
            src = get_source(cfg)
            if not sell:
                error = why_not
            elif cfg["mode"] != "live":
                _paper(src, sell, rows, REASONS["one"])
            elif isinstance(src, KiteData):
                _live(src, sell, rows, "one")
            else:
                raise RuntimeError("no Kite connection")
    except Busy:
        error = "Another order is still in progress, so nothing was sold. Try again in a minute."
    except Exception as e:
        error = f"Square off stopped early: {e}. Check Kite before trying again."
    return _squared_off(sym, rows, error)


def _squared_off(sym, rows, error):
    row = rows[0] if rows else None
    ok = not error and bool(row) and row["sold"] >= row["qty"]
    if error:
        msg = error
    elif ok:
        msg = f"{sym}: all {row['qty']} share(s) sold. "
        msg += "Trading is paused, so nothing new is bought until you click Resume." if KILL_SWITCH.exists() else \
               "The next scan can use the money for another stock."
    else:
        msg = f"{sym}: {row['sold']} of {row['qty']} share(s) sold."
    cap = load_config()["execution"].get("max_orders_per_day")
    if not error and cap:
        msg += f" Orders counted today: {store.orders_today(include_rejected=True)} of {cap}."
    store.log(f"Square off: {msg}" + (f" {row['why']}." if row and row["why"] else ""), "INFO" if ok else "ERROR")
    store.snapshot_equity()
    return {"ok": ok, "message": msg, "errors": [error] if error else [], "rows": rows}


def _done(rows, error=None, scope="today"):
    sold = sum(1 for r in rows if r["sold"] and r["sold"] >= r["qty"])
    ok = not error and sold == len(rows)
    msg = f"{NAMES[scope]}: {sold} of {len(rows)} stock(s) fully sold. Trading is PAUSED until you click Resume."
    if error:
        msg = f"{error} Trading is PAUSED until you click Resume."
    store.log(msg + "".join(f" {r['symbol']}: {r['why']}." for r in rows if r.get("why")), "INFO" if ok else "ERROR")
    store.snapshot_equity()
    from .runner import notify
    notify(f"Kite SMA Algo: {NAMES[scope].lower()}", msg)
    return {"ok": ok, "message": msg, "errors": [error] if error else [], "rows": rows, "paused": True}


def _row(p):
    return {"symbol": p["symbol"], "qty": p["qty"], "sold": 0, "value": 0.0, "why": ""}


def _paper(src, sell, rows, reason=REASON):
    ltps = src.ltp([p["symbol"] for p in sell])
    for p in sell:
        r = _row(p)
        rows.append(r)
        guard(p["symbol"], "SELL")
        px = ltps.get(p["symbol"]) or p["last_price"]
        fill = round(px * 0.9995, 2)
        _book_fill("paper", p["symbol"], "SELL", p["qty"], px, fill, reason, "PAPER")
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


def _book(o, px, reason=REASON):
    """Record whatever was filled. Returns the number of shares sold."""
    n = int(o.get("filled_quantity") or 0)
    if n:
        _book_fill("live", o["tradingsymbol"], "SELL", min(n, held_qty(o["tradingsymbol"])), px,
                   float(o["average_price"]), reason, o["order_id"])
    return n


def _in_kite(k, scope=None):
    """Shares Kite shows you can sell, by symbol: your holdings (settled + T1) plus today's CNC
    positions (today's buys add, today's sells subtract)."""
    have = {}
    for x in k.positions()["day"]:
        if x["exchange"] == "NSE" and x["product"] == k.PRODUCT_CNC:
            have[x["tradingsymbol"]] = x["quantity"]
    for h in k.holdings():
        if h.get("exchange", "NSE") in ("NSE", "BSE"):
            s = h["tradingsymbol"]
            have[s] = have.get(s, 0) + int(h.get("quantity") or 0) + int(h.get("t1_quantity") or 0)
    return have


def _live(src, sell, rows, scope="today"):
    k, reason = src.kite, REASONS[scope]
    before = _orders(k)
    if before is None:
        raise RuntimeError("Kite did not return today's orders")
    # An earlier exit that was cut off after Kite filled the order: record it, don't sell again.
    done, picked = _recorded(), {p["symbol"] for p in sell}
    for oid, o in before.items():
        if scope == "one" and o["tradingsymbol"] not in picked:
            continue  # another stock's order: not part of this sale
        if str(o.get("tag") or "").startswith(EXIT_TAG) and oid not in done and held_qty(o["tradingsymbol"]):
            if o["status"] not in FINAL:
                raise RuntimeError(f"an earlier exit order for {o['tradingsymbol']} is still open in Kite")
            _book(o, o.get("price"), reason)
    day = _in_kite(k, scope)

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
            r["why"] = f"Kite shows {n} of {have} share(s) in your account, so {have - n} not sold (sold by hand?)"
        if n:
            left[sym] = {"qty": n, "row": r}
    ticks = {}
    for attempt, pct in enumerate(LIMITS_PCT):
        if not left:
            break
        prices = _prices(src, sorted(left))
        sent = {}
        for sym, x in sorted(left.items()):
            guard(sym, "SELL")
            ltp, low = prices.get(sym, (None, None))
            if not ltp:
                x["row"]["why"] = "no live price from Kite"
                continue
            if sym not in ticks:
                try:
                    ticks[sym] = src.tick_size(sym)
                except Exception:
                    ticks[sym] = None
            px = _sell_price(ltp, low, pct, ticks[sym] or tick_for(ltp))
            x["at_circuit"] = bool(low) and px <= low
            tag = f"{EXIT_TAG}{secrets.token_hex(5)}"  # unique, and within Kite's 20 characters
            oid = _send(k, sym, x, px, tag, reason)
            if oid:
                sent[oid] = (sym, px)
            else:
                del left[sym]
        _wait(k, sent, FILL_WAIT)
        _settle(k, sent, left, last=attempt == len(LIMITS_PCT) - 1, reason=reason)


def _prices(src, symbols):
    """{symbol: (last price, lower circuit limit)}, both from one Kite quote. If the full quote fails,
    fall back to last prices alone, so a missing limit never stops an exit."""
    try:
        q = src.kite.quote(["NSE:" + s for s in symbols])
        out = {key.split(":", 1)[1]: (v.get("last_price"), v.get("lower_circuit_limit")) for key, v in q.items()}
    except Exception:
        out = {}
    missing = [s for s in symbols if not out.get(s, (None,))[0]]
    if missing:
        out.update({s: (px, None) for s, px in src.ltp(missing).items()})
    return out


def _sell_price(ltp, low, pct, tick):
    """pct below the last price, but never under the lower circuit limit: Kite rejects such orders."""
    px = round_tick(ltp * (1 - pct / 100), tick, up=False)
    return max(px, low) if low else px


def _send(k, sym, x, px, tag, reason=REASON):
    from kiteconnect import exceptions as kx
    try:
        return k.place_order(variety=k.VARIETY_REGULAR, exchange=k.EXCHANGE_NSE, tradingsymbol=sym,
                             transaction_type="SELL", quantity=x["qty"], product=k.PRODUCT_CNC,
                             order_type=k.ORDER_TYPE_LIMIT, price=px, validity=k.VALIDITY_DAY, tag=tag)
    except (kx.InputException, kx.OrderException, kx.PermissionException, kx.TokenException) as e:
        _fail(sym, x, px, f"Kite refused the order: {e}", reason=reason)
    except Exception as e:  # no clear answer: the order may have gone through, so look for it by its tag
        for _ in range(5):
            time.sleep(1)
            found = _orders(k)
            if found is not None:
                oid = next((i for i, o in found.items() if o.get("tag") == tag and o["tradingsymbol"] == sym), None)
                if oid:
                    return oid
        _fail(sym, x, px, f"no clear answer from Kite ({e}) - CHECK KITE before trying again", reason=reason)
    return None


def _fail(sym, x, px, why, oid="", reason=REASON):
    x["row"]["why"] = why
    with store.conn() as c:
        c.execute("""INSERT INTO orders(ts,mode,symbol,exchange,side,qty,price,status,broker_order_id,reason)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",
                  (now_ist().isoformat(timespec="seconds"), "live", sym, "NSE", "SELL", x["qty"], px, "REJECTED", oid,
                   f"{reason} | {why}"))


def _wait(k, sent, seconds):
    """Poll until every order is final or time is up. Returns the last known orders."""
    end, seen = time.monotonic() + seconds, {}
    while sent:
        seen = _orders(k) or seen
        if all(seen.get(i, {}).get("status") in FINAL for i in sent) or time.monotonic() >= end:
            break
        time.sleep(1)
    return seen


def _settle(k, sent, left, last, reason=REASON):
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
            _fail(sym, x, px, "could not confirm the order's final state - CHECK KITE", oid, reason)
            del left[sym]
            continue
        n = _book(o, px, reason)
        x["qty"] -= n
        x["row"]["sold"] += n
        x["row"]["value"] = round(x["row"]["value"] + n * float(o.get("average_price") or 0), 2)
        if x["qty"] <= 0:
            del left[sym]
        elif o["status"] == "REJECTED":
            _fail(sym, x, px, f"rejected: {o.get('status_message')}", oid, reason)
            del left[sym]
        elif last:
            where = "at the lower circuit limit" if x.get("at_circuit") else f"within {LIMITS_PCT[-1]:g}% of the last price"
            _fail(sym, x, px, f"no buyer {where}, {x['qty']} share(s) unsold", oid, reason)

"""Brokers. PaperBroker simulates fills; KiteBroker places real CNC orders via Kite Connect.
KiteBroker is only constructed when settings.json mode == live AND KITE_LIVE_CONFIRM is set (see config.live_enabled)."""
import math
import time

from . import store
from .config import KILL_SWITCH, protected_symbols, ProtectedSymbolError
from .lock import order_lock
from .market_hours import now_ist

TAG = "smaalgo"
FINAL = ("COMPLETE", "REJECTED", "CANCELLED")


def tick_for(price):
    """NSE equity tick-size bands (fallback when the instrument master is unavailable)."""
    for limit, tick in ((250, 0.01), (1000, 0.05), (5000, 0.10), (10000, 0.50), (20000, 1.0)):
        if price < limit:
            return tick
    return 5.0


def round_tick(price, tick, up):
    f = math.ceil if up else math.floor
    return round(f(price / tick) * tick, 2)


def delivery_charges(side, value):
    """Approximate Zerodha equity-delivery charges (₹0 brokerage)."""
    stt = 0.001 * value
    exch = 0.0000297 * value
    sebi = 0.000001 * value
    stamp = 0.00015 * value if side == "BUY" else 0
    gst = 0.18 * (exch + sebi)
    dp = 15.93 if side == "SELL" else 0
    return round(stt + exch + sebi + stamp + gst + dp, 2)


def guard(sym, side):
    """Hard stop: protected CORE holdings are never bought or sold by the algo."""
    if sym.upper() in protected_symbols():
        store.log(f"BLOCKED {side} {sym}: protected CORE holding (settings.json protected_symbols)", "WARN")
        raise ProtectedSymbolError(f"{sym} is protected")


def _book_fill(mode, sym, side, qty, price, fill, reason, broker_id, h52=None):
    value = qty * fill
    charges = delivery_charges(side, value)
    pnl = None
    with store.conn() as c:
        cash = float(c.execute("SELECT value FROM meta WHERE key='cash'").fetchone()["value"])
        if side == "BUY":
            cash -= value + charges
            c.execute("""INSERT INTO positions(symbol,exchange,qty,avg_price,entry_date,high_52w_at_entry,last_price,high_52w,updated_at)
                         VALUES(?,?,?,?,?,?,?,?,?)""",
                      (sym, "NSE", qty, fill, now_ist().date().isoformat(), h52, fill, h52, now_ist().isoformat()))
        else:
            p = c.execute("SELECT * FROM positions WHERE symbol=?", (sym,)).fetchone()
            pnl = round((fill - p["avg_price"]) * qty - charges, 2)
            cash += value - charges
            if qty < p["qty"]:  # partly filled: keep tracking the rest
                c.execute("UPDATE positions SET qty=qty-? WHERE symbol=?", (qty, sym))
            else:
                c.execute("DELETE FROM positions WHERE symbol=?", (sym,))
        c.execute("UPDATE meta SET value=? WHERE key='cash'", (str(round(cash, 2)),))
        c.execute("""INSERT INTO orders(ts,mode,symbol,exchange,side,qty,price,fill_price,charges,status,broker_order_id,reason,pnl)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (now_ist().isoformat(timespec="seconds"), mode, sym, "NSE", side, qty, price, fill, charges,
                   "COMPLETE", broker_id, reason, pnl))
    store.log(f"{mode.upper()} {side} {qty} {sym} @ {fill:.2f} ({reason})")
    return True


def held_qty(sym):
    return next((p["qty"] for p in store.positions() if p["symbol"] == sym), 0)


class PaperBroker:
    mode = "paper"

    def __init__(self, slippage_pct=0.05):
        self.slip = slippage_pct / 100

    cost_factor = 1.002  # slippage + buy charges, per rupee of order value

    def available_funds(self):
        """Paper: the algo's own uninvested cash."""
        return store.cash()

    def buy(self, sym, qty, ltp, reason, h52=None):
        guard(sym, "BUY")
        with order_lock():
            if KILL_SWITCH.exists():
                self.last_error = "trading is paused"
                return False
            return _book_fill("paper", sym, "BUY", qty, ltp, round(ltp * (1 + self.slip), 2), reason, "PAPER", h52)

    def sell(self, sym, qty, ltp, reason):
        guard(sym, "SELL")
        with order_lock():
            if held_qty(sym) < qty:  # sold by "Exit today's trades" while this scan was running
                return False
            return _book_fill("paper", sym, "SELL", qty, ltp, round(ltp * (1 - self.slip), 2), reason, "PAPER")


class KiteBroker:
    mode = "live"

    def __init__(self, kite, data, cfg):
        self.kite, self.data, self.cfg = kite, data, cfg
        self.buf = cfg["execution"]["limit_buffer_pct"] / 100

    def _place(self, sym, side, qty, ltp, reason, h52=None):
        with order_lock():
            if side == "SELL" and held_qty(sym) < qty:  # sold by "Exit today's trades" while this scan was running
                return False
            return self._send(sym, side, qty, ltp, reason, h52)

    def _send(self, sym, side, qty, ltp, reason, h52):
        guard(sym, side)  # checked again right before any real order is sent
        tick = (self.data.tick_size(sym) if hasattr(self.data, "tick_size") else None) or tick_for(ltp)
        px = round_tick(ltp * (1 + self.buf) if side == "BUY" else ltp * (1 - self.buf), tick, up=side == "BUY")
        k = self.kite
        if KILL_SWITCH.exists():  # last look before real money: whatever started this scan, paused means no order
            self.last_error = "trading is paused"
            store.log(f"BLOCKED LIVE {side} {qty} {sym}: trading is paused, nothing sent to Kite.", "WARN")
            return False
        try:
            oid = k.place_order(variety=k.VARIETY_REGULAR, exchange=k.EXCHANGE_NSE, tradingsymbol=sym,
                                transaction_type=side, quantity=qty, product=k.PRODUCT_CNC,
                                order_type=k.ORDER_TYPE_LIMIT, price=px, validity=k.VALIDITY_DAY, tag=TAG)
        except Exception as e:
            self._reject(sym, side, qty, px, f"{reason} | place failed: {e}")
            self.last_error = f"Kite refused the order: {e}"
            return False
        for _ in range(30):  # wait up to ~60s for fill
            time.sleep(2)
            o = self._order(oid)
            if o and o["status"] in FINAL:
                break
        else:
            try:
                k.cancel_order(k.VARIETY_REGULAR, oid)
            except Exception:
                pass
            for _ in range(5):  # it may have filled, fully or partly, just before the cancel
                o = self._order(oid)
                if o and o["status"] in FINAL:
                    break
                time.sleep(1)
        filled = int((o or {}).get("filled_quantity") or 0)
        ok = filled > 0 and _book_fill("live", sym, side, filled, px, float(o["average_price"]), reason, oid, h52)
        if filled < qty:
            if not o or o["status"] not in FINAL:
                why = "could not confirm the order's final state - CHECK IT IN KITE"
            elif o["status"] == "REJECTED":
                why = f"order rejected: {o.get('status_message')}"
            else:
                why = f"{filled} of {qty} filled, the rest cancelled" if filled else f"{sym} not filled in 60s, cancelled"
            self._reject(sym, side, qty - filled, px, f"{reason} | {why}", oid)
            self.last_error = why
        return ok

    def _order(self, oid):
        try:
            return self.kite.order_history(oid)[-1]
        except Exception:  # network blip: ask again
            return None

    def _reject(self, sym, side, qty, px, why, oid=""):
        with store.conn() as c:
            c.execute("""INSERT INTO orders(ts,mode,symbol,exchange,side,qty,price,status,broker_order_id,reason)
                         VALUES(?,?,?,?,?,?,?,?,?,?)""",
                      (now_ist().isoformat(timespec="seconds"), "live", sym, "NSE", side, qty, px, "REJECTED", oid, why))
        store.log(f"LIVE {side} {sym} failed: {why}", "WARN")

    @property
    def cost_factor(self):  # limit price buffer + buy charges, per rupee of order value
        return 1 + self.buf + 0.002

    def available_funds(self):
        """Live: the smaller of the algo's own cash and the free equity margin in your Kite account.
        Returns None if Kite can't be asked (then no buys are made — fail safe)."""
        try:
            m = self.kite.margins("equity")
            free = m.get("net")
            if free is None:
                free = m.get("available", {}).get("live_balance")
            return min(store.cash(), float(free))
        except Exception as e:
            store.log(f"Could not read Kite margin ({e}) - no new buys this scan.", "WARN")
            return None

    def buy(self, sym, qty, ltp, reason, h52=None):
        return self._place(sym, "BUY", qty, ltp, reason, h52)

    def sell(self, sym, qty, ltp, reason):
        return self._place(sym, "SELL", qty, ltp, reason)

"""SQLite state: positions, orders, signals, equity snapshots, heartbeat.
The Node dashboard reads the same file (read-only)."""
import json
import re
import sqlite3
from contextlib import contextmanager

from .config import DB_PATH
from .market_hours import now_ist

SQUARE_OFF = "SQUARE OFF (by you)"  # reason on the orders of a stock you sold yourself on the Positions tab

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS positions (
  symbol TEXT PRIMARY KEY, exchange TEXT, qty INTEGER, avg_price REAL,
  entry_date TEXT, high_52w_at_entry REAL, last_price REAL, high_52w REAL, updated_at TEXT);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, mode TEXT, symbol TEXT, exchange TEXT,
  side TEXT, qty INTEGER, price REAL, fill_price REAL, charges REAL, status TEXT,
  broker_order_id TEXT, reason TEXT, pnl REAL);
CREATE TABLE IF NOT EXISTS signals (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, symbol TEXT, signal_date TEXT,
  close REAL, sma_fast REAL, sma_slow REAL, high_52w REAL, verified INTEGER,
  checks TEXT, action TEXT);
CREATE TABLE IF NOT EXISTS equity (
  ts TEXT PRIMARY KEY, cash REAL, invested REAL, market_value REAL, equity REAL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, level TEXT, msg TEXT);
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init(starting_capital):
    with conn() as c:
        c.executescript(SCHEMA)
        c.execute("PRAGMA journal_mode=WAL")
        if "cap_class" not in {r["name"] for r in c.execute("PRAGMA table_info(positions)")}:
            c.execute("ALTER TABLE positions ADD COLUMN cap_class TEXT")  # large / mid / small, set at buy
        if "capital" not in {r["name"] for r in c.execute("PRAGMA table_info(equity)")}:
            c.execute("ALTER TABLE equity ADD COLUMN capital REAL")  # the algo's capital at that moment
            _fill_capital(c)
        if not c.execute("SELECT 1 FROM meta WHERE key='cash'").fetchone():
            c.execute("INSERT INTO meta VALUES ('cash', ?)", (str(starting_capital),))
            c.execute("INSERT INTO meta VALUES ('starting_capital', ?)", (str(starting_capital),))
            c.execute("INSERT INTO meta VALUES ('inception', ?)", (now_ist().isoformat(),))


def _fill_capital(c):
    """Fill in the capital for equity points saved before the column existed. Each capital change made
    in Settings is in the events log as "Algo capital 20,000 → 50,000"."""
    row = c.execute("SELECT value FROM meta WHERE key='starting_capital'").fetchone()
    if not row:
        return
    c.execute("UPDATE equity SET capital=?", (float(row["value"]),))
    changes = c.execute("SELECT ts, msg FROM events WHERE msg LIKE '%Algo capital %→%' ORDER BY id DESC").fetchall()
    for ch in changes:  # newest first: everything before each change had the older amount
        m = re.search(r"Algo capital ([\d,.]+) → ", ch["msg"])
        if m:
            c.execute("UPDATE equity SET capital=? WHERE ts<?", (float(m[1].replace(",", "")), ch["ts"]))


def get_meta(key, default=None):
    with conn() as c:
        r = c.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default


def set_meta(key, value):
    with conn() as c:
        c.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, str(value)))


def adjust_capital(new_capital):
    """Add or withdraw cash so the algo's capital becomes new_capital. Open positions are untouched."""
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        start = float(c.execute("SELECT value FROM meta WHERE key='starting_capital'").fetchone()["value"])
        cash_ = float(c.execute("SELECT value FROM meta WHERE key='cash'").fetchone()["value"])
        delta = float(new_capital) - start
        if cash_ + delta < 0:
            raise ValueError("not enough uninvested cash to withdraw")
        c.execute("UPDATE meta SET value=? WHERE key='cash'", (str(round(cash_ + delta, 2)),))
        c.execute("UPDATE meta SET value=? WHERE key='starting_capital'", (str(float(new_capital)),))
    return delta


def cash():
    return float(get_meta("cash", 0))


def positions():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM positions ORDER BY entry_date")]


def log(msg, level="INFO"):
    ts = now_ist().isoformat(timespec="seconds")
    print(f"[{ts}] {level} {msg}", flush=True)
    with conn() as c:
        c.execute("INSERT INTO events(ts,level,msg) VALUES(?,?,?)", (ts, level, msg))


def record_signal(sym, sig):
    with conn() as c:
        c.execute("""INSERT INTO signals(ts,symbol,signal_date,close,sma_fast,sma_slow,high_52w,verified,checks,action)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",
                  (now_ist().isoformat(timespec="seconds"), sym, sig["date"], sig["close"], sig["sma_fast"],
                   sig["sma_slow"], sig["high_52w"], int(sig["verified"]), json.dumps(sig["checks"]),
                   sig.get("action", "")))


def signal_seen(sym, signal_date):
    with conn() as c:
        return c.execute("SELECT 1 FROM signals WHERE symbol=? AND signal_date=? AND action IN ('BUY','BUY_FAILED')",
                         (sym, signal_date)).fetchone() is not None


def orders_today(include_rejected=False):
    """Orders today. include_rejected=True counts every order sent (used for the buy cap, so a broker
    that keeps refusing orders can't be hammered); sells use the accepted count so failed buys never
    block an exit. Square-offs you did yourself never count, and neither does today's buy of a stock
    you then squared off in full."""
    with conn() as c:
        rows = c.execute("SELECT symbol, side, qty, status, reason FROM orders WHERE ts LIKE ? ORDER BY id",
                         (now_ist().date().isoformat() + "%",)).fetchall()
    count, bought = 0, {}  # bought: shares still held from today's latest buy of each stock
    for o in rows:
        by_you = (o["reason"] or "").startswith(SQUARE_OFF)
        if not by_you and (include_rejected or o["status"] != "REJECTED"):
            count += 1
        if o["status"] != "COMPLETE":
            continue
        if o["side"] == "BUY":
            bought[o["symbol"]] = o["qty"]
        elif o["symbol"] in bought:
            bought[o["symbol"]] -= o["qty"]
            if bought[o["symbol"]] <= 0:
                del bought[o["symbol"]]
                count -= by_you  # the whole of today's buy was squared off
    return count


def snapshot_equity():
    pos = positions()
    invested = sum(p["qty"] * p["avg_price"] for p in pos)
    mv = sum(p["qty"] * (p["last_price"] or p["avg_price"]) for p in pos)
    c_, capital = cash(), float(get_meta("starting_capital", 0))
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO equity(ts,cash,invested,market_value,equity,capital) VALUES(?,?,?,?,?,?)",
                  (now_ist().isoformat(timespec="minutes"), c_, invested, mv, c_ + mv, capital))
    return c_ + mv

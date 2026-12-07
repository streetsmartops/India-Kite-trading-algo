"""Reset the app: archive the trading history and start fresh with the configured capital.

Guarded three ways:
  1. the feature flag features.allow_reset must be on (it is OFF unless you switch it on);
  2. the word RESET must be typed;
  3. in live mode, refused while the algo holds positions bought with real money, because a
     reset would make the algo forget them and they would never be sold by the algo.

What it does: pauses trading (kill switch), copies data/algo.db to data/archive/, empties the
positions, orders, signals, equity and events tables, resets cash to starting_capital, and
moves old weekly reports to the archive. Settings, protected holdings, the Kite login, the
universe lists and the test-run results are kept. Trading stays paused until you click Resume.
"""
import shutil
import sqlite3
import time

from . import store
from .config import DATA, DB_PATH, KILL_SWITCH, REPORTS, load_config
from .market_hours import now_ist

ARCHIVE = DATA / "archive"
TABLES = ("positions", "orders", "signals", "equity", "events")
KEEP_META = ("mode", "data_source", "universe_size", "universe_sources", "engine_state")


def _flag_on(cfg):
    return bool(cfg.get("features", {}).get("allow_reset", False))


def _live_held(c):
    """Held symbols whose most recent BUY was a real (live) order."""
    out = []
    for r in c.execute("SELECT symbol FROM positions"):
        m = c.execute("SELECT mode FROM orders WHERE symbol=? AND side='BUY' ORDER BY id DESC LIMIT 1",
                      (r["symbol"],)).fetchone()
        if m and m["mode"] == "live":
            out.append(r["symbol"])
    return out


def preview():
    cfg = load_config()
    with store.conn() as c:
        counts = {t: c.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"] for t in TABLES}
        live_held = _live_held(c)
    blockers = []
    if not _flag_on(cfg):
        blockers.append("The 'Reset button' feature flag is off. Switch it on first.")
    if cfg["mode"] == "live" and live_held:
        blockers.append(f"The algo holds {len(live_held)} position(s) bought with real money ({', '.join(live_held)}). "
                        "A reset would make the algo forget them. Wait for them to sell, or sell them in Kite, then reset.")
    return {"allowed": not blockers, "flag": _flag_on(cfg), "blockers": blockers, "counts": counts,
            "mode": cfg["mode"], "cash": store.cash(), "starting_capital": cfg["starting_capital"],
            "reports": len([p for p in REPORTS.glob("*") if p.is_file()])}


def reset(confirm_text=""):
    p = preview()
    if not p["allowed"]:
        return {"ok": False, "errors": p["blockers"]}
    if str(confirm_text).strip().upper() != "RESET":
        return {"ok": False, "errors": ["Type RESET to confirm."]}

    KILL_SWITCH.touch()  # no new orders while (and after) resetting; Resume when ready
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    backup, i = ARCHIVE / f"algo-reset-{ts}.db", 1
    while backup.exists():  # never overwrite an earlier backup
        i += 1; backup = ARCHIVE / f"algo-reset-{ts}-{i}.db"
    src = sqlite3.connect(DB_PATH, timeout=30)
    dst = sqlite3.connect(backup)
    try:
        src.backup(dst)  # consistent copy even while the engine is running
    finally:
        dst.close(); src.close()

    capital = float(load_config()["starting_capital"])
    with store.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        if _live_held(c) and load_config()["mode"] == "live":  # re-check inside the lock
            raise RuntimeError("live positions appeared during reset; nothing changed")
        for t in TABLES:
            c.execute(f"DELETE FROM {t}")
        c.execute("DELETE FROM sqlite_sequence WHERE name IN (%s)" % ",".join("?" * len(TABLES)), TABLES)
        c.execute("DELETE FROM meta WHERE key NOT IN (%s)" % ",".join("?" * len(KEEP_META)), KEEP_META)
        for k, v in (("cash", capital), ("starting_capital", capital), ("inception", now_ist().isoformat())):
            c.execute("INSERT INTO meta VALUES (?, ?)", (k, str(v)))

    moved = 0
    old_reports = [f for f in REPORTS.glob("*") if f.is_file()]
    if old_reports:
        dest = ARCHIVE / backup.name.replace("algo-reset-", "reports-reset-").removesuffix(".db")
        dest.mkdir()
        for f in old_reports:
            shutil.move(str(f), dest / f.name); moved += 1

    msg = (f"App reset from dashboard: {sum(p['counts'].values())} rows archived to {backup.name}"
           f"{f', {moved} report(s) archived' if moved else ''}. Cash ₹{capital:,.0f}. Trading PAUSED: click Resume to start.")
    store.log(msg)
    return {"ok": True, "message": msg, "archive": backup.name, "cash": capital, "paused": True}

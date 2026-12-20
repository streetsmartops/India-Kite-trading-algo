"""Kite Connect health check: is everything set up, and is Kite up and answering?

    .venv/bin/python -W ignore -m engine.cli kite-check          (human-readable)
    .venv/bin/python -W ignore -m engine.cli kite-check --json   (for the dashboard)

Read-only. It never places, modifies or cancels an order.
"""
import json
import os
import time

import requests

from .config import ROOT, TOKEN_FILE, load_env, load_config, live_enabled
from .market_hours import now_ist, is_market_open

PASS, WARN, FAIL, SKIP = "PASS", "WARN", "FAIL", "SKIP"


def run():
    """Every check in order. Returns {"ok", "checked_at", "results": [{check, status, detail, fix}]}."""
    load_env()
    cfg = load_config()
    results = []

    def add(name, status, detail, fix=""):
        results.append({"check": name, "status": status, "detail": detail, "fix": fix})

    _check_kite_reachable(add)
    key = _check_keys(add)
    token = _check_login(add)
    _check_account(add, cfg, _client(key, token))
    _check_public_ip(add)
    _check_mode(add, cfg)
    ok = all(r["status"] in (PASS, WARN) for r in results)
    return {"ok": ok, "checked_at": now_ist().isoformat(timespec="seconds"), "results": results}


def _check_kite_reachable(add):
    try:
        t0 = time.time()
        r = requests.get("https://api.kite.trade", timeout=10)
        ms = int((time.time() - t0) * 1000)
        add("kite_api_reachable", PASS, f"api.kite.trade answered (HTTP {r.status_code}) in {ms} ms")
    except Exception as e:
        add("kite_api_reachable", FAIL, f"cannot reach api.kite.trade: {e}", "Check your internet connection / firewall.")


def _check_keys(add):
    """.env (or environment variables) with the API key and secret. Returns the key, or ""."""
    key, secret = os.environ.get("KITE_API_KEY", ""), os.environ.get("KITE_API_SECRET", "")
    env_exists = (ROOT / ".env").exists()
    if not env_exists and key and secret:
        add("env_file", PASS, "no .env file; using KITE_* environment variables")
    elif not env_exists:
        add("env_file", FAIL, ".env file not found", "Run: cp .env.example .env  then add your API key and secret.")
    else:
        add("env_file", PASS, ".env file found")
    if key and secret:
        add("api_key_secret", PASS, f"API key set ({key[:4]}…{key[-2:]}), secret set ({len(secret)} chars)")
        return key
    missing = [n for n, v in (("KITE_API_KEY", key), ("KITE_API_SECRET", secret)) if not v]
    add("api_key_secret", FAIL, "missing: " + ", ".join(missing),
        "Copy both values from developers.kite.trade → your app, into .env.")
    return ""


def _check_login(add):
    """Today's access token. Returns it, or None if there is none or it has expired."""
    if not TOKEN_FILE.exists():
        add("access_token", FAIL, "no login yet", "Open the dashboard and click 'Log in to Kite'.")
        return None
    tok = json.loads(TOKEN_FILE.read_text())
    fresh = tok.get("date") == now_ist().date().isoformat() or now_ist().hour < 6
    add("access_token", PASS if fresh else FAIL,
        f"token from {tok.get('date')} ({'valid today' if fresh else 'expired — tokens expire ~6 AM IST'})",
        "" if fresh else "Open the dashboard and click 'Log in to Kite'.")
    return tok if fresh else None


def _client(key, token):
    if not (key and token):
        return None
    from kiteconnect import KiteConnect
    kite = KiteConnect(api_key=key)
    kite.set_access_token(token["access_token"])
    return kite


def _check_account(add, cfg, kite):
    """Logged-in calls, all read-only: profile, funds, a live quote, daily candles, holdings."""
    if kite is None:
        for n in ("profile", "funds", "live_quote", "historical_data", "holdings"):
            add(n, SKIP, "needs a valid login first")
        return
    try:
        p = kite.profile()
        add("profile", PASS, f"logged in as {p.get('user_id')} · exchanges: {', '.join(p.get('exchanges', [])[:4])}")
    except Exception as e:
        add("profile", FAIL, str(e), "Log in again from the dashboard. If it persists, regenerate the API secret.")
    try:
        m = kite.margins("equity")
        avail = m.get("available", {}).get("live_balance", m.get("net"))
        need = cfg["starting_capital"]
        st = PASS if avail is not None and avail >= need * 0.2 else WARN
        add("funds", st, f"equity available ₹{avail:,.0f} (algo capital ₹{need:,.0f})",
            "" if st == PASS else "Add funds in Kite, or lower starting_capital in settings.json.")
    except Exception as e:
        add("funds", FAIL, str(e))
    try:
        q = kite.ltp(["NSE:NIFTY 50", "NSE:RELIANCE"])
        n50 = q.get("NSE:NIFTY 50", {}).get("last_price")
        add("live_quote", PASS, f"NIFTY 50 = {n50:,.2f} (market {'open' if is_market_open() else 'closed — last close'})")
    except Exception as e:
        add("live_quote", FAIL, str(e), "Personal plan may lack quotes in some cases; check the plan in the developer console.")
    try:
        frm = now_ist().date().replace(day=1)
        kite.historical_data(256265, frm, now_ist().date(), "day")  # NIFTY 50 index token
        add("historical_data", PASS, "historical candles available (Connect plan)")
    except Exception as e:
        add("historical_data", WARN, f"not available: {str(e)[:80]}",
            "Fine on the free Personal plan — the algo uses Yahoo candles automatically.")
    try:
        h = kite.holdings()
        prot = set(s.upper() for s in cfg.get("protected_symbols", []))
        held_prot = sorted({x["tradingsymbol"] for x in h} & prot)
        add("holdings", PASS, f"{len(h)} holdings readable; protected and held: {', '.join(held_prot) or 'none'}")
    except Exception as e:
        add("holdings", FAIL, str(e))


def _check_public_ip(add):
    """Compare with the static IP registered on the Kite app."""
    try:
        ip = requests.get("https://api.ipify.org", timeout=8).text.strip()
        add("public_ip", PASS, f"this Mac's public IP is {ip}",
            "If Zerodha requires a static IP for API orders, this must match the IP registered on your app.")
    except Exception:
        add("public_ip", WARN, "could not determine public IP")


def _check_mode(add, cfg):
    if cfg.get("mode") != "live":
        add("trading_mode", PASS, "PAPER — no real orders will be placed")
    elif live_enabled(cfg):
        add("trading_mode", PASS, "LIVE — real orders enabled")
    else:
        add("trading_mode", WARN, "settings.json says live but KITE_LIVE_CONFIRM is not set → monitor-only")


def print_report(rep):
    icon = {PASS: "✅", WARN: "⚠️ ", FAIL: "❌", SKIP: "⏭️ "}
    print(f"\nKite Connect health check — {rep['checked_at']}\n")
    for r in rep["results"]:
        print(f"{icon[r['status']]} {r['check']:<20} {r['detail']}")
        if r["fix"] and r["status"] != PASS:
            print(f"   {'':<20} → {r['fix']}")
    print("\nRESULT:", "Kite is UP and the algo is connected ✅" if rep["ok"]
          else "Not fully connected yet — fix the ❌ / ⏭️ items above.")

"""Universe: NSE index constituents, downloaded from niftyindices.com (refreshed weekly).

Default lists:  NIFTY100 (includes all Nifty 50 stocks), NIFTY_MIDCAP150, NIFTY_SMALLCAP250.
Add or remove names in settings.json -> universe.indices. Any symbol in settings.json ->
protected_symbols is removed from the universe (never bought, never sold).
"""
import csv
import io
import json
import os
import time

import requests

from .config import DATA

UDIR = DATA / "universe"
NSE_CSV = {
    "NIFTY50": "ind_nifty50list.csv",                  # default universe (always included from the dashboard)
    "NIFTYNEXT50": "ind_niftynext50list.csv",
    "NIFTY100": "ind_nifty100list.csv",                # = Nifty 50 + Nifty Next 50
    "NIFTY_MIDCAP150": "ind_niftymidcap150list.csv",
    "NIFTY_SMALLCAP250": "ind_niftysmallcap250list.csv",
    "NIFTY_MICROCAP250": "ind_niftymicrocap250_list.csv",
}
DEFAULT_INDICES = ["NIFTY50"]


def index_symbols(name, allow_fetch=True):
    """Symbols in one list, from the local cache (downloads it once if missing)."""
    cache = UDIR / NSE_CSV[name]
    try:
        rows = _read_rows(cache.read_text()) if cache.exists() else (_fetch_index(name) if allow_fetch else [])
    except Exception:
        rows = []
    return [r["Symbol"] for r in rows if r.get("Symbol")]
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"}


def _read_rows(text):
    return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(io.StringIO(text))]


def _fetch_index(name):
    if name not in NSE_CSV:
        raise ValueError(f"Unknown index {name}. Choose from {list(NSE_CSV)}")
    cache = UDIR / NSE_CSV[name]
    try:
        r = requests.get("https://niftyindices.com/IndexConstituent/" + NSE_CSV[name], headers=UA, timeout=20)
        r.raise_for_status()
        cache.write_text(r.text)
    except Exception:
        if not cache.exists():
            raise
    return _read_rows(cache.read_text())


def build_universe(indices, refresh_days=7, force=False, exclude=()):
    indices = list(indices) or DEFAULT_INDICES
    out_file = UDIR / "universe.json"
    excl = {s.upper() for s in exclude}
    if out_file.exists() and not force and time.time() - out_file.stat().st_mtime < refresh_days * 86400:
        uni = json.loads(out_file.read_text())
        if uni.get("indices") == list(indices) and set(uni.get("excluded", [])) == excl:
            return uni
    merged = {}
    for idx in indices:
        for r in _fetch_index(idx):
            sym = r.get("Symbol")
            if not sym or sym.upper() in excl or r.get("Series", "EQ") not in ("EQ", "BE", ""):
                continue
            e = merged.setdefault(sym, {"symbol": sym, "exchange": "NSE", "name": r.get("Company Name", sym),
                                        "industry": r.get("Industry", ""), "isin": r.get("ISIN Code", ""),
                                        "indices": []})
            e["indices"].append(idx)
    uni = {"built_at": time.strftime("%Y-%m-%d %H:%M"), "indices": list(indices), "excluded": sorted(excl),
           "sources": {i: "niftyindices.com" for i in indices},
           "symbols": sorted(merged.values(), key=lambda x: x["symbol"])}
    out_file.write_text(json.dumps(uni, indent=1))
    return uni


# ---- Market-cap class -------------------------------------------------------------------------
# NSE builds these lists from the full-market-cap ranking (aligned with SEBI/AMFI categories):
#   Nifty 100 = ranks 1-100 (large cap) · Midcap 150 = 101-250 · Smallcap 250 = 251-500.
# Anything outside them is treated as small cap. All three lists are used, whatever you scan.
CAP_LISTS = (("NIFTY100", "large"), ("NIFTY_MIDCAP150", "mid"), ("NIFTY_SMALLCAP250", "small"))
CAP_LABEL = {"large": "Large cap", "mid": "Mid cap", "small": "Small cap"}


def cap_classes(refresh_days=7):
    """{symbol: 'large'|'mid'|'small'} — cached in data/universe/cap_classes.json, refreshed weekly."""
    f = UDIR / "cap_classes.json"
    if f.exists() and time.time() - f.stat().st_mtime < refresh_days * 86400:
        return json.loads(f.read_text())
    old = json.loads(f.read_text()) if f.exists() else {}
    out, failed = {}, []
    for idx, cls in CAP_LISTS:
        try:
            rows = [r["Symbol"] for r in _fetch_index(idx) if r.get("Symbol")]
        except Exception:
            rows = []
        if not rows:
            # Keep the last good list for this size class rather than calling all its stocks small-cap.
            failed.append(cls)
            rows = [s for s, c in old.items() if c == cls]
        for sym in rows:
            out.setdefault(sym, cls)
    if not out:
        return old
    f.write_text(json.dumps(out, indent=0, sort_keys=True))
    if failed:  # a partial download: try again in an hour instead of keeping it for refresh_days
        retry = time.time() - refresh_days * 86400 + 3600
        os.utime(f, (retry, retry))
    return out


def cap_class(sym, classes=None):
    return (classes if classes is not None else cap_classes()).get(sym, "small")

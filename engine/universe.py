"""Universe: Nifty 50 + BSE LargeCap / MidCap / SmallCap.

BSE blocks automated downloads of its index constituents, so by default each BSE index
uses the closest NSE-published equivalent (which is freely downloadable):
    BSE_LARGECAP -> NIFTY 100        BSE_MIDCAP -> NIFTY MIDCAP 150
    BSE_SMALLCAP -> NIFTY SMALLCAP 250
To use the exact BSE lists, drop CSVs named bse_largecap.csv / bse_midcap.csv / bse_smallcap.csv
in data/universe/ with a "Symbol" column holding the NSE trading symbol. Those override the proxy.
"""
import csv
import io
import json
import time
from pathlib import Path

import requests

from .config import DATA

UDIR = DATA / "universe"
NSE_CSV = {
    "NIFTY50": "ind_nifty50list.csv",
    "BSE_LARGECAP": "ind_nifty100list.csv",
    "BSE_MIDCAP": "ind_niftymidcap150list.csv",
    "BSE_SMALLCAP": "ind_niftysmallcap250list.csv",
}
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"}


def _read_rows(text):
    return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(io.StringIO(text))]


def _fetch_index(name):
    override = UDIR / f"{name.lower()}.csv"
    if name.startswith("BSE_") and override.exists():
        return _read_rows(override.read_text()), "user-csv"
    cache = UDIR / NSE_CSV[name]
    try:
        r = requests.get("https://niftyindices.com/IndexConstituent/" + NSE_CSV[name], headers=UA, timeout=20)
        r.raise_for_status()
        cache.write_text(r.text)
    except Exception:
        if not cache.exists():
            raise
    return _read_rows(cache.read_text()), ("nse" if name == "NIFTY50" else "nse-proxy")


def build_universe(indices, refresh_days=7, force=False):
    out_file = UDIR / "universe.json"
    if out_file.exists() and not force and time.time() - out_file.stat().st_mtime < refresh_days * 86400:
        return json.loads(out_file.read_text())
    merged = {}
    sources = {}
    for idx in indices:
        rows, src = _fetch_index(idx)
        sources[idx] = src
        for r in rows:
            sym = r.get("Symbol")
            if not sym or r.get("Series", "EQ") not in ("EQ", "BE", ""):
                continue
            e = merged.setdefault(sym, {"symbol": sym, "exchange": "NSE", "name": r.get("Company Name", sym),
                                        "industry": r.get("Industry", ""), "isin": r.get("ISIN Code", ""),
                                        "indices": []})
            e["indices"].append(idx)
    uni = {"built_at": time.strftime("%Y-%m-%d %H:%M"), "sources": sources,
           "symbols": sorted(merged.values(), key=lambda x: x["symbol"])}
    out_file.write_text(json.dumps(uni, indent=1))
    return uni

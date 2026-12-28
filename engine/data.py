"""Market data. Kite Connect when a valid access token exists (historical needs the
Kite Connect historical-data entitlement); otherwise Yahoo Finance (free, ~15 min delayed)."""
import json
import logging
import os
import pickle
import random
import time
from datetime import timedelta

import pandas as pd

from .config import DATA, TOKEN_FILE
from .lock import order_lock
from .market_hours import now_ist, is_market_open

logging.getLogger("yfinance").setLevel(logging.CRITICAL)
CACHE = DATA / "cache"
SAVE_EVERY = 25       # stocks downloaded from Kite between saves
HISTORY_GAP = 0.35    # seconds between requests: Kite allows 3 history requests a second
HISTORY_RETRIES = (1, 3, 6)  # seconds to wait before asking again


def kite_client():
    """Return an authenticated KiteConnect or None."""
    key = os.environ.get("KITE_API_KEY")
    if not key or not TOKEN_FILE.exists():
        return None
    tok = json.loads(TOKEN_FILE.read_text())
    if tok.get("date") != now_ist().date().isoformat() and now_ist().hour >= 6:
        return None  # Kite tokens expire ~6 AM IST daily
    from kiteconnect import KiteConnect
    k = KiteConnect(api_key=key)
    k.set_access_token(tok["access_token"])
    return k


def _strip_partial(df):
    """Drop today's in-progress candle so signals use completed sessions only."""
    if df.empty:
        return df
    today = now_ist().date()
    if df.index[-1].date() == today and (is_market_open() or now_ist().hour < 16):
        return df.iloc[:-1]
    return df


class YahooData:
    name = "yahoo"

    def __init__(self):
        import yfinance as yf
        try:
            yf.set_tz_cache_location(str(CACHE / "yf"))
        except Exception:
            pass
        self.yf = yf

    def history(self, symbols, period="2y", batch=80):
        out = {}
        for i in range(0, len(symbols), batch):
            chunk = symbols[i:i + batch]
            tick = [s + ".NS" for s in chunk]
            for attempt in range(3):
                try:
                    d = self.yf.download(tick, period=period, interval="1d", auto_adjust=False,
                                         progress=False, group_by="ticker", threads=False)
                    break
                except Exception:
                    time.sleep(5 * (attempt + 1))
            else:
                continue
            for s, t in zip(chunk, tick):
                try:
                    df = d[t] if len(tick) > 1 else d
                    df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].dropna()
                    df.index = pd.to_datetime(df.index).tz_localize(None)
                    if len(df):
                        out[s] = df
                except Exception:
                    pass
            time.sleep(1)
        return out

    def ltp(self, symbols):
        if not symbols:
            return {}
        tick = [s + ".NS" for s in symbols]
        d = self.yf.download(tick, period="5d", interval="1m", progress=False, group_by="ticker", threads=False)
        out = {}
        for s, t in zip(symbols, tick):
            try:
                col = (d[t] if len(tick) > 1 else d)["Close"].dropna()
                if len(col):
                    out[s] = float(col.iloc[-1])
            except Exception:
                pass
        return out


class KiteData:
    name = "kite"

    def __init__(self, kite):
        self.kite = kite
        self._tokens = None
        self._yahoo = None

    def tokens(self):
        if self._tokens is None:
            self._tokens = {i["tradingsymbol"]: i for i in self._ask(self.kite.instruments, "NSE")
                            if i["segment"] == "NSE" and i["instrument_type"] == "EQ"}
        return self._tokens

    @staticmethod
    def _ask(request, *args):
        """Send a download request. A slow or busy Kite is asked again; a refusal is not."""
        for wait in (*HISTORY_RETRIES, None):
            try:
                return request(*args)
            except Exception as e:
                text = f"{type(e).__name__} {e}".lower()
                if wait is None or any(w in text for w in ("permission", "insufficient", "token")):
                    raise
                time.sleep(wait)

    def history(self, symbols, period="2y", between=None):
        """between: called after every stock, e.g. to check the prices of the stocks held."""
        days = 800 if period == "2y" else 1100
        frm, to = now_ist().date() - timedelta(days=days), now_ist().date()
        out = {}
        try:
            for s in symbols:
                t = self.tokens().get(s)
                if not t:
                    continue
                asked = time.monotonic()
                rows = self._ask(self.kite.historical_data, t["instrument_token"], frm, to, "day")
                df = pd.DataFrame(rows)
                if not df.empty:
                    df.index = pd.to_datetime(df["date"]).dt.tz_localize(None)
                    out[s] = df[["open", "high", "low", "close", "volume"]]
                time.sleep(max(0, HISTORY_GAP - (time.monotonic() - asked)))
                if between:
                    between()
            return out
        except Exception as e:  # no historical entitlement -> fall back to Yahoo for candles
            if "permission" in str(e).lower() or "insufficient" in str(e).lower():
                self._yahoo = self._yahoo or YahooData()
                return self._yahoo.history(symbols, period)
            raise

    def ltp(self, symbols):
        out = {}
        for i in range(0, len(symbols), 400):
            q = self.kite.ltp(["NSE:" + s for s in symbols[i:i + 400]])
            out.update({k.split(":", 1)[1]: v["last_price"] for k, v in q.items()})
        return out

    def tick_size(self, symbol):
        t = self.tokens().get(symbol)
        return t["tick_size"] if t else None


def get_source(cfg):
    pref = cfg.get("data_source", "auto")
    k = kite_client() if pref in ("auto", "kite") else None
    if k:
        return KiteData(k)
    if pref == "kite":
        raise RuntimeError("data_source=kite but no valid Kite access token. Log in from the dashboard.")
    return YahooData()


def _read(key):
    return pickle.loads(key.read_bytes()) if key.exists() else {}


def _save(key, new, pattern):
    """Add these stocks to the day's file. Several processes may save at once, so merge under a lock."""
    CACHE.mkdir(parents=True, exist_ok=True)
    with order_lock(wait=30, name="history.lock"):
        merged = {**_read(key), **new}
        tmp = key.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps(merged))
        os.replace(tmp, key)  # never leaves a half-written file
        for old in CACHE.glob(pattern):
            if old != key:
                old.unlink()
    return merged


def daily_history(src, symbols, period="2y", use_cache=True, between=None):
    """Completed daily candles, cached once per day per source.

    From Kite, 750 stocks take about 5 minutes, so progress is saved along the way: after an error, or when another
    scan is downloading too, only the stocks still missing are asked for."""
    key = CACHE / f"hist_{src.name}_{period}_{now_ist().date().isoformat()}.pkl"
    pattern = f"hist_{src.name}_{period}_*.pkl"
    cached = _read(key) if use_cache else {}
    missing = [s for s in symbols if s not in cached]
    if missing and isinstance(src, KiteData):
        random.shuffle(missing)  # two scans at once then share the work instead of asking for the same stocks
        while missing:
            part, missing = missing[:SAVE_EVERY], missing[SAVE_EVERY:]
            cached = {**cached, **_save(key, src.history(part, period, between), pattern)}
            missing = [s for s in missing if s not in cached]
    elif missing:
        cached = {**cached, **_save(key, src.history(missing, period), pattern)}
    return {s: _strip_partial(cached[s]) for s in symbols if s in cached}

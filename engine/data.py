"""Market data. Kite Connect when a valid access token exists (historical needs the
Kite Connect historical-data entitlement); otherwise Yahoo Finance (free, ~15 min delayed)."""
import json
import logging
import pickle
import time
from datetime import timedelta

import pandas as pd

from .config import DATA, TOKEN_FILE
from .market_hours import now_ist, is_market_open

logging.getLogger("yfinance").setLevel(logging.CRITICAL)
CACHE = DATA / "cache"


def kite_client():
    """Return an authenticated KiteConnect or None."""
    import os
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
            self._tokens = {i["tradingsymbol"]: i for i in self.kite.instruments("NSE")
                            if i["segment"] == "NSE" and i["instrument_type"] == "EQ"}
        return self._tokens

    def history(self, symbols, period="2y"):
        days = 800 if period == "2y" else 1100
        frm, to = now_ist().date() - timedelta(days=days), now_ist().date()
        out = {}
        try:
            for s in symbols:
                t = self.tokens().get(s)
                if not t:
                    continue
                rows = self.kite.historical_data(t["instrument_token"], frm, to, "day")
                df = pd.DataFrame(rows)
                if df.empty:
                    continue
                df.index = pd.to_datetime(df["date"]).dt.tz_localize(None)
                out[s] = df[["open", "high", "low", "close", "volume"]]
                time.sleep(0.35)  # Kite historical limit: 3 req/s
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


def daily_history(src, symbols, period="2y", use_cache=True):
    """Completed daily candles, cached once per day per source."""
    key = CACHE / f"hist_{src.name}_{period}_{now_ist().date().isoformat()}.pkl"
    cached = pickle.loads(key.read_bytes()) if use_cache and key.exists() else {}
    missing = [s for s in symbols if s not in cached]
    if missing:
        cached.update(src.history(missing, period))
        key.write_bytes(pickle.dumps(cached))
        for old in CACHE.glob(f"hist_{src.name}_{period}_*.pkl"):
            if old != key:
                old.unlink()
    return {s: _strip_partial(cached[s]) for s in symbols if s in cached}

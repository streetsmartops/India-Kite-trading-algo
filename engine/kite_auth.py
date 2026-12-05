"""Daily Kite Connect login. The dashboard opens login_url(); Kite redirects to
http://127.0.0.1:5006/api/kite/callback which calls exchange(request_token)."""
import json
import os

from .config import TOKEN_FILE, load_env
from .market_hours import now_ist


def login_url():
    load_env()
    key = os.environ.get("KITE_API_KEY")
    if not key:
        raise SystemExit("KITE_API_KEY missing in .env")
    return f"https://kite.zerodha.com/connect/login?v=3&api_key={key}"


def exchange(request_token):
    load_env()
    from kiteconnect import KiteConnect
    k = KiteConnect(api_key=os.environ["KITE_API_KEY"])
    sess = k.generate_session(request_token, api_secret=os.environ["KITE_API_SECRET"])
    TOKEN_FILE.write_text(json.dumps({"access_token": sess["access_token"], "user_id": sess.get("user_id"),
                                      "date": now_ist().date().isoformat()}))
    os.chmod(TOKEN_FILE, 0o600)
    return sess.get("user_id")

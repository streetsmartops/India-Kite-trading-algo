"""IST trading calendar for NSE/BSE cash market."""
import json
from datetime import datetime, date, time, timedelta, timezone

from .config import DATA

IST = timezone(timedelta(hours=5, minutes=30))
OPEN, CLOSE = time(9, 15), time(15, 30)

# NSE equity trading holidays (weekday ones). VERIFY each year against
# https://www.nseindia.com/resources/exchange-communication-holidays and edit data/holidays.json.
DEFAULT_HOLIDAYS = [
    "2026-01-26", "2026-03-03", "2026-03-26", "2026-03-31", "2026-04-03", "2026-04-14",
    "2026-05-01", "2026-05-28", "2026-06-26", "2026-09-14", "2026-10-02", "2026-10-20",
    "2026-11-10", "2026-11-24", "2026-12-25",
]


def holidays():
    f = DATA / "holidays.json"
    if not f.exists():
        f.write_text(json.dumps(DEFAULT_HOLIDAYS, indent=2))
    return set(json.loads(f.read_text()))


def now_ist():
    return datetime.now(IST)


def is_trading_day(d: date = None):
    d = d or now_ist().date()
    return d.weekday() < 5 and d.isoformat() not in holidays()


def is_market_open(ts: datetime = None):
    ts = ts or now_ist()
    return is_trading_day(ts.date()) and OPEN <= ts.time() <= CLOSE


def in_window(start: str, end: str, ts: datetime = None):
    ts = ts or now_ist()
    s = time(*map(int, start.split(":")))
    e = time(*map(int, end.split(":")))
    return s <= ts.time() <= e

"""Config + paths. Everything lives under the project folder."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPORTS = DATA / "reports"
LOGS = ROOT / "logs"
DB_PATH = DATA / "algo.db"
KILL_SWITCH = DATA / "PAUSED"          # if this file exists, engine places no new orders
TOKEN_FILE = DATA / "kite_token.json"  # daily access token (expires ~6 AM IST)
LIVE_CONFIRM_PHRASE = "I_ACCEPT_LIVE_TRADING_RISK"

for p in (DATA, REPORTS, LOGS, DATA / "universe", DATA / "cache"):
    p.mkdir(parents=True, exist_ok=True)


def load_env():
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


SETTINGS_FILE = ROOT / "settings.json"            # your private settings (git-ignored)
SETTINGS_TEMPLATE = ROOT / "settings.template.json"  # shared template with help notes


def settings_path():
    """settings.json if you created it; legacy config.json; otherwise the template."""
    for p in (SETTINGS_FILE, ROOT / "config.json", SETTINGS_TEMPLATE):
        if p.exists():
            return p
    raise FileNotFoundError("settings.json not found. Run: cp settings.template.json settings.json")


def load_config(path=None):
    load_env()
    cfg = json.loads((Path(path) if path else settings_path()).read_text())
    cfg.setdefault("protected_symbols", [])
    return cfg


def protected_symbols(cfg=None):
    """CORE holdings the algo must never buy or sell, under any circumstances."""
    cfg = cfg or load_config()
    return {s.strip().upper() for s in cfg.get("protected_symbols", []) if s.strip()}


class ProtectedSymbolError(RuntimeError):
    pass


def live_enabled(cfg):
    """Live orders only when BOTH settings.json mode == live AND the env confirm phrase is set."""
    return cfg.get("mode") == "live" and os.environ.get("KITE_LIVE_CONFIRM") == LIVE_CONFIRM_PHRASE

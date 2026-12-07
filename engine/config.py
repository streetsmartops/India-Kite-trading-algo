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


_FROM_ENV_FILE = set()  # keys this process took from .env (re-read at every scan)


def load_env():
    """Read .env into the environment.

    - Real environment variables win over .env (so you can use either; see docs/kite-setup).
    - Values that came from .env are refreshed on every call, so editing .env (for example
      emptying KITE_LIVE_CONFIRM) reaches the running engine at the next scan.
    - Tolerates a Windows Notepad BOM, CRLF line endings, `export KEY=value` and "quoted" values.
    """
    env_file = ROOT / ".env"
    seen = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:].lstrip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                    v = v[1:-1]
                seen[k] = v
    for k, v in seen.items():
        if k not in os.environ or k in _FROM_ENV_FILE:
            os.environ[k] = v
            _FROM_ENV_FILE.add(k)
    for k in list(_FROM_ENV_FILE - set(seen)):  # line removed from .env
        os.environ.pop(k, None)
        _FROM_ENV_FILE.discard(k)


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

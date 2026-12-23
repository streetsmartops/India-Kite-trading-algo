"""Read, check and save the settings a user may change from the dashboard's Settings tab.

    .venv/bin/python -W ignore -m engine.cli settings-get            -> JSON for the form
    echo '{...}' | .venv/bin/python -W ignore -m engine.cli settings-set   -> check + save

The same rules apply to the dashboard and the command line. `mode` (paper/live) is deliberately
NOT editable here: real-money trading can only be switched on by editing the file and .env.
"""
import json
import os
import re
import shutil
import time

from . import store
from .universe import index_symbols
from .config import (DATA, SETTINGS_FILE, SETTINGS_TEMPLATE, load_config, live_enabled, settings_path)

INDEX_OPTIONS = {
    "NIFTY50": "Nifty 50",
    "NIFTYNEXT50": "Nifty Next 50",
    "NIFTY100": "Nifty 100",
    "NIFTY_MIDCAP150": "Nifty Midcap 150",
    "NIFTY_SMALLCAP250": "Nifty Smallcap 250",
    "NIFTY_MICROCAP250": "Nifty Microcap 250",
}
BASE_INDEX = "NIFTY50"  # the default universe; always included when saved from the dashboard

# Feature flags: each one switches dashboard editing of a group of settings on or off.
# Off = locked: the dashboard (and settings-set) refuses to change those settings; the saved
# values keep being used. Turning a flag on is its own save, so unlocking is always deliberate.
FLAGS = {
    "edit_crossover": ("Crossover settings (fast/slow SMA)", ["fast_sma", "slow_sma"]),
    "edit_universe": ("Universe (index lists)", ["indices"]),
    "edit_protected": ("Protected holdings", ["protected_symbols"]),
    "edit_max_positions": ("Max positions", ["max_positions"]),
    "edit_capital": ("Algo capital", ["starting_capital"]),
    "allow_reset": ("Reset button (archive all trades and start fresh)", []),
    "training_model": ("Training Model tab (view the signal-model project)", []),  # shows a tab; locks nothing
}
# Flags missing from settings.json are on, except these (they stay off until you opt in).
FLAG_DEFAULTS = {"allow_reset": False, "training_model": False}
SYMBOL_RE = re.compile(r"^[A-Z0-9&_-]{1,20}$")
ARCHIVE = DATA / "archive"

# key -> (path in settings.json, label)
FIELDS = {
    "protected_symbols": (("protected_symbols",), "Protected holdings"),
    "starting_capital": (("starting_capital",), "Algo capital"),
    "max_positions": (("max_positions",), "Max positions"),
    "max_orders_per_day": (("execution", "max_orders_per_day"), "Max orders per day"),
    "max_order_value": (("execution", "max_order_value"), "Max order value"),
    "fast_sma": (("strategy", "fast_sma"), "Fast SMA"),
    "slow_sma": (("strategy", "slow_sma"), "Slow SMA"),
    "indices": (("universe", "indices"), "Index lists"),
    "target_large": (("exit", "profit_target_pct", "large"), "Large-cap profit target %"),
    "target_mid": (("exit", "profit_target_pct", "mid"), "Mid-cap profit target %"),
    "target_small": (("exit", "profit_target_pct", "small"), "Small-cap profit target %"),
    "high_52w_check_minutes": (("exit", "high_52w_check_minutes"), "52-week-high check (minutes)"),
    "stop_loss_pct": (("execution", "stop_loss_pct"), "Stop-loss %"),
    **{f: (("features", f), "Feature flag: " + label) for f, (label, _) in FLAGS.items()},
}


def _get(cfg, path):
    from .strategy import DEFAULT_52W_MINUTES, DEFAULT_TARGETS
    if path == ("exit", "high_52w_check_minutes"):  # missing in older files = every 90 minutes
        return cfg.get("exit", {}).get("high_52w_check_minutes", DEFAULT_52W_MINUTES)
    if path[0] == "exit":  # not in older settings files: show the built-in defaults
        return cfg.get("exit", {}).get("profit_target_pct", DEFAULT_TARGETS).get(path[2])
    if path == ("execution", "stop_loss_pct"):  # missing in older files = no stop-loss
        return cfg.get("execution", {}).get("stop_loss_pct")
    if path[0] == "features":  # flags missing from older files = on (editing allowed, as before)
        return bool(cfg.get("features", {}).get(path[1], FLAG_DEFAULTS.get(path[1], True)))
    for k in path:
        cfg = cfg[k]
    return cfg


def _set(cfg, path, value):
    for k in path[:-1]:
        cfg = cfg.setdefault(k, {})
    cfg[path[-1]] = value


def _known_symbols():
    try:
        u = json.loads((DATA / "universe" / "universe.json").read_text())
        return {s["symbol"] for s in u["symbols"]} | set(u.get("excluded", []))
    except Exception:
        return set()


def _account():
    """The algo's own money as the engine tracks it (not the Kite account)."""
    pos = store.positions()
    start = store.get_meta("starting_capital")
    return {
        "capital": (lambda v: int(v) if v == int(v) else v)(float(start)) if start is not None else None,
        "cash": store.cash() if start is not None else None,
        "invested": round(sum(p["qty"] * p["avg_price"] for p in pos), 2),
        "held": sorted(p["symbol"] for p in pos),
    }


def current():
    cfg = load_config()
    vals = {k: _get(cfg, p) for k, (p, _) in FIELDS.items()}
    file_vals = dict(vals)
    acct = _account()
    notes = []
    if acct["capital"] is not None and float(vals["starting_capital"]) != acct["capital"]:
        notes.append(
            f"settings.json says ₹{vals['starting_capital']:,.0f}, but the algo's account is running on "
            f"₹{acct['capital']:,.0f} (capital is only read when the account is first created). "
            f"The form shows ₹{acct['capital']:,.0f}; saving a new amount adds or withdraws the difference.")
        vals["starting_capital"] = acct["capital"]
    return {
        "values": vals,
        "file_values": file_vals,
        "file": settings_path().name,
        "mode": cfg.get("mode"),
        "live_enabled": live_enabled(cfg),
        "account": acct,
        "index_options": INDEX_OPTIONS,
        "base_index": BASE_INDEX,
        "index_symbols": {k: index_symbols(k) for k in INDEX_OPTIONS},
        "flags": {f: {"label": label, "fields": fields} for f, (label, fields) in FLAGS.items()},
        "per_position_pct": cfg.get("per_position_pct"),
        "min_history_days": cfg["strategy"].get("min_history_days", 260),
        "notes": notes,
    }


def _clean(new):
    """Coerce form input into the right types. Returns (values, errors)."""
    out, errs = {}, []

    def num(k, lo, hi, integer=True):
        try:
            v = float(new[k])
            if integer and v != int(v):
                raise ValueError
            v = int(v) if integer else v
        except (KeyError, TypeError, ValueError):
            errs.append(f"{FIELDS[k][1]}: enter a whole number" if integer else f"{FIELDS[k][1]}: enter a number")
            return
        if not lo <= v <= hi:
            errs.append(f"{FIELDS[k][1]} must be between {lo:,} and {hi:,}")
            return
        out[k] = v

    num("starting_capital", 1000, 100_000_000)
    num("max_positions", 1, 20)
    num("max_orders_per_day", 1, 50)
    num("max_order_value", 500, 100_000_000)
    num("fast_sma", 2, 100)
    num("slow_sma", 3, 200)
    for k in ("target_large", "target_mid", "target_small"):
        if new.get(k) in (None, ""):
            out[k] = None  # blank = this target off
        else:
            num(k, 0.5, 100, integer=False)
    if new.get("high_52w_check_minutes") in (None, "", 0):
        out["high_52w_check_minutes"] = None  # never sell at the 52-week high
    else:
        num("high_52w_check_minutes", 5, 360)  # 360 = once a day, at 15:15
    if new.get("stop_loss_pct") in (None, "", 0):
        out["stop_loss_pct"] = None  # no stop-loss (the default)
    else:
        num("stop_loss_pct", 0.5, 90, integer=False)

    prot = new.get("protected_symbols", [])
    if isinstance(prot, str):
        prot = re.split(r"[\s,]+", prot)
    if not isinstance(prot, list):
        errs.append("Protected holdings must be a list of NSE symbols")
        prot = []
    clean = []
    for s in prot:
        s = str(s).strip().upper()
        if not s:
            continue
        if not SYMBOL_RE.match(s):
            errs.append(f"'{s}' is not a valid NSE symbol (letters, digits, & - _ only)")
        elif s not in clean:
            clean.append(s)
    out["protected_symbols"] = clean

    for f in FLAGS:
        v = new.get(f, FLAG_DEFAULTS.get(f, True))
        out[f] = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "yes")

    idx = new.get("indices", [BASE_INDEX])
    if not isinstance(idx, list):
        errs.append("Index lists must be a list")
    else:
        bad = [i for i in idx if i not in INDEX_OPTIONS]
        if bad:
            errs.append("Unknown index list: " + ", ".join(map(str, bad)))
        out["indices"] = [i for i in INDEX_OPTIONS if i in idx or i == BASE_INDEX]  # Nifty 50 always in
    return out, errs


def check(new):
    """Check a proposed change. Returns errors (block saving), warnings (shown), confirmations
    (must be ticked, and in live mode CONFIRM typed) and the list of changes."""
    cur = current()
    old = cur["values"]
    # A request without these fields (a dashboard page opened before the update, or a script) keeps the
    # saved values instead of switching them off.
    new = {**{k: old.get(k) for k in ("stop_loss_pct", "high_52w_check_minutes")}, **new}
    vals, errs = _clean(new)
    if errs:
        return {"ok": False, "errors": errs, "warnings": [], "confirm": [], "changes": [], "values": vals}

    errs = _locked_by_flags(vals, old) + _rule_errors(vals, cur)
    warns = _order_value_warnings(vals, old, cur["per_position_pct"])
    cap_errs, cap_warns = _capital_change(vals, cur["account"], cur["mode"])
    errs += cap_errs
    warns += cap_warns + _effect_warnings(vals, old, cur["account"])
    prot_warns, confirms = _protection_changes(vals, old, cur["account"])
    warns += prot_warns
    if cur["mode"] == "live" and vals.get("stop_loss_pct") is not None and vals.get("stop_loss_pct") != old.get("stop_loss_pct"):
        confirms.append(f"You are in LIVE mode: from the next scan, any position {vals['stop_loss_pct']:g}% or more below "
                        "its buy price gets a real sell order.")
    if cur["mode"] == "live" and _more_money_at_risk(vals, old):
        confirms.append("You are in LIVE mode and this change lets the algo put more real money at risk.")
    return {"ok": not errs, "errors": errs, "warnings": warns, "confirm": confirms,
            "changes": _changes(vals, old, cur["file_values"]), "values": vals, "live": cur["mode"] == "live"}


def _locked_by_flags(vals, old):
    """A locked group can't change. Uses the flags as SAVED (not as submitted), so unlocking takes its
    own save and can't ride along with the change it unlocks."""
    errs = []
    for flag, (label, fields) in FLAGS.items():
        if old.get(flag, True):
            continue
        moved = [FIELDS[k][1] for k in fields if vals.get(k) != old.get(k)]
        if moved:
            errs.append(f"{', '.join(moved)}: locked by the feature flag '{label}'. Turn it on first, then make the change.")
    return errs


def _rule_errors(vals, cur):
    errs = []
    if vals["fast_sma"] >= vals["slow_sma"]:
        errs.append("Fast SMA must be smaller than Slow SMA")
    if vals["slow_sma"] > cur["min_history_days"] - 10:
        errs.append(f"Slow SMA must be at most {cur['min_history_days'] - 10} (history loaded is {cur['min_history_days']} days)")
    if vals["max_order_value"] > vals["starting_capital"]:
        errs.append("Max order value cannot be more than the algo capital")
    return errs


def _order_value_warnings(vals, old, per_position_pct):
    """Only when capital or max order value changed: is the max order value far below or above one stock's share?"""
    if vals["max_order_value"] == old["max_order_value"] and vals["starting_capital"] == old["starting_capital"]:
        return []
    per_stock = vals["starting_capital"] * (per_position_pct or 20) / 100
    if vals["max_order_value"] < per_stock * 0.5:
        return [f"Max order value ₹{vals['max_order_value']:,} is well below the planned ₹{per_stock:,.0f} per stock, "
                "so positions will be smaller than intended."]
    if vals["max_order_value"] > per_stock:
        return [f"Max order value ₹{vals['max_order_value']:,} never limits anything: each buy is already capped at "
                f"{per_position_pct}% of equity (≈ ₹{per_stock:,.0f})."]
    return []


def _capital_change(vals, acct, mode):
    """The algo's account is the source of truth for capital; a change adds or withdraws cash.
    Returns (errors, warnings)."""
    if acct["capital"] is None or vals["starting_capital"] == acct["capital"]:
        return [], []
    delta = vals["starting_capital"] - acct["capital"]
    if acct["cash"] + delta < 0:
        return [f"Can't lower capital by ₹{-delta:,.0f}: only ₹{acct['cash']:,.0f} is uninvested cash "
                f"(₹{acct['invested']:,.0f} is in open positions). The lowest possible now is "
                f"₹{acct['capital'] - acct['cash']:,.0f}."], []
    warns = [f"{'Adds' if delta > 0 else 'Withdraws'} ₹{abs(delta):,.0f} {'to' if delta > 0 else 'from'} the algo's cash "
             f"(₹{acct['cash']:,.0f} → ₹{acct['cash'] + delta:,.0f})."]
    if mode == "live":
        warns.append("Live mode: make sure your Kite account actually has this much free cash.")
    return [], warns


def _effect_warnings(vals, old, acct):
    """What the change will do to positions already held and to the saved test run."""
    warns = []
    if vals["max_positions"] < len(acct["held"]):
        warns.append(f"The algo holds {len(acct['held'])} stocks. Nothing is sold; it simply buys nothing new "
                     f"until fewer than {vals['max_positions']} remain.")
    if vals["fast_sma"] != old["fast_sma"] or vals["slow_sma"] != old["slow_sma"]:
        warns.append("New SMA lengths apply to future buys only. The saved Test run results are now out of date — "
                     "click 'Re-run test run' to see how the new rule would have done.")
    targets = [k for k in ("target_large", "target_mid", "target_small") if vals.get(k) != old.get(k)]
    if targets:
        warns.append("New profit targets apply at the next scan to ALL open positions (each keeps the size class it had "
                     "when bought). A position already above its new target is sold at that scan.")
    exits = targets + [k for k in ("high_52w_check_minutes", "stop_loss_pct") if vals.get(k) != old.get(k)]
    if exits and any(vals.get(k) is None for k in ("target_large", "target_mid", "target_small")):
        others = [name for on, name in ((vals["high_52w_check_minutes"], "the 52-week high"),
                                        (vals.get("stop_loss_pct") is not None, "the stop-loss")) if on]
        warns.append("A blank target switches it off: those stocks are sold only at " + " or ".join(others) + "." if others else
                     "A blank target switches it off, and nothing else sells those stocks: they are held until you "
                     "sell them yourself.")
    every = vals["high_52w_check_minutes"]
    if every != old.get("high_52w_check_minutes"):
        warns.append(f"Every {every} minutes from 09:15, open positions at or above their 52-week high are sold. If a "
                     "check time has already passed today, the next scan does it." if every else
                     "Positions are no longer sold at their 52-week high, only at their profit target"
                     + (" or stop-loss." if vals.get("stop_loss_pct") is not None else "."))
    if vals.get("stop_loss_pct") != old.get("stop_loss_pct"):
        if vals.get("stop_loss_pct") is None:
            warns.append("No stop-loss: open positions are sold only on the way up (see Sell targets), "
                         "however far they fall.")
        else:
            warns.append(f"The stop-loss applies at the next scan to ALL open positions the algo bought: any already "
                         f"{vals['stop_loss_pct']:g}% or more below its buy price is sold at that scan. Protected "
                         "holdings are never sold. Try the level on the Test run tab first: in past test runs, tight "
                         "stop-losses lost money.")
    if vals["indices"] != old["indices"]:
        warns.append("The stock list is rebuilt at the next scan (needs internet). Stocks the algo already holds "
                     "keep their sell rules even if their index is removed.")
    return warns


def _protection_changes(vals, old, acct):
    """Returns (warnings, confirmations) for stocks added to or removed from protection."""
    warns, confirms = [], []
    known = _known_symbols()
    for s in _added(vals, old):
        if known and s not in known:
            warns.append(f"{s} isn't in the scanned index lists. That's fine if it's outside them — but check the spelling.")
        if s in acct["held"]:
            confirms.append(f"The algo currently holds {s}. Protecting it means the algo will NEVER sell it, "
                            "at any price.")
    for s in _removed(vals, old):
        confirms.append(f"Removing {s} from protection: the algo may BUY {s} on a crossover and later sell those "
                        "algo-bought shares. (It never sells shares it didn't buy.)")
    return warns, confirms


def _added(vals, old):
    return [s for s in vals["protected_symbols"] if s not in old["protected_symbols"]]


def _removed(vals, old):
    return [s for s in old["protected_symbols"] if s not in vals["protected_symbols"]]


def _more_money_at_risk(vals, old):
    return (vals["starting_capital"] > old["starting_capital"] or vals["max_positions"] > old["max_positions"]
            or vals["max_orders_per_day"] > old["max_orders_per_day"]
            or vals["max_order_value"] > old["max_order_value"] or bool(_removed(vals, old)))


def _changes(vals, old, file_vals):
    """Fields that differ from the form or from the file, so a hand-edited capital is reconciled too."""
    changes = []
    for k, (_, label) in FIELDS.items():
        if vals.get(k) != file_vals.get(k) or vals.get(k) != old.get(k):
            ch = {"key": k, "label": label, "from": old.get(k), "to": vals.get(k)}
            if k == "starting_capital" and vals[k] == old[k]:
                ch["note"] = f"settings.json is corrected from ₹{file_vals[k]:,} to match the algo's account"
            changes.append(ch)
    return changes


def _show(v):
    """A setting's value as the change log shows it."""
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, list):
        return ", ".join(v)
    if isinstance(v, (int, float)):
        return f"{v:,}"
    return "off" if v is None else str(v)


def save(new, confirmed=False, confirm_text=""):
    res = check(new)
    if not res["ok"]:
        return res
    if not res["changes"]:
        return {**res, "saved": False, "message": "Nothing changed."}
    if res["confirm"] and not confirmed:
        return {**res, "ok": False, "needs_confirm": True}
    if res["live"] and res["confirm"] and confirm_text.strip().upper() != "CONFIRM":
        return {**res, "ok": False, "needs_confirm": True, "errors": ["Type CONFIRM to save a live-mode change"]}

    src = settings_path()
    raw = json.loads(src.read_text())          # keeps _help notes and every other setting
    if "features" not in raw:
        tplf = json.loads(SETTINGS_TEMPLATE.read_text())["features"]
        keys = list(raw)
        anchor = "_help_protected_symbols" if "_help_protected_symbols" in keys else "protected_symbols"
        pos = keys.index(anchor) if anchor in keys else 0
        raw = {**{k: raw[k] for k in keys[:pos]}, "_help_features": json.loads(SETTINGS_TEMPLATE.read_text())["_help_features"],
               **{k: raw[k] for k in keys[pos:]}}
        keys = list(raw); pos += 1
        raw = {**{k: raw[k] for k in keys[:pos]}, "features": tplf, **{k: raw[k] for k in keys[pos:]}}
    if "exit" not in raw:                       # older file: add the section with its help note
        tpl = json.loads(SETTINGS_TEMPLATE.read_text())
        raw = {**{k: v for k, v in raw.items() if k != "universe"}, "exit": tpl["exit"],
               **({"universe": raw["universe"]} if "universe" in raw else {})}
    for k, (path, _) in FIELDS.items():
        _set(raw, path, res["values"][k])

    ARCHIVE.mkdir(parents=True, exist_ok=True)
    if src != SETTINGS_TEMPLATE:
        shutil.copy2(src, ARCHIVE / f"{src.stem}-{time.strftime('%Y%m%d-%H%M%S')}.json")
    tmp = SETTINGS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, SETTINGS_FILE)              # atomic: the engine never sees a half-written file

    cap = next((c for c in res["changes"] if c["key"] == "starting_capital"), None)
    if cap and store.get_meta("starting_capital") is not None:
        store.adjust_capital(res["values"]["starting_capital"])

    summary = "; ".join(f"{c['label']} {_show(c['from']) or '—'} → {_show(c['to']) or '—'}" for c in res["changes"])
    store.log("Settings changed from dashboard: " + summary)
    return {**res, "saved": True, "message": "Saved. Applies at the next scan (within 5 minutes).", "summary": summary}

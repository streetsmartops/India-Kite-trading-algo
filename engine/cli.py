"""Command line entry point:  .venv/bin/python -m engine.cli <command>

  scan [--force]     run one cycle now (--force ignores the entry time window)
  run-day            the weekday loop launchd starts at 09:10 IST
  report             write this week's report
  backtest [years]   historical test of the same rules on the full universe
                     (add --exit-same-day: what if every buy had been sold at that day's close; not saved)
  universe           refresh and print the universe
  login-url          print the Kite login URL
  exchange-token T   swap a Kite request_token for today's access token
  pause | resume     kill switch for new orders
  exit-today         pause, then sell every algo position except protected (asks you to type EXIT; same as exit-all)
  exit-today-preview JSON: what exit-today would sell, and anything blocking it
  exit-all           pause, then sell EVERY position the algo holds (asks you to type EXIT ALL)
  exit-all-preview   JSON: what exit-all would sell, and anything blocking it
  square-off-preview SYMBOL   JSON: one position, and anything that stops it being sold
  square-off SYMBOL  sell ONE position in full, without pausing trading (asks you to type its symbol)
  protected          JSON: your protected stocks from Kite holdings (read-only; Positions -> Protected stocks)
  protected-since    set a protected stock's held-since date (JSON on stdin: {"symbol", "date"})
  status             print state as JSON
  chart SYMBOL       JSON chart data for the Trading view
  settings           check settings.json for mistakes and show what the algo will use
  settings-get       JSON of the dashboard-editable settings
  settings-set       read JSON on stdin {"values":{...},"confirmed":bool,"confirm_text":""}; check + save
  settings-check     same input, check only (nothing saved)
  reset-preview      JSON: what a reset would archive, and anything blocking it
  reset              read JSON on stdin {"confirm_text":"RESET"}; archive trades and start fresh (feature flag allow_reset)
  kite-check [--json] verify Kite Connect setup and that Kite is up (read-only)
"""
import json
import os
import subprocess
import sys

if os.name == "nt" and not sys.flags.utf8_mode and __name__ == "__main__":
    # Windows reads files as cp1252 by default, but settings.json and .env are UTF-8 (the ₹ sign).
    # Run this same command again in Python's UTF-8 mode. The installer and dashboard set
    # PYTHONUTF8=1, so this only happens for commands typed by hand without it.
    sys.exit(subprocess.run([sys.executable, "-X", "utf8", "-W", "ignore", "-m", "engine.cli", *sys.argv[1:]]).returncode)

from . import store
from .config import load_config, KILL_SWITCH, live_enabled


def settings_check():
    """Friendly validation of settings.json for beginners."""
    from .config import settings_path, SETTINGS_FILE, SETTINGS_TEMPLATE
    p = settings_path()
    print(f"Settings file in use: {p.name}")
    if p == SETTINGS_TEMPLATE:
        print("⚠️  You have no settings.json yet - using the template. Create yours with:\n   cp settings.template.json settings.json")
    try:
        cfg = json.loads(p.read_text())
    except json.JSONDecodeError as e:
        line = p.read_text().splitlines()[e.lineno - 1] if e.lineno else ""
        print(f"❌ {p.name} is not valid JSON: {e.msg} at line {e.lineno}, column {e.colno}\n   >> {line.strip()}")
        print("   Common causes: a missing comma between lines, a comma after the last item, or missing \"quotes\".")
        return 1
    tpl = json.loads(SETTINGS_TEMPLATE.read_text())
    problems = []
    optional = {"execution.margin_reserve", "features.allow_reset", "features.training_model", "exit.high_52w_check_minutes", "execution.watch_seconds"}  # newer settings with a safe default; missing is fine
    for k, v in tpl.items():
        if k.startswith("_"):
            continue
        if k not in cfg and k in ("exit", "features"):
            continue  # added in v1.7; built-in defaults apply until saved from the Settings tab
        if k not in cfg:
            problems.append(f"missing setting \"{k}\" (template value: {json.dumps(v)})")
        elif isinstance(v, dict):
            problems += [f"missing setting \"{k}.{kk}\"" for kk in v
                         if not kk.startswith("_") and kk not in cfg[k] and f"{k}.{kk}" not in optional]
    if cfg.get("mode") not in ("paper", "live"):
        problems.append('mode must be "paper" or "live"')
    prot = cfg.get("protected_symbols", [])
    if not isinstance(prot, list) or not all(isinstance(x, str) for x in prot):
        problems.append('protected_symbols must look like ["TCS", "INFY"]')
    for x in problems:
        print("❌", x)
    print(f"✅ mode: {cfg.get('mode')}" + ("  (real orders also need KITE_LIVE_CONFIRM in .env)" if cfg.get("mode") == "live" else "  (no real orders)"))
    print(f"✅ protected (never bought or sold): {', '.join(prot) if prot else 'none'}")
    print(f"✅ capital ₹{cfg.get('starting_capital'):,} · up to {cfg.get('max_positions')} positions · {cfg.get('per_position_pct')}% each")
    print("RESULT:", "settings look good ✅" if not problems else "fix the ❌ items above")
    return 0 if not problems else 1


def main(argv=None):
    a = argv or sys.argv[1:]
    cmd = a[0] if a else "status"
    if cmd == "settings":
        sys.exit(settings_check())
    if cmd in ("settings-get", "settings-set", "settings-check"):
        from . import settings_editor as se
        store.init(load_config()["starting_capital"])
        if cmd == "settings-get":
            print(json.dumps(se.current(), ensure_ascii=False))
            return
        req = json.loads(sys.stdin.read() or "{}")
        res = (se.check(req.get("values", {})) if cmd == "settings-check"
               else se.save(req.get("values", {}), bool(req.get("confirmed")), str(req.get("confirm_text", ""))))
        print(json.dumps(res, ensure_ascii=False))
        return
    cfg = load_config()
    store.init(cfg["starting_capital"])
    if cmd in ("reset-preview", "reset"):
        from . import reset as rs
        res = rs.preview() if cmd == "reset-preview" else rs.reset(json.loads(sys.stdin.read() or "{}").get("confirm_text", ""))
        print(json.dumps(res, ensure_ascii=False))
        return
    if cmd in ("protected", "protected-since"):
        from . import protected as pr
        if cmd == "protected":
            res = pr.read()
        else:
            body = json.loads(sys.stdin.read() or "{}")
            res = pr.set_since(body.get("symbol"), body.get("date"))
        print(json.dumps(res, ensure_ascii=False))
        return
    if cmd in ("exit-today-preview", "exit-today", "exit-all-preview", "exit-all"):
        from . import exit_today as ex
        scope = "all" if cmd.startswith("exit-all") else "today"
        if cmd.endswith("-preview"):
            res = ex.preview(scope)
        elif sys.stdin.isatty():
            p = ex.preview(scope)
            for b in p["blockers"]:
                print("❌", b)
            if p["blockers"]:
                sys.exit(1)
            print(f"{p['mode'].upper()}: sell", ", ".join(f"{x['qty']} {x['symbol']}" for x in p["sell"]))
            res = ex.exit_today(input(f"Type {ex.CONFIRM[scope]} to pause trading and sell these now: "), scope)
        else:
            res = ex.exit_today(json.loads(sys.stdin.read() or "{}").get("confirm_text", ""), scope)
        print(json.dumps(res, ensure_ascii=False))
        return
    if cmd in ("square-off-preview", "square-off"):
        from . import exit_today as ex
        sym = a[1].strip().upper() if len(a) > 1 else ""
        p = ex.square_off_preview(sym) if cmd.endswith("-preview") or sys.stdin.isatty() else None
        if cmd.endswith("-preview"):
            res = p
        elif p:
            if p["blockers"]:
                sys.exit("\n".join("❌ " + b for b in p["blockers"]))
            typed = input(f"{p['mode'].upper()}: sell all {p['sell'][0]['qty']} {sym}. Type {sym} to confirm: ")
            res = ex.square_off(sym, typed.strip().upper() == sym)
        else:
            res = ex.square_off(sym, json.loads(sys.stdin.read() or "{}").get("confirmed"))
        print(json.dumps(res, ensure_ascii=False))
        return
    if cmd == "scan":
        from .runner import cycle
        print(json.dumps({"equity": cycle(cfg, force="--force" in a)}))
    elif cmd == "run-day":
        from .runner import run_day
        run_day(cfg)
    elif cmd == "report":
        from .report import weekly_report
        print(weekly_report(cfg))
    elif cmd == "backtest":
        from .backtest import run
        from .data import YahooData, daily_history
        from .universe import build_universe
        yrs = a[1] if len(a) > 1 and a[1].isdigit() else "3"
        from .config import protected_symbols
        uni = build_universe(cfg["universe"]["indices"], cfg["universe"]["refresh_days"], exclude=protected_symbols(cfg))
        syms = [u["symbol"] for u in uni["symbols"]]
        store.log(f"Backtest: downloading {yrs}y daily candles for {len(syms)} symbols...")
        hist = daily_history(YahooData(), syms, period=f"{yrs}y")
        res = run(cfg, hist, same_day_exit="--exit-same-day" in a)
        res.pop("curve"); res.pop("trades")
        print(json.dumps(res, indent=1))
    elif cmd == "universe":
        from .universe import build_universe
        from .config import protected_symbols
        u = build_universe(cfg["universe"]["indices"], force=True, exclude=protected_symbols(cfg))
        print(json.dumps({"count": len(u["symbols"]), "sources": u["sources"]}, indent=1))
    elif cmd == "login-url":
        from .kite_auth import login_url
        print(login_url())
    elif cmd == "exchange-token":
        from .kite_auth import exchange
        print(json.dumps({"user_id": exchange(a[1])}))
    elif cmd == "chart":
        from .chart import chart
        print(json.dumps(chart(a[1].upper()), default=str))
    elif cmd == "kite-check":
        from .kite_check import run, print_report
        rep = run()
        print(json.dumps(rep, ensure_ascii=False)) if "--json" in a else print_report(rep)
    elif cmd == "pause":
        KILL_SWITCH.touch(); store.log("Paused by user.")
    elif cmd == "resume":
        KILL_SWITCH.unlink(missing_ok=True); store.log("Resumed by user.")
    elif cmd == "status":
        print(json.dumps({"mode": cfg["mode"], "live_enabled": live_enabled(cfg), "cash": store.cash(),
                          "positions": store.positions(), "paused": KILL_SWITCH.exists(),
                          "last_cycle": store.get_meta("last_cycle")}, indent=1, default=str))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

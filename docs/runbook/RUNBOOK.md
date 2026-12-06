# Runbook: India Kite SMA Algo

How to install, run, monitor, go live with, troubleshoot and shut down the algo.
All commands are run from the project folder:

```bash
cd ~/kite-sma-algo        # or wherever you cloned the project
```

`PY` below means `.venv/bin/python -W ignore -m engine.cli`.

---

## 1. One-time install

| Step | Command / action |
|---|---|
| Python env | `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` |
| Settings | `cp config.example.json config.json`, then edit capital and `protected_symbols` |
| Node | Node ≥ 22.5 is required (for built-in `node:sqlite`). Check with `node --version` |
| Install services | `./scripts/install_mac.sh` |
| Verify | `launchctl list \| grep kitesmaalgo.india` shows `…india.dashboard` (with a PID) and `…india.engine` |
| Open dashboard | Double-click **Kite SMA Algo India** in your home folder's *Applications*, or open http://localhost:5006 |

What the installer creates:

| launchd label | What it does |
|---|---|
| `com.kitesmaalgo.india.engine` | Starts `run-day` at **09:10 IST, Mon–Fri** under `caffeinate -i`. It waits for 09:15, scans every 5 min until 15:30, then exits. After the last session of the week it writes the weekly report |
| `com.kitesmaalgo.india.dashboard` | Keeps the dashboard server running on **127.0.0.1:5006** |

The plist files are in `~/Library/LaunchAgents/`.

## 2. Daily operation

### Paper mode (default): nothing to do
The engine starts by itself on weekdays. Open the dashboard to watch it.

### Live mode: every trading morning, before 09:15
1. Open the dashboard and click **Log in to Kite**.
2. Log in on kite.zerodha.com. You're sent back to the dashboard, and the badge shows **Kite connected**.
3. Click **Test Kite**. It should report "Kite is UP and the algo is connected".
4. Make sure the badges show **LIVE — real orders** and **Market open** once it's 09:15.

If you skip the login in live mode, the engine runs **monitor-only** (no orders) and shows a macOS notification.

### What happens during the day
| Time (IST) | Action |
|---|---|
| 09:10 | launchd starts the engine. It exits right away on weekends and holidays |
| 09:15–15:30 | Every 5 min: check every held position against its 52-week high and **sell** any that reached it |
| 09:20–15:15 | Every 5 min: scan the universe for crossovers, verify them, and **buy** into free slots (max 10 orders/day) |
| 15:30 | Final equity snapshot, then the engine exits |
| Last session of the week | `data/reports/weekly_<YYYY>-W<NN>.html` is generated and a notification appears |

## 3. Dashboard guide

| Tab | Use it for |
|---|---|
| **Overview** | Equity, return, cash, P&L, win rate, equity chart (hover for values), open positions, engine log |
| **Trading view** | Chart per stock: close, SMA 6, SMA 30, bullish crossovers, the 52-week-high sell line, algo buys and sells, and the 9 checks (at signal time and on the latest candle). Type any symbol in the search box |
| **Positions** | Each holding's progress toward its 52-week-high exit |
| **Signals** | Every crossover seen. Click a row to see all 9 verification checks |
| **Orders** | Every paper/live order with fill, charges, P&L and reason |
| **Weekly reports** | All weekly reports, plus a button to generate the current week's now |
| **Test run** | Backtest equity curve, closed trades and open positions |
| **Setup & help** | The active rules and the go-live steps |

Buttons:
- **Run scan now** runs one cycle. In paper mode it ignores the entry time window; in live mode it respects it.
- **Pause / Resume** is the kill switch for **new orders**. Positions are kept and prices are still tracked. It's the same as `PY pause` / `PY resume`, which create or delete `data/PAUSED`.

## 4. Going live

> The full step-by-step guide is in [docs/kite-setup/KITE_CONNECT_SETUP.md](../kite-setup/KITE_CONNECT_SETUP.md). Summary:

> Do these yourself. Paper-trade for at least a few weeks first and review the weekly reports.

1. **Create a Kite Connect app** at https://developers.kite.trade:
   - Redirect URL: `http://127.0.0.1:5006/api/kite/callback`
   - Note the API key and secret. Historical data may need the paid Kite Connect plan; without it, candles come from Yahoo and only live prices and orders use Kite.
2. **Credentials:** `cp .env.example .env`, then fill `KITE_API_KEY` and `KITE_API_SECRET`. `.env` is git-ignored. Never commit it.
3. **Static IP:** if Zerodha requires a registered static IP for API orders on your account, register it in the Kite developer console.
4. **Enable DDPI** in Console so sell orders don't need a TPIN each time.
5. **Fund the account:** keep at least ₹50,000 of free cash for the algo. It only ever sells shares it bought itself, which it tracks in `data/algo.db`.
6. **Protect core holdings:** list them in `protected_symbols`.
7. **Flip both switches:**
   - `config.json` → `"mode": "live"`
   - `.env` → `KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK`
8. **Reset paper state (optional)** so live P&L starts clean: `mv data/algo.db data/algo.paper.db`
9. **Log in** from the dashboard and confirm the **LIVE — real orders** badge.

To go back to paper: set `"mode": "paper"`, or clear `KITE_LIVE_CONFIRM`. Either one alone turns live orders off.

### Order handling in live mode
- CNC delivery **LIMIT** orders at last price ±0.5%, rounded to the instrument's tick size. They're tagged `smaalgo`, so you can filter them in Kite.
- If an order isn't filled within 60 s, it's cancelled and logged as `REJECTED` with the reason.
- Guards: `max_orders_per_day` (10) and `max_order_value` (₹15,000).

## 5. Configuration (`config.json`)

| Key | Default | Meaning |
|---|---|---|
| `mode` | `paper` | `paper` or `live` |
| `protected_symbols` | `[]` | CORE holdings that are **never bought or sold**, in any mode. Removed from the universe and blocked at the order layer |
| `starting_capital` | 50000 | Paper starting cash. Takes effect only when a new `algo.db` is created |
| `max_positions` / `per_position_pct` | 5 / 20 | Slots and % of equity per slot |
| `data_source` | `auto` | `auto` (Kite if logged in, else Yahoo), `kite`, or `yahoo` |
| `strategy.fast_sma` / `slow_sma` | 6 / 30 | Crossover SMAs |
| `strategy.high_lookback_days` | 252 | 52-week window in sessions |
| `verification.*` | see file | Thresholds for the 9 checks |
| `execution.entry_window_ist` | 09:20–15:15 | When new buys are allowed |
| `execution.scan_interval_minutes` | 5 | Cycle frequency |
| `execution.stop_loss_pct` | `null` | Optional stop-loss; `null` = off (as per the original rules) |
| `universe.indices` | NIFTY100, NIFTY_MIDCAP150, NIFTY_SMALLCAP250 | NSE lists to merge (NIFTY50 also available) |

Changes take effect at the next cycle. No restart is needed.

## 6. Command reference

```bash
PY status                # mode, cash, positions, pause state (JSON)
PY kite-check            # is Kite up and is the algo connected? (read-only)
PY chart SYMBOL          # chart data used by the Trading view
PY scan                  # one cycle (respects entry window)
PY scan --force          # one cycle, ignore entry window (paper testing)
PY run-day               # the full weekday loop (what launchd runs)
PY report                # write this week's report
PY backtest 3            # replay the rules over the last 3 years
PY universe              # refresh constituents
PY pause | PY resume     # kill switch
PY login-url             # print Kite login URL
```

## 7. Weekly maintenance

| When | Task |
|---|---|
| Every week | Read the weekly report: realized/unrealized P&L, failed orders, top rejection reasons |
| Every week | `tail -50 logs/engine.err.log` should be empty or harmless |
| January | Update `data/holidays.json` with the new year's NSE trading holidays |
| Quarterly | `PY universe` after index rebalances. The universe auto-refreshes every 7 days anyway |
| Any time | Run `PY backtest 3` again after changing rules |

## 8. Troubleshooting

| Symptom | Check / fix |
|---|---|
| Dashboard won't open | `launchctl kickstart -k gui/$(id -u)/com.kitesmaalgo.india.dashboard`; check `logs/dashboard.err.log` |
| No scans today | Is it a holiday in `data/holidays.json`? Was the Mac asleep or off at 09:10? See `logs/engine.log`. Start by hand: `launchctl kickstart gui/$(id -u)/com.kitesmaalgo.india.engine` |
| "Kite not logged in today" | Click **Log in to Kite**. Tokens expire ~6 AM daily |
| Login redirect fails | The redirect URL in the Kite developer console must be exactly `http://127.0.0.1:5006/api/kite/callback` |
| Badge shows "LIVE (monitor only)" | `mode` is live, but either `KITE_LIVE_CONFIRM` isn't set exactly or you're not logged in |
| Orders `REJECTED` | Read the reason in the **Orders** tab. Common causes: insufficient funds, static IP not registered, price outside the circuit band |
| "Kite permission/insufficient" in log | No historical-data entitlement. Candles fall back to Yahoo automatically |
| Yahoo errors / 429 | Rate limited. The next cycle retries; the day's candles are cached in `data/cache/` |
| Wrong cash/positions after testing | Stop services, `mv data/algo.db data/algo.old.db`, then run again to start fresh |

## 9. Emergency stop

1. Click **Pause** in the dashboard (or run `PY pause`). No new orders are placed.
2. To stop the engine completely: `launchctl bootout gui/$(id -u)/com.kitesmaalgo.india.engine`
3. Open positions stay in your Kite holdings. Exit them manually in Kite if needed, and they'll stop being tracked once sold.

## 10. Uninstall

```bash
./scripts/uninstall_mac.sh     # removes launchd jobs + the .app; keeps data/
```

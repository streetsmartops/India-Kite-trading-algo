# India Kite Trading Algo — SMA 6/30 Crossover

An autonomous equity-delivery algo for **Zerodha Kite** that runs on your Mac on weekdays while Indian markets are open. It comes with a local dashboard, weekly reports and a historical test run.

| | |
|---|---|
| **Buy** | The 6-day SMA crosses above the 30-day SMA on a **completed** daily candle, and the signal passes 9 verification checks |
| **Sell** | The live price reaches the stock's **52-week high** |
| **Universe** | NSE lists: **Nifty 100, Nifty Midcap 150, Nifty Smallcap 250** (~495 stocks, refreshed weekly) |
| **Protected holdings** | Symbols you list in `protected_symbols` are **never bought or sold**, in any mode |
| **Capital** | ₹50,000 by default, split across up to 5 positions (20% of equity each), CNC delivery |
| **Schedule** | Mon–Fri, 09:15–15:30 IST, a scan every 5 minutes; NSE holidays are skipped |
| **Stack** | Python engine (pandas, kiteconnect, yfinance) and a Node.js dashboard (no npm dependencies) |
| **Default mode** | **Paper trading.** Live orders need two explicit switches that you set yourself |

> ⚠️ This is educational software, not investment advice. Read the [test-run results](#test-run-results) and [known limitations](#known-limitations) before using real money.

## Start here

| You are… | Read |
|---|---|
| New to all this | **[docs/readme/GETTING_STARTED.md](GETTING_STARTED.md)**: install and run in paper mode, step by step |
| Ready to connect Zerodha | **[docs/kite-setup/KITE_CONNECT_SETUP.md](../kite-setup/KITE_CONNECT_SETUP.md)**: developer account, app, API key & secret, health check, static IP, DDPI, going live |
| Running it day to day | **[docs/runbook/RUNBOOK.md](../runbook/RUNBOOK.md)**: daily routine, config, commands, troubleshooting, emergency stop |
| Wondering what to do each morning | **[docs/daily/DAILY_9AM_GUIDE.md](../daily/DAILY_9AM_GUIDE.md)**: the 9 AM routine for beginners |
| Checking what changed | **[docs/changelog/CHANGELOG.md](../changelog/CHANGELOG.md)** |
| Using an AI assistant | **[docs/prompt/PROMPT.md](../prompt/PROMPT.md)**: copy-paste prompts that set it up, or rebuild it from a spec |

## Quick start (if you've done this before)

```bash
git clone <repo-url> kite-sma-algo && cd kite-sma-algo
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp settings.template.json settings.json     # your private settings: capital, protected holdings
.venv/bin/python -W ignore -m engine.cli backtest 3
.venv/bin/python -W ignore -m engine.cli scan --force
./scripts/install_mac.sh                    # scheduler + dashboard + Mac app
open http://localhost:5006
```

## How it works

```
            launchd (Mon–Fri 09:10 IST)                     launchd (always on)
                     │                                              │
                     ▼                                              ▼
 ┌─────────────── Python engine ───────────────┐      ┌──── Node.js dashboard :5006 ────┐
 │ universe.py  NSE index constituents          │      │ server.js   REST API + static UI │
 │ data.py      Kite Connect  ─or─  Yahoo       │      │ public/     Overview, Positions, │
 │ strategy.py  SMA cross, 9 checks, 52w exit   │◀────▶│             Signals, Orders,     │
 │ broker.py    Paper | Kite (CNC) + guards     │ SQLite│             Weekly reports,     │
 │ runner.py    scan cycle + all-day loop       │algo.db│             Test run, Setup     │
 │ report.py    weekly HTML/JSON report         │      │ Kite login → /api/kite/callback  │
 │ backtest.py  historical replay, same rules   │      └──────────────────────────────────┘
 └──────────────────────────────────────────────┘
```

### The 9 verification checks (all must pass before a BUY)

1. **history**: at least 260 completed daily sessions
2. **data_fresh**: the last completed candle is no more than 4 days old
3. **crossover_confirmed**: SMA6 crossed above SMA30 on a closed candle in the last 1 session, and has stayed above it
4. **sma_recompute_match**: SMAs computed with pandas and numpy agree
5. **sma_spread**: SMA6 is at least 0.10% above SMA30, which filters out hairline whipsaws
6. **close_above_slow**: the last close is above SMA30
7. **ltp_above_slow**: the live price is still above SMA30
8. **liquidity**: average 20-day turnover is at least ₹1 Cr
9. **headroom_to_52w_high**: price is at most 97% of the 52-week high

Every signal and every check result is shown in the dashboard's **Signals** tab. The **Trading view** tab charts each stock (close, SMA 6, SMA 30, 52-week-high sell line, crossover points and the algo's buys and sells) next to its 9 checks when the signal fired and on the latest candle.

### Safety layers

- **Paper by default.** Live needs both `"mode": "live"` in `settings.json` **and** `KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK` in `.env`.
- **Protected holdings.** These are removed from the universe **and** refused at the order layer, for BUY and SELL.
- **The algo only sells what it bought.** Positions are tracked in its own database.
- **Guards:** a Pause kill switch, max 10 orders/day, a per-order value cap, limit orders only, and unfilled orders cancelled after 60 s.
- **Margin check:** no new buys when the money is used up. That means the algo's cash in paper mode, and the smaller of the algo's cash and your free Kite margin in live mode, minus an optional `margin_reserve`. If Kite's margin can't be read, it doesn't buy. Sells always continue.

## Settings: where to change things

All of the algo's settings live in **one file in the project folder: `settings.json`**.

| File | Purpose |
|---|---|
| `settings.template.json` | The template that ships on GitHub. Safe defaults, help notes, and no protected holdings. Don't edit it |
| **`settings.json`** | **Your copy**, which the algo reads. Created by the installer, private, and never uploaded. Edit this one |
| `.env` | Only your Kite API key, secret and the live confirmation. Never settings |

**Protecting stocks you already own:** add them to `protected_symbols` in `settings.json`, e.g. `"protected_symbols": ["TCS", "HDFCBANK"]`. They're removed from the stocks the algo scans and blocked from every buy and sell.

Check your edits for mistakes with:

```bash
.venv/bin/python -W ignore -m engine.cli settings
```

**Easiest way:** the dashboard's **Settings** tab. It lets you change protected holdings, capital, limits, SMA lengths and index lists, checks every value, asks before risky changes, and backs up the old file. See [Runbook → 5.0](../runbook/RUNBOOK.md#50-change-settings-from-the-dashboard-easiest).

Every setting is explained in **[Runbook → Settings](../runbook/RUNBOOK.md#5-settings-settingsjson)**.

## Project layout

```
settings.template.json shared settings template with help notes (on GitHub; don't edit)
settings.json          YOUR settings: mode, capital, protected holdings (created by the installer; private, git-ignored)
.env.example           Kite API key/secret + live confirmation (copy to .env, git-ignored)
engine/                Python engine (cli.py is the entry point)
dashboard/             Node.js dashboard (server.js + public/)
scripts/               install_mac.sh / uninstall_mac.sh (launchd + .app)
docs/readme/            project overview + beginner guide
docs/kite-setup/        Kite Connect developer account, app, keys, health check
docs/runbook/           day-to-day operations
docs/prompt/            shareable AI prompts
data/, logs/           created at runtime (git-ignored)
```

## Test-run results

**Historical replay** of the same rules on ~495 NSE stocks, Dec 2024 → Dec 2026, charges included:

| Metric | Value |
|---|---|
| Start → end equity | ₹50,000 → ₹42,895 |
| Return | **−14.2%** |
| Max drawdown | −24.5% |
| Closed trades | 5 (all profitable) |
| Average holding period | 327 days |
| Still open at the end | 5 positions, all below entry, none back at their 52-week high |

**What this means:** the exits that happened were profitable, but they took close to a year. Positions that fell after entry were never sold, because the rules have no stop-loss, and they tied up most of the capital. Re-run `engine.cli backtest 3` yourself; results depend on the period tested.

## Known limitations

- **No stop-loss in the stated rules.** An optional `execution.stop_loss_pct` exists, off (`null`) by default.
- **Kite doesn't host retail algos.** The engine runs on your Mac, so the Mac must be on, awake and online during market hours.
- **The Kite login expires daily (~6 AM IST).** Live mode needs one dashboard login each trading morning.
- **Selling from demat without TPIN needs DDPI** to be active on your account.
- **Zerodha may require a registered static IP for API orders** (SEBI retail-algo framework).
- **Yahoo candles are ~15 min delayed.** They're used in paper mode, or when your Kite plan has no historical data.
- **NSE holidays** come from `data/holidays.json`. Update the list every January.

## License & disclaimer

This is provided as-is for educational purposes. It isn't investment advice, and simulated results don't guarantee future returns. You are solely responsible for orders placed from your account and for complying with SEBI and Zerodha rules.

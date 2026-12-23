# India Kite Trading Algo — SMA 6/30 Crossover

An autonomous equity-delivery algo for **Zerodha Kite** that runs on your Mac, an Ubuntu/Linux machine or a Windows PC on weekdays while Indian markets are open. It comes with a local dashboard, weekly reports and a historical test run.

| | |
|---|---|
| **Buy** | The 6-day SMA crosses above the 30-day SMA on a **completed** daily candle, and the signal passes 9 verification checks |
| **Sell** | The live price reaches the profit target for its size: large cap **+4.98%**, mid cap **+9.98%**, small cap **+19.98%** over the buy price. Also at the 52-week high, checked every 90 minutes (adjustable, or off) |
| **Universe** | NSE lists, refreshed weekly. **Nifty 50 by default**. Switch on Nifty Next 50, Nifty 100, Nifty Midcap 150, Nifty Smallcap 250 or Nifty Microcap 250 on the Settings tab (up to ~750 stocks) |
| **Protected holdings** | Symbols you list in `protected_symbols` are **never bought or sold**, in any mode |
| **Capital** | ₹20,000 by default, split across up to 5 positions (20% of equity each, about ₹4,000), CNC delivery |
| **Schedule** | Mon–Fri, 09:15–15:30 IST, a scan every 5 minutes, and a price check of held stocks every 10 seconds in between; NSE holidays are skipped |
| **Stack** | Python engine (pandas, kiteconnect, yfinance) and a Node.js dashboard (no npm dependencies) |
| **Default mode** | **Paper trading.** Live orders need two explicit switches that you set yourself |

> ⚠️ This is educational software, not investment advice. Read the [test-run results](#test-run-results) and [known limitations](#known-limitations) before using real money.

## Start here

| You are… | Read |
|---|---|
| New to all this | **[docs/readme/GETTING_STARTED.md](GETTING_STARTED.md)**: install and run in paper mode, step by step |
| On Windows | **[docs/windows/WINDOWS_GUIDE.md](../windows/WINDOWS_GUIDE.md)**: prerequisites, quick start, installer, `.env`, commands |
| Ready to connect Zerodha | **[docs/kite-setup/KITE_CONNECT_SETUP.md](../kite-setup/KITE_CONNECT_SETUP.md)**: developer account, app, API key & secret in `.env` (macOS, Ubuntu, Windows), health check, static IP, DDPI, going live |
| Running it day to day | **[docs/runbook/RUNBOOK.md](../runbook/RUNBOOK.md)**: daily routine, config, commands, troubleshooting, emergency stop |
| Wondering what to do each morning | **[docs/daily/DAILY_9AM_GUIDE.md](../daily/DAILY_9AM_GUIDE.md)**: the 9 AM routine for beginners |
| Curious how it works inside | **[docs/architecture/ARCHITECTURE.md](../architecture/ARCHITECTURE.md)**: architecture, API call and data flow diagrams |
| Checking what changed | **[docs/changelog/CHANGELOG.md](../changelog/CHANGELOG.md)** |
| Using an AI assistant | **[docs/prompt/PROMPT.md](../prompt/PROMPT.md)**: copy-paste prompts that set it up, or rebuild it from a spec |

## Quick start (if you've done this before)

Needs Python 3.9+, Node.js 22.13+ and git.

**macOS**

```bash
git clone <repo-url> kite-sma-algo && cd kite-sma-algo
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp settings.template.json settings.json     # your private settings: capital, protected holdings
.venv/bin/python -W ignore -m engine.cli backtest 3
.venv/bin/python -W ignore -m engine.cli scan --force
./scripts/install_mac.sh                    # launchd scheduler + dashboard + Mac app
open http://localhost:5006
```

**Ubuntu / Linux** (install Node 22 with nvm or from nodejs.org first; Ubuntu's `nodejs` is too old)

```bash
git clone <repo-url> kite-sma-algo && cd kite-sma-algo
./scripts/install_ubuntu.sh                 # .venv + settings.json + systemd timer + dashboard + launcher
.venv/bin/python -W ignore -m engine.cli backtest 3
.venv/bin/python -W ignore -m engine.cli scan --force
xdg-open http://localhost:5006              # headless: ssh -L 5006:localhost:5006 <server>
```

Linux details: [Runbook → Ubuntu / Linux](../runbook/RUNBOOK.md#11-ubuntu--linux).

**Windows** (PowerShell; install Python, Node.js LTS and Git first, e.g. with `winget`)

```powershell
git clone <repo-url> kite-sma-algo; cd kite-sma-algo
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1   # .venv + settings.json + Task Scheduler + shortcut
.venv\Scripts\python -W ignore -m engine.cli backtest 3
.venv\Scripts\python -W ignore -m engine.cli scan --force
start http://localhost:5006
```

Windows details: [Windows guide](../windows/WINDOWS_GUIDE.md). `.env` (API key, secret, live confirm) on every system: [Kite setup → Part 4](../kite-setup/KITE_CONNECT_SETUP.md#part-4-put-your-api-key-and-secret-into-env).

## How it works

```
 launchd / systemd / Task Scheduler (Mon–Fri 09:10 IST)   launchd / systemd / Task Scheduler (always on)
                     │                                              │
                     ▼                                              ▼
 ┌─────────────── Python engine ───────────────┐      ┌──── Node.js dashboard :5006 ────┐
 │ universe.py  NSE index constituents          │      │ server.js   REST API + static UI │
 │ data.py      Kite Connect  ─or─  Yahoo       │      │ public/     Overview, Positions, │
 │ strategy.py  SMA cross, 9 checks, exits      │◀────▶│             Signals, Orders,     │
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

Every signal and every check result is shown in the dashboard's **Signals** tab. The **Trading view** tab charts each stock (close, SMA 6, SMA 30, 52-week-high line, crossover points and the algo's buys and sells) next to its 9 checks when the signal fired and on the latest candle.

### Safety layers

- **Paper by default.** Live needs both `"mode": "live"` in `settings.json` **and** `KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK` in `.env`.
- **Protected holdings.** These are removed from the universe **and** refused at the order layer, for BUY and SELL.
- **The algo only sells what it bought.** Positions are tracked in its own database.
- **Protected stocks tab:** Positions → Protected stocks lists your protected Kite holdings with day change, total P&L and days held, and an overview panel like the Overview tab. It only reads Kite.
- **Guards:** a Pause kill switch, max 10 orders/day, a per-order value cap, limit orders only, and unfilled orders cancelled after 60 s.
- **Exit all trades except Protected:** a red kill switch (top of every page, and a sub-tab under Positions) pauses trading and sells every position the algo holds. Protected stocks and shares you bought yourself are kept.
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

**Feature flags:** switches on the Settings tab that lock or unlock editing of crossover settings, universe, protected holdings, max positions and algo capital. Locked = the saved value keeps being used and can't be changed until you switch the flag back on. A sixth flag, **Reset button** (off by default), unlocks the **Reset app** card.

**Reset app:** archives all trades, positions, signals and the log to `data/archive/`, sets cash back to the algo capital and pauses trading until you click Resume. Settings and protected holdings are kept. In live mode it's refused while the algo holds real-money positions, and it never touches shares in your Kite account.

**Easiest way:** the dashboard's **Settings** tab. It lets you change protected holdings, capital, limits, SMA lengths and index lists, checks every value, asks before risky changes, and backs up the old file. See [Runbook → 5.0](../runbook/RUNBOOK.md#50-change-settings-from-the-dashboard-easiest).

Every setting is explained in **[Runbook → Settings](../runbook/RUNBOOK.md#5-settings-settingsjson)**.

## Project layout

```
settings.template.json shared settings template with help notes (on GitHub; don't edit)
settings.json          YOUR settings: mode, capital, protected holdings (created by the installer; private, git-ignored)
.env.example           Kite API key/secret + live confirmation (copy to .env, git-ignored)
engine/                Python engine (cli.py is the entry point)
dashboard/             Node.js dashboard (server.js + public/)
scripts/               install_mac.sh / uninstall_mac.sh (launchd + .app), install_ubuntu.sh / uninstall_ubuntu.sh (systemd), install_windows.ps1 (+ .sh for Git Bash) / uninstall_windows.ps1 and windows/ launchers (Task Scheduler)
docs/readme/            project overview + beginner guide
docs/kite-setup/        Kite Connect developer account, app, keys, health check
docs/runbook/           day-to-day operations
docs/architecture/      architecture, API call and data flow diagrams
docs/prompt/            shareable AI prompts
data/, logs/           created at runtime (git-ignored)
```

## Sell rules in detail

The algo sells a position at the first of these that happens:

1. **52-week high, checked every 90 minutes** (10:45, 12:15, 13:45 and 15:15): the live price is at or above the highest price of the last 252 sessions at that moment. Between checks a breakout is left to run. Change the interval, or leave it blank to switch it off, under **Settings → 52-week high**. The Test run has daily prices only, so it uses the day's close instead. The test results below are from older versions, which sold as soon as the high was touched.
2. **Profit target by company size:**

| Company size | Which stocks | Sells at +% over the buy price |
|---|---|---|
| **Large cap** | Nifty 100 | **4.98%** |
| **Mid cap** | Nifty Midcap 150 | **9.98%** |
| **Small cap** | Nifty Smallcap 250, and any stock outside these lists | **19.98%** |

- **How size is decided:** NSE's index lists rank companies by market capitalisation, in line with SEBI/AMFI categories. Top 100 = large, next 150 = mid, next 250 = small. The algo uses all three lists, whatever you choose to scan. They're downloaded from niftyindices.com and refreshed weekly. If one list fails to download, its last good copy is kept and the download is tried again an hour later.
- **The size is fixed when the stock is bought** and stored with the position, so a later index change doesn't move the target. Positions bought before v1.7 got their size at the first scan after the update.
- **"Buy price"** is the average fill price, the same number as *Avg* on the Positions tab. Example: a mid-cap stock bought at ₹1,000 sells at ₹1,099.80, or earlier if it is at its 52-week high at one of the checks.
- The targets can be changed (or switched off with a blank) on the dashboard's **Settings** tab, or in `settings.json` → `exit.profit_target_pct`.
- **Optional stop-loss**, off by default: also sell when the price falls a set % below the buy price. Set it on the dashboard's **Settings** tab (**Stop-loss %**), or tick **No stop-loss** to switch it off. Protected holdings are never sold. The Test run applies it too (from v1.14.0), so try a level there first: in test runs of these rules, tight stop-losses lost heavily, because normal daily swings sell most trades before their trend starts.

## Test-run results

**Historical replay** of the same rules on ~495 NSE stocks, Dec 2024 → Dec 2026, charges included:

Run on 7 Dec 2026 with SMA **5/20** (the settings at the time), ₹50,000 capital, up to 5 positions, 5 protected stocks excluded, 492 stocks. Both sell rules use the same data:

| Metric | 52-week high only (v1.6) | **52-week high or size target (v1.7)** |
|---|---|---|
| Start → end equity | ₹50,000 → ₹37,405 | ₹50,000 → **₹37,748** |
| Return | −25.2% | **−24.5%** |
| Max drawdown | −33.8% | −33.8% |
| Closed trades | 4 (3 profitable) | 4 (3 profitable): 1 at the target, 3 at the 52-week high |
| Average holding period | — | 244 days |
| Still open at the end | 5, all below entry | 5, all below entry |

**What this means:**
- The profit targets helped a little: one small-cap trade was sold at +19.98% instead of waiting longer for its 52-week high.
- The big losses come from positions that **fell after buying and were never sold**, because the rules have no stop-loss. They tie up most of the capital, so the algo stops finding new trades: only 4 closed trades in 2 years.
- Results depend on the period tested. Re-run with the **Re-run test run** button or `engine.cli backtest 3`.
- Size classes use today's index lists for the whole test, a small look-ahead bias.

### What if every trade were sold the same day? (v1.13, run 17 Dec 2026)

This replay shows what selling every buy **the same day** would have done (what the old Exit today's trades button did, before v1.15.0): buy at the open, sell at that day's close. Template settings (SMA 6/30, ₹20,000), Jan 2025 → Dec 2026, delivery charges included:

| Stocks | Normal rules | Sold the same day, every time |
|---|---|---|
| Nifty 50 (49 stocks) | −10.5%, 22 closed trades | **−30.9%**, 298 trades, 26% profitable |
| Nifty 100 + Midcap 150 + Smallcap 250 (492 stocks) | −8.0%, 17 closed trades | **−96.8%**, 851 trades, 15% profitable |

- Before charges, the average same-day trade made +0.08% (Nifty 50) and −0.16% (492 stocks). Charges on many small trades did most of the damage.
- Real same-day charges are lower than the delivery charges used here, so the real loss would be smaller.
- The replay uses daily prices, so it can't show an exit at a chosen time of day.
- Repeat it with `engine.cli backtest 3 --exit-same-day`.

### Universe comparison (v1.8, run 7 Dec 2026, Dec 2024 → Dec 2026, protected stocks excluded)

| Universe (SMA 6/30, ₹50,000, size targets on) | Stocks | Return | Max drawdown | Closed trades | Exits (target / 52w high) | Avg hold |
|---|---|---|---|---|---|---|
| **Nifty 50 only (new default)** | 49 | **+6.0%** | **−11.2%** | 27 (all profitable) | 22 / 5 | 80 days |
| Nifty 50 + Next 50 | 98 | +5.3% | −14.0% | 30 (93% profitable) | 25 / 5 | 84 days |
| Nifty 50 + 100 + Midcap + Smallcap | 494 | −12.5% | −23.4% | 7 (all profitable) | 4 / 3 | 208 days |
| All six lists (+ Microcap 250) | 744 | −12.3% | −24.4% | 9 (all profitable) | 4 / 5 | 162 days |

**What this means:** with large caps only, the +4.98% target is reached often, so money keeps turning over: 27 trades, each held about 80 days. Wider universes keep buying small and mid caps that fall and are never sold (there's no stop-loss), so capital gets stuck: 7–9 trades in 2 years. Past results don't predict future ones, and this isn't investment advice.

## Known limitations

- **No stop-loss by default.** An optional stop-loss can be set on the Settings tab (`execution.stop_loss_pct`).
- **Kite doesn't host retail algos.** The engine runs on your Mac, so the Mac must be on, awake and online during market hours.
- **The Kite login expires daily (~6 AM IST).** Live mode needs one dashboard login each trading morning.
- **Selling from demat without TPIN needs DDPI** to be active on your account.
- **Zerodha may require a registered static IP for API orders** (SEBI retail-algo framework).
- **Yahoo candles are ~15 min delayed.** They're used in paper mode, or when your Kite plan has no historical data.
- **NSE holidays** come from `data/holidays.json`. Update the list every January.

## License & disclaimer

This is provided as-is for educational purposes. It isn't investment advice, and simulated results don't guarantee future returns. You are solely responsible for orders placed from your account and for complying with SEBI and Zerodha rules.

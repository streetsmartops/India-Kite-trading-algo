# India Kite Trading Algo — SMA 6/30 Crossover

An autonomous equity-delivery algo for Zerodha Kite. It runs on your Mac on weekdays while Indian markets are open.

| | |
|---|---|
| **Buy** | The 6-day SMA crosses above the 30-day SMA on a **completed** daily candle, and the signal passes 9 verification checks |
| **Sell** | The live price reaches the stock's **52-week high** |
| **Universe** | Nifty 50 + BSE LargeCap + BSE MidCap + BSE SmallCap (~497 stocks, see [Universe](#universe)) |
| **Capital** | ₹50,000 to start, up to 5 positions at 20% of equity each, CNC (delivery) |
| **Schedule** | Mon–Fri, 09:15–15:30 IST, a scan every 5 minutes; NSE holidays are skipped |
| **Stack** | Python engine (pandas, kiteconnect, yfinance) and a Node.js dashboard (no npm dependencies; uses built-in `node:sqlite`) |
| **Default mode** | **Paper trading.** Live orders need two explicit switches (see [Going live](RUNBOOK.md#4-going-live)) |

> ⚠️ This is software that does exactly what the rules say. It is not investment advice. Read the [backtest result](#test-run-results) and [known limitations](#known-limitations) before you trade real money.

---

## Architecture

```
            launchd (Mon–Fri 09:10 IST)                     launchd (always on)
                     │                                              │
                     ▼                                              ▼
 ┌─────────────── Python engine ───────────────┐      ┌──── Node.js dashboard :5006 ────┐
 │ universe.py  Nifty50 + BSE L/M/S constituents│      │ server.js   REST API + static UI │
 │ data.py      Kite Connect  ─or─  Yahoo       │      │ public/     Overview, Positions, │
 │ strategy.py  SMA cross, 9 checks, 52w exit   │◀────▶│             Signals, Orders,     │
 │ broker.py    PaperBroker | KiteBroker (CNC)  │ SQLite│             Weekly reports,     │
 │ runner.py    scan cycle + all-day loop       │algo.db│             Test run, Setup     │
 │ report.py    weekly HTML/JSON report         │      │ Kite login → /api/kite/callback  │
 │ backtest.py  historical replay, same rules   │      └──────────────────────────────────┘
 └──────────────────────────────────────────────┘                    ▲
                                                     "Kite SMA Algo India.app" opens it
```

## Signal verification (all 9 must pass before a BUY)

1. **history**: at least 260 completed daily sessions
2. **data_fresh**: the last completed candle is no more than 4 days old
3. **crossover_confirmed**: SMA6 crossed above SMA30 on a closed candle within the last 1 session, and has stayed above it since
4. **sma_recompute_match**: SMAs computed independently with pandas and with numpy agree
5. **sma_spread**: SMA6 is at least 0.10% above SMA30, which filters out hairline whipsaws
6. **close_above_slow**: the last close is above SMA30
7. **ltp_above_slow**: the live price is still above SMA30, so the signal hasn't already failed
8. **liquidity**: average 20-day turnover is at least ₹1 Cr
9. **headroom_to_52w_high**: price is at most 97% of the 52-week high, so the position isn't sold the moment it's bought

Every signal is stored with each check's pass/fail and detail, and shown in the dashboard's **Signals** tab.

## Universe

Nifty 50 comes from niftyindices.com. **BSE blocks automated downloads of its index constituents**, so by default each BSE index uses the closest NSE list as a stand-in:

| Requested | Default source |
|---|---|
| BSE LargeCap | NIFTY 100 |
| BSE MidCap | NIFTY MIDCAP 150 |
| BSE SmallCap | NIFTY SMALLCAP 250 |

To use the exact BSE lists, put `bse_largecap.csv`, `bse_midcap.csv` and `bse_smallcap.csv` (with a `Symbol` column holding the NSE symbol) in `data/universe/`. They override the stand-ins.

## Quick start

```bash
cd ~/Applications/Kite-Zerodha-India
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./scripts/install_mac.sh                                   # scheduler + dashboard + Mac app
.venv/bin/python -W ignore -m engine.cli backtest 3        # historical test run
.venv/bin/python -W ignore -m engine.cli scan --force      # one paper scan now
open http://localhost:5006
```

The full operating guide is in **[RUNBOOK.md](RUNBOOK.md)**.

## Project layout

```
config.json            strategy, verification, execution and universe settings
.env.example           Kite API key/secret + live confirmation (copy to .env)
engine/                Python engine (cli.py is the entry point)
dashboard/             Node.js dashboard (server.js + public/)
scripts/               install_mac.sh / uninstall_mac.sh (launchd + .app)
data/                  algo.db, universe, holidays.json, reports/, backtest.json  (git-ignored)
logs/                  engine and dashboard logs                                   (git-ignored)
```

## Test run results

**Backtest:** a historical replay of the same rules on 497 stocks, 24 Dec 2024 → 4 Dec 2026, with charges included.

| Metric | Value |
|---|---|
| Start → end equity | ₹50,000 → ₹42,895 |
| Return | **−14.2%** |
| Max drawdown | −24.5% |
| Closed trades | 5 (all profitable) |
| Avg holding period | 327 days |
| Still open at end | 5 positions, all below entry, none back at their 52-week high |

**Paper scan (5 Dec 2026):** 20 crossover candidates, 18 verified, 5 paper buys (MTARTECH, NETWEB, AZAD, SCHNEIDER, WELCORP).

## Known limitations

- **There's no stop-loss in the stated rules.** A stock that falls after entry stays held until it gets back to its 52-week high, which may take a long time or never happen. In the backtest, this is where most of the capital was tied up. An optional `execution.stop_loss_pct` exists in `config.json`, off by default (`null`).
- **Kite doesn't host retail algos.** The engine runs on your Mac, so the Mac must be on and awake during market hours (the launchd job uses `caffeinate`).
- **Kite sessions expire daily (~6 AM IST).** Live mode needs one login each trading morning from the dashboard.
- **Yahoo data is ~15 min delayed.** It's used in paper mode, or when your Kite Connect plan lacks historical data.
- **NSE holidays** are read from `data/holidays.json`. Update the list every year.
- **SEBI retail-algo rules:** Zerodha may require your static IP to be registered before API orders are accepted. Check your account's current requirements.

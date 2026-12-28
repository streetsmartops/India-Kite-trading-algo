# Shareable AI prompt: set up the SMA crossover algo

Copy one of the prompts below into an AI coding assistant that can run commands on your Mac (for example **Claude Code** in the terminal or the Claude desktop app). It will set up, test and explain the algo for you step by step.

- **Prompt A:** set up **this repository** (recommended).
- **Prompt B:** build the same system **from scratch**, as a full specification.

Fill in the `<<…>>` placeholders first. Never paste your API secret, password or TOTP into any prompt: the assistant will ask you to type secrets into files yourself.

---

## Prompt A: set up this repository

```text
You are my setup assistant for an open-source Zerodha Kite trading algo. I am a beginner:
explain every step in plain language, run commands for me where you can, and stop and ask
before anything that costs money, places real orders, or needs a password/secret.

REPOSITORY: <<paste the GitHub repo URL>>
INSTALL FOLDER: ~/kite-sma-algo
MY SETTINGS:
  - starting capital (INR): <<20000>>
  - maximum simultaneous positions: <<5>>
  - protected holdings the algo must NEVER buy or sell (NSE symbols, or "none"): <<SYMBOL1, SYMBOL2>>
  - mode: paper   (do NOT switch to live; I will do that myself later)

DO THIS, IN ORDER, confirming each step worked before moving on:
1. Check that Homebrew, Python 3.9+, Node.js 22.13+ and git are installed. Install anything missing
   with Homebrew, telling me what you are installing.
2. Clone the repository into the install folder.
3. Create a Python virtual environment in .venv and install requirements.txt.
4. Copy settings.template.json to settings.json and apply MY SETTINGS. Keep "mode": "paper".
   Put my protected holdings in "protected_symbols".
5. Run the historical test:  .venv/bin/python -W ignore -m engine.cli backtest 3
   Then summarize the result in plain words: return, worst drawdown, number of trades,
   average holding time, and how many positions never reached an exit (profit target).
6. Run one paper scan:  .venv/bin/python -W ignore -m engine.cli scan --force
   Then tell me what it found and which paper trades it made. Confirm that none of my
   protected holdings were bought or sold.
7. Install the weekday scheduler, the dashboard service and the Mac app:  ./scripts/install_mac.sh  (on Ubuntu/Linux: ./scripts/install_ubuntu.sh; on Windows: powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1)
   Confirm the dashboard answers at http://localhost:5006 and open it for me.
   Run the read-only Kite health check (.venv/bin/python -W ignore -m engine.cli kite-check)
   and explain each line; before Kite is configured, the expected result is "not connected yet".
8. Walk me through the dashboard tabs (Overview, Trading view, Positions, Signals, Orders,
   Weekly reports, Test run, Setup & help) in 5-6 short bullets.
9. Tell me exactly what I must do myself to go live later, pointing to docs/kite-setup/KITE_CONNECT_SETUP.md:
   Kite Connect app, API key/secret in .env (I type them), redirect URL, static IP, DDPI,
   the two live switches, and the daily morning login.

RULES FOR YOU:
- Never place real orders, never set "mode": "live", never set KITE_LIVE_CONFIRM.
- Never ask me to paste secrets into the chat. Tell me which file to open and what to type.
- Never give me personalized investment advice. Describe what the rules and tests show.
- If something fails, show me the exact error, explain it simply, fix it, and retry once.
```

---

## Prompt B: build it from scratch (specification)

```text
Build me a local, autonomous equity trading algo for Zerodha Kite on macOS, using Python for
the engine and Node.js for the dashboard. Paper trading must be the default; live trading must
need two explicit switches that I set myself. Explain your plan first, then build, then test.

STRATEGY
- Universe: NSE index constituents downloaded weekly from niftyindices.com:
  Nifty 50 by default; optional lists Nifty Next 50, Nifty 100, Nifty Midcap 150, Nifty Smallcap
  250, Nifty Microcap 250 (deduplicated), each switchable from the dashboard.
- FEATURE FLAGS: config booleans that lock/unlock dashboard editing of (1) crossover settings,
  (2) universe, (3) protected holdings, (4) max positions (default 5), (5) algo capital
  (default 20,000). Locked = the saved value is used and changes are refused server-side;
  unlocking must be its own save.
- BUY when the 6-day SMA crosses above the 30-day SMA on COMPLETED daily candles
  (never use today's unfinished candle for the crossover), and ALL these checks pass:
    1. at least 260 completed sessions of history
    2. last completed candle is at most 4 days old
    3. crossover happened on the last 1-2 closed candles and fast SMA stayed above since
    4. SMAs recomputed two independent ways (pandas rolling vs numpy cumsum) agree
    5. fast SMA at least 0.10% above slow SMA
    6. last close above the 30-day SMA
    7. live price above the 30-day SMA
    8. 20-day average turnover at least INR 1 crore
    9. live price at most 97% of the 52-week high
  Store every signal with each check's pass/fail and a human-readable detail.
- SELL when the live price reaches a profit target over the average buy price, by market-cap
  class: large cap (Nifty 100) +4.98%, mid cap (Nifty Midcap 150) +9.98%, small cap
  (Nifty Smallcap 250 or outside these lists) +19.98%. Fix the class at purchase and store it
  with the position. Targets are configurable per class (null = off). Also SELL
  at the 52-week high (max high of the prior 252 completed sessions), but check it only every
  90 minutes from 09:15 (configurable, null = off) so a breakout has time to run. Optional,
  off by default: a stop-loss.
- PROTECTED HOLDINGS: a config list of symbols that are removed from the universe AND
  blocked at the order layer for both BUY and SELL, in every mode, no exceptions.
- Sizing: starting capital <<20000>> INR, up to <<5>> positions, 20% of equity each, capped
  per order; CNC delivery; LIMIT orders at last price +/-0.5% rounded to the tick size.
- The algo only ever sells shares it bought itself (track its own positions in SQLite).

EXECUTION & DATA
- Brokers: PaperBroker (simulated fills with slippage and Indian delivery charges: STT,
  exchange, SEBI, stamp duty, GST, DP charge) and KiteBroker (kiteconnect library).
- Data: Kite Connect when logged in (fall back to Yahoo Finance candles if the account has no
  historical-data entitlement); Yahoo Finance otherwise. Cache daily candles once per day.
- Daily Kite login flow: dashboard button -> Kite login -> redirect to
  http://127.0.0.1:5006/api/kite/callback -> exchange request_token for the access token,
  saved to a git-ignored file with 600 permissions.
- Live mode only if config "mode" == "live" AND env KITE_LIVE_CONFIRM equals an exact phrase.
  Otherwise in "live" config run monitor-only. Kill switch file pauses new orders.
- "Exit today's trades": pause first, then sell only positions opened today, never protected or older
  ones. Cap each sell at today's CNC quantity in Kite. Send all LIMIT sells together; cancel and retry
  unfilled ones at 0.5%, 1%, 2% below LTP. Never resend an order whose state is unknown. Stay paused
  until Resume. A cross-process lock keeps the engine and the exit from selling the same shares twice.
  Max orders per day and max order value guards.

SCHEDULE (macOS launchd)
- Weekdays 09:10 IST: start a day loop under `caffeinate -i`; skip NSE holidays from a JSON file;
  scan every 5 minutes 09:15-15:30; allow new entries only 09:20-15:15; exits all session.
  Between scans, and while the daily price history downloads, check the prices of held stocks every 10 seconds
  and sell at the profit target. Start that download before the open; retry timeouts and save progress.
- After the last trading session of each week, write a weekly HTML + JSON report.
- Always-on dashboard service bound to 127.0.0.1 only, plus a small .app that opens it.

DASHBOARD (Node.js, no npm dependencies, use built-in node:sqlite)
- Tabs: Overview (KPI tiles, equity line chart with hover tooltip, positions, engine log),
  Trading view (per-stock chart: close, SMA6, SMA30, 52-week-high line, bullish-cross markers,
  algo buy/sell markers, and the 9 checks at signal time and on the latest candle),
  Positions (size class and progress to the nearer exit), Signals (expandable verification checks),
  Orders, Weekly reports (list + embedded view), Test run (backtest), Setup & help.
- Buttons: Run scan now, Pause/Resume, Exit today's trades (with a review dialog), Log in to Kite, Test Kite (read-only health check). Light and dark mode. Auto-refresh.

TESTING
- A daily-bar backtest of the exact same rules over 3 years: signal on day d-1 close, buy at
  day d open, sell at the size-class target that the day's high reached (or the open if it gaps above). Include charges.
  Report return, max drawdown, trades, win rate, average hold, still-open positions.
- Run the backtest and one forced paper scan, and show me the results honestly.

DELIVERABLES
- docs/readme/ (README + beginner GETTING_STARTED), docs/runbook/RUNBOOK.md (daily operation,
  go-live, config reference, troubleshooting, emergency stop), docs/kite-setup/ (developer
  account, app, API key/secret, read-only `kite-check` health check), docs/prompt/PROMPT.md.
- .gitignore that excludes .env, data/, logs/, .venv/, settings.json (ship settings.template.json).

RULES FOR YOU: never place real orders, never enable live mode, never ask me to paste secrets
into chat, and give no personalized investment advice.
```

---

## Disclaimer

This project is educational software. It is **not** investment advice, and past or simulated results don't guarantee future returns. You are responsible for every order placed from your account, and for complying with SEBI and Zerodha rules.

# Runbook: India Kite SMA Algo

How to install, run, monitor, go live with, troubleshoot and shut down the algo.
All commands are run from the project folder:

```bash
cd ~/kite-sma-algo        # or wherever you cloned the project
```

`PY` below means `.venv/bin/python -W ignore -m engine.cli` (Windows PowerShell: `.venv\Scripts\python -W ignore -m engine.cli`).

---

## 1. One-time install

| Step | Command / action |
|---|---|
| Python env | `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` |
| Settings | Created automatically by the installer as `settings.json`. Defaults: ₹20,000 capital, 5 positions, Nifty 50 universe. Change them on the dashboard's Settings tab (see [section 5](#5-settings-settingsjson)) |
| Node | Node ≥ 22.13 is required (for built-in `node:sqlite`). Check with `node --version` |
| Install services | Mac: `./scripts/install_mac.sh` · Ubuntu/Linux: `./scripts/install_ubuntu.sh` (see [1.1](#11-ubuntu--linux)) · Windows: `powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1` or `./scripts/install_windows.sh` in Git Bash (see [1.2](#12-windows)) |
| API key, secret, live confirm | In `.env`. Commands for each system: [Kite setup → Part 4](../kite-setup/KITE_CONNECT_SETUP.md#part-4-put-your-api-key-and-secret-into-env). Paper mode doesn't need it |
| Verify | `launchctl list \| grep kitesmaalgo.india` shows `…india.dashboard` (with a PID) and `…india.engine` |
| Open dashboard | Double-click **Kite SMA Algo India** in your home folder's *Applications*, or open http://localhost:5006 |

What the installer creates:

| launchd label | What it does |
|---|---|
| `com.kitesmaalgo.india.engine` | Starts `run-day` at **09:10 IST, Mon–Fri** under `caffeinate -i`. It waits for 09:15, scans every 5 min until 15:30, then exits. After the last session of the week it writes the weekly report |
| `com.kitesmaalgo.india.dashboard` | Keeps the dashboard server running on **127.0.0.1:5006** |

The plist files are in `~/Library/LaunchAgents/`.

### 1.1 Ubuntu / Linux

`./scripts/install_ubuntu.sh` does the same job with **systemd user services**. It also creates `.venv`, installs the Python libraries and `python3-venv` if missing (asks for your password once), and checks for Node 22.13+. Ubuntu's own `nodejs` package is too old: install Node 22 LTS from nodejs.org or with nvm first. Preview without changing anything: `./scripts/install_ubuntu.sh --dry-run`.

| systemd unit (user) | What it does |
|---|---|
| `kitesmaalgo-india-engine.timer` | Starts `kitesmaalgo-india-engine.service` (`run-day`) at **09:10 Asia/Kolkata, Mon–Fri**, whatever the machine's time zone. If the machine was off at 09:10, it starts at boot. Sleep is blocked with `systemd-inhibit` while it runs (when the user is allowed to) |
| `kitesmaalgo-india-dashboard.service` | Keeps the dashboard on **127.0.0.1:5006**, restarting it if it stops |

- Unit files: `~/.config/systemd/user/`. App-menu launcher: **Kite SMA Algo India**.
- **Lingering** is turned on (`loginctl enable-linger`), so the services run after logout and at boot without a login.
- Verify: `systemctl --user list-timers kitesmaalgo-india-engine.timer` shows the next run, and `systemctl --user status kitesmaalgo-india-dashboard` shows `active (running)`.
- **Headless server:** the dashboard only listens on the server itself. From your laptop run `ssh -L 5006:localhost:5006 <server>` and open http://localhost:5006. Kite login works through the same tunnel because the redirect URL is `http://127.0.0.1:5006/api/kite/callback`.
- **Static IP:** live orders come from the server's public IP, so register **that** IP in the Kite developer console. **Test Kite** shows it.
- **`.env` on Ubuntu:** `cp .env.example .env && nano .env`, fill in `KITE_API_KEY` and `KITE_API_SECRET`, save (Ctrl+O, Enter, Ctrl+X), then `chmod 600 .env`. Leave `KITE_LIVE_CONFIRM` empty until going live; then `sed -i 's/^KITE_LIVE_CONFIRM=.*/KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK/' .env`. The services run as your user and read it, and edits apply at the next scan. Using systemd environment variables instead: [Kite setup → 4f](../kite-setup/KITE_CONNECT_SETUP.md#4f-alternative-environment-variables-instead-of-env-advanced).

### 1.2 Windows

`scripts\install_windows.ps1` (or `./scripts/install_windows.sh` from Git Bash) sets up the same things with **Task Scheduler**, for your user, with no admin rights needed. It also creates `.venv`, installs the Python libraries, checks for Python 3.9+ and Node 22.13+, and adds a Start-menu shortcut. Preview with `-DryRun`. **Full guide: [docs/windows/WINDOWS_GUIDE.md](../windows/WINDOWS_GUIDE.md)**: prerequisites, quick start, `.env`, power settings, commands, troubleshooting.

| Scheduled task | What it does |
|---|---|
| `KiteSmaAlgoIndia Engine` | `run-day` **Mon–Fri 09:10 IST**, converted to the PC's time zone. Wakes the PC, starts late if missed, keeps the PC awake while running |
| `KiteSmaAlgoIndia Dashboard` | Dashboard on **127.0.0.1:5006** from sign-in, restarted if it stops |

- The tasks run only while you are **signed in** (a locked screen is fine).
- Run the installer again after a time-zone or daylight-saving change.
- Launchers: `scripts\windows\run.ps1` (hidden), `engine.cmd`, `dashboard.cmd`.
- `.env`: `Copy-Item .env.example .env; notepad .env`, then `icacls .env /inheritance:r /grant:r "${env:USERNAME}:(R,W)"`. Details in the [Windows guide](../windows/WINDOWS_GUIDE.md#4-set-up-env-api-key-secret-and-live-confirm).

## 2. Daily operation: what to do at 9 AM on market days

> 👶 New to this? Read the step-by-step **[What to do at 9 AM](../daily/DAILY_9AM_GUIDE.md)** guide first.

### Do I need to log in every day?

| Your mode (in `settings.json`) | Daily Kite login needed? | Why |
|---|---|---|
| **Paper** (default) | ❌ **No.** Do nothing | Paper trades are simulated on your Mac. Prices come from Yahoo, so no Kite access is needed |
| **Live** (real orders) | ✅ **Yes, once every trading day, before 09:15 IST** | Zerodha's access token expires every morning around 6 AM. Zerodha requires **you** to log in yourself (user ID + password + TOTP). The algo can't and shouldn't store your password or TOTP to do it for you |

> **In short:** the trading is automatic, the login isn't. One login per market day (about 1 minute) gives the algo permission to trade for that whole day, until about 6 AM the next morning.

### Live mode: the 9 AM checklist (about 2 minutes)

| ✔ | Time (IST) | Do this | You should see |
|---|---|---|---|
| ☐ | Before 09:00 | Make sure the **Mac is on, plugged in, awake and online**. Don't close the lid | — |
| ☐ | 09:00 | Open the dashboard: double-click **Kite SMA Algo India** (or http://localhost:5006) | The dashboard loads |
| ☐ | 09:00 | Click **Log in to Kite** → enter your Kite **user ID, password and TOTP** | "✓ Logged in to Kite for today", and the badge **Kite connected** |
| ☐ | 09:02 | Click **Test Kite** | "Kite is UP and the algo is connected ✅" |
| ☐ | 09:02 | Check the badges | **LIVE — real orders** · **Market open** (from 09:15) · no **PAUSED** |
| ☐ | Done | Leave the Mac running. The algo trades by itself until 15:30 | Engine log on **Overview** shows scans every 5 min |

- The **Log in to Kite** button disappears once you're logged in for the day. If you see it, you're not logged in yet.
- **Logged in late?** That's fine. The algo starts trading at the next 5-minute scan after you log in.
- **Holidays and weekends:** do nothing. The algo knows NSE holidays (`data/holidays.json`).

### What happens if I forget to log in?

- The algo runs **monitor-only** for the day and shows a macOS notification. It places **no buys and no sells**.
- That includes **no selling at a profit target**. If a stock hits its target that day, the sale is missed until you log in.
- Nothing breaks. Log in whenever you notice, and trading resumes at the next scan.

### Paper mode: nothing to do
The engine starts by itself at 09:10 on weekdays. Open the dashboard whenever you like to watch it. You don't need a Kite login.

### What happens during the day
| Time (IST) | Action |
|---|---|
| 09:10 | launchd starts the engine. It exits right away on weekends and holidays |
| 09:10–09:15 | If you are logged in to Kite: download the day's price history (about 5 minutes), so the first scan is quick. Anything left is downloaded by the first scan |
| 09:15–15:30 | Every 5 min, and every 10 seconds in between when logged in to Kite: check every held position against its profit target (large +4.98%, mid +9.98%, small +19.98% over the buy price) and **sell** any that reached it |
| 10:45, 12:15, 13:45, 15:15 | **Sell** any held stock that is at or above its 52-week high at that moment. Checked only every 90 minutes so a breakout has time to run; change the interval or switch it off in Settings |
| 09:20–15:15 | Every 5 min: scan the universe for crossovers, verify them, and **buy** into free slots (max 10 orders/day) |
| 15:30 | Final equity snapshot, then the engine exits |
| Last session of the week | `data/reports/weekly_<YYYY>-W<NN>.html` is generated and a notification appears |

## 3. Dashboard guide

| Tab | Use it for |
|---|---|
| **Overview** | Equity, return, cash, P&L, win rate, equity chart (hover for values), open positions, engine log |
| **Trading view** | Chart per stock: close, SMA 6, SMA 30, bullish crossovers, the 52-week-high line, the profit-target line for held stocks, algo buys and sells, and the 9 checks (at signal time and on the latest candle). Type any symbol in the search box |
| **Positions** | **Open positions:** each holding's size class (Large/Mid/Small), the price it sells at (its profit target, or its 52-week high if that is nearer) and its progress toward it. **Protected stocks:** your protected holdings from Kite with day change, total P&L and days held, plus an overview panel (see below). **Exit all trades except Protected:** the kill switch |
| **Signals** | Every crossover seen. Click a row to see all 9 verification checks |
| **Orders** | Every paper/live order with fill, charges, P&L and reason |
| **Weekly reports** | All weekly reports, plus a button to generate the current week's now. Week return leaves out capital you add or withdraw |
| **Test run** | Backtest equity curve, closed trades and open positions, the settings it used, and a **Re-run test run** button. These are under **Past prices**; **Paper trial** next to it shows a separate paper-trading app running on this computer (view only: equity, positions, orders, log). It looks on port 5008, or on `PAPER_PORT` if that environment variable is set for the dashboard, and shows only an app that is in paper mode |
| **Settings** | Change protected holdings, capital, limits, SMA lengths, sell targets, the optional stop-loss (with a **No stop-loss** tick-box) and index lists without editing files, lock them with feature flags, and **reset the app** to start fresh ([section 5.0](#50-change-settings-from-the-dashboard-easiest)) |
| **Setup & help** | The active rules and the go-live steps |
| **Training Model** | Hidden until you switch on its feature flag (section 5.0). View-only status of the separate [signal-model project](https://github.com/streetsmartops/India-Kite-signal-model): last run, last and next training, how it compares with simple rules, the latest scored signals, and a **pretend ₹50,000 account** that buys the model's picks, next to this app and the paper trial over the same days. The scores are not used for any order. It looks for the project in the folder next to this one, or in `SIGNAL_MODEL_DIR` if that environment variable is set for the dashboard |

Buttons:
- **Run scan now** runs one cycle. In paper mode it ignores the entry time window; in live mode it respects it.
- **Pause / Resume** is the kill switch for **new orders**. Positions are kept and prices are still tracked. It's the same as `PY pause` / `PY resume`, which create or delete `data/PAUSED`.
- **Exit all trades except Protected** (top button, or Positions → Exit all trades except Protected) pauses trading **and sells every position the algo holds**, except protected stocks. See below.

### Protected stocks (Positions sub-tab)

Shows the stocks on your protected list that you hold in Kite. It only reads: it never places, changes or cancels an order.

- **Left:** each stock's quantity, average and last price, **day change** and **total P&L** (₹ and %), and **Held since · days**. Kite doesn't report when you bought a stock, so pick the date once per stock and the tab counts the days. Clear the date to remove it.
- **Right:** the same kind of overview as the Overview tab: current value, invested, total P&L and day change, a chart of their total value, and each stock's share.
- **Where the numbers come from:** your Kite holdings, settled and T1 shares, read when you open the tab or click **Refresh**. When Kite isn't logged in, it shows the last read and its time.
- **The value chart** gets one point per day the tab reads Kite, so it starts with a single point and builds up.
- Its files are in `data/` (private, never committed): `protected_holdings.json` (last read), `protected_history.json` (daily values) and `protected_since.json` (your dates).

### Exit all trades except Protected (kill switch that sells)

Two buttons do the same thing: pause trading, then sell **every position the algo holds, whenever it was bought, except protected stocks**. Use either any time from 09:15 to 15:30 IST on a trading day.

| Button | Where | How you confirm |
|---|---|---|
| **Exit all trades except Protected (N)** (red) | Top of every page. N is how many positions it would sell (protected stocks aren't counted) | Click it to see the list, then click **Sell N stocks now** |
| **Exit all trades except Protected · kill switch** | Positions tab, second sub-tab | Type **EXIT ALL**, then click **Sell all N stocks now** |

Until v1.15.0 the top button was **Exit today's trades** and sold only that day's buys. In v1.15.0 it was briefly called **Exit all trades**.

1. Open either one. Nothing is sold yet: you see each stock, the date it was bought, its quantity and its profit or loss at the last scan.
2. Confirm. The app **pauses trading first**, then sends all the sell orders at once.
3. The result shows how many shares of each stock were sold, and the reason for anything that wasn't.

| | What happens |
|---|---|
| **Sold** | Every position the algo holds, from any day |
| **Not sold** | Protected stocks (`protected_symbols`), and shares you bought yourself in Kite |
| **Quantity** | At most what the algo bought, and at most what Kite shows in your account (holdings, including T1, plus today's positions). Shares you sold by hand are never sold twice |
| **Price** | Limit orders 0.5% below the live price. What isn't sold in about 20 s is cancelled and retried at 1%, then 2%. Nothing is sold lower than that. The price also never goes under the stock's lower circuit limit, because Kite rejects such orders |
| **Daily order cap** | Doesn't apply to this exit |
| **Afterwards** | Trading stays **paused** until you click **Resume** |
| **After Resume** | The algo may buy again, because slots are free. It doesn't buy the same stock again on the same signal |
| **Paper mode** | Works the same with pretend trades, at any hour |

Good to know:
- **You must be logged in to Kite.** Without a login the button explains that and sells nothing.
- **Older stocks are sold from your demat holdings.** Unless you have DDPI, Kite may ask you to authorise the sale with your CDSL TPIN, as for any holdings sale. Authorise it in Kite, then click again.
- **Some stocks can't be sold on the day they're bought** (trade-to-trade stocks), and a stock at its lower circuit has no buyers. These show as not sold.
- **"CHECK KITE"** means Kite didn't confirm the order. It isn't sent again automatically. Look at the order in Kite first, then click again if needed.
- **Charges:** Zerodha treats a same-day buy and sell as intraday. The app still records its usual delivery estimate, so your contract note will differ slightly.
- **Use Refresh** on the Positions sub-tab if the page has been open a while: the list is read when you open it.
- From a terminal: `PY exit-all` (type `EXIT ALL`) or `PY exit-today` (type `EXIT`). Both sell the same.

### Square off one stock

Sell a single position yourself, without pausing the algo. **Positions → Open positions**:

1. Pick the stock in the **Square off** column, then click **Square off SYMBOL**. Nothing is sold yet.
2. Check the quantity and profit or loss, then click **Sell**. In live mode this sends a real order to Kite.

| | What happens |
|---|---|
| **Sold** | All the algo's shares of that one stock, at the same prices and with the same safety checks as the kill switch. Protected stocks can't be picked |
| **Afterwards** | Trading carries on. The next scan can use the free slot and the money. In live mode it can only spend what Kite shows as free margin, and Kite may not release the whole sale amount the same day |
| **If trading is paused** | The stock is still sold, and trading stays paused |
| **Buying it again** | Not on the same crossover, only on a new one |
| **Max orders per day** | The sale doesn't count, and today's buy of that stock is taken off the count. If only part of it sold, the buy counts until the rest is squared off |

From a terminal: `PY square-off SYMBOL` (asks you to type the symbol).

### What the app never sells

- **Protected holdings** (`protected_symbols`, editable on the Settings tab): never bought or sold, by the scan, either kill switch or the Test run. The order code refuses them again right before anything is sent to Kite.
- **Shares you buy yourself in Kite**, outside the app: the app sells only what it bought. It never adds your Kite holdings to its positions, so a stock only you hold is never sold. If you and the algo hold the same stock, it sells only the algo's quantity, and the kill switches also cap each sale at what Kite shows.
- One case it can't tell apart: Kite doesn't label which shares are whose. If you sell the algo's shares by hand and keep your own of the same stock, the algo will still sell its quantity at its target. Sell your own instead, or use **Pause**.

## 4. Going live

> The full step-by-step guide is in [docs/kite-setup/KITE_CONNECT_SETUP.md](../kite-setup/KITE_CONNECT_SETUP.md). Summary:

> Do these yourself. Paper-trade for at least a few weeks first and review the weekly reports.

1. **Create a Kite Connect app** at https://developers.kite.trade:
   - Redirect URL: `http://127.0.0.1:5006/api/kite/callback`
   - Note the API key and secret. Historical data may need the paid Kite Connect plan; without it, candles come from Yahoo and only live prices and orders use Kite.
2. **Credentials:** `cp .env.example .env`, then fill `KITE_API_KEY` and `KITE_API_SECRET`. `.env` is git-ignored. Never commit it.
3. **Static IP (required):** Kite refuses API orders from an app with no allowed IP ("No IPs configured for this app"). Add your public IP in the Kite developer console → your app. **Test Kite** shows this Mac's current IP. A home connection's IP can change, so a fixed IP from your provider is the reliable setup.
4. **Enable DDPI** in Console so sell orders don't need a TPIN each time.
5. **Fund the account:** keep at least the algo capital (default ₹20,000) as free cash in Kite. It only ever sells shares it bought itself, which it tracks in `data/algo.db`.
6. **Protect core holdings:** list them in `protected_symbols`.
7. **Flip both switches:**
   - `settings.json` → `"mode": "live"`
   - `.env` → `KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK`
8. **Reset paper state (optional)** so live P&L starts clean: Settings tab → switch on the **Reset button** flag → **Reset app** card → type `RESET` → **Reset app and start fresh**. Then click **Resume** when you are ready ([section 5.0](#50-change-settings-from-the-dashboard-easiest)).
9. **Log in** from the dashboard and confirm the **LIVE — real orders** badge.

To go back to paper: set `"mode": "paper"`, or clear `KITE_LIVE_CONFIRM`. Either one alone turns live orders off.

### Order handling in live mode
- CNC delivery **LIMIT** orders at last price ±0.5%, rounded to the instrument's tick size. They're tagged `smaalgo`, so you can filter them in Kite.
- If an order isn't filled within 60 s, it's cancelled and logged as `REJECTED` with the reason. Shares that did fill before the cancel are recorded as bought or sold.
- Only one order is sent at a time, even if a scan and an exit run together (`data/order.lock`).
- Guards: `max_orders_per_day` (10) and `max_order_value` (₹15,000).
- **The daily cap counts every buy order sent, rejected ones included,** so a broker that keeps refusing orders can't be hammered. Sells count only accepted orders, so failed buys never block an exit.
- **If a buy fails** (refused by Kite, rejected, or not filled in 60 s), the algo stops buying for that scan and waits **15 minutes** before trying again. The dashboard shows **Buys stopped: order refused** (hover for Kite's message), and the Engine log says when the next try is. Sells continue.
- Settings saved on the Settings tab are picked up at the next 5-minute scan, without restarting the engine.
- **Margin check.** Before buying, the algo works out the money it may spend: the smaller of its own uninvested cash and the **free equity margin in your Kite account**, minus `margin_reserve`.
  - When that can't buy even one share, buying stops for the scan.
  - If Kite's margin can't be read (network or API error), no buys are made that scan.
  - Sells always continue, and money from sells is used again automatically.
  - The dashboard shows a yellow **Buys stopped: no margin** badge, the Engine log gets one line, and you get one macOS notification per day.
  - In paper mode only the algo's own cash is used.

## 5. Settings (`settings.json`)

### 5.0 Change settings from the dashboard (easiest)

Open the dashboard → **Settings** tab. You can change these settings without touching any file:

| On screen | In `settings.json` | Allowed values |
|---|---|---|
| Protected holdings | `protected_symbols` | NSE symbols. Type one and press Enter; click × to remove |
| Algo capital (₹) | `starting_capital` | ₹1,000 or more. See "Changing capital" below |
| Max positions | `max_positions` | 1–20 |
| Max orders per day | `execution.max_orders_per_day` | 1–50 |
| Max order value (₹) | `execution.max_order_value` | ₹500 up to the algo capital |
| Fast SMA (days) | `strategy.fast_sma` | 2–100, and smaller than Slow SMA |
| Slow SMA (days) | `strategy.slow_sma` | 3–200, and bigger than Fast SMA |
| Large / Mid / Small cap % | `exit.profit_target_pct.large` / `.mid` / `.small` | 0.5–100, or blank = off (those stocks are then held until you sell them, unless they reach the 52-week high or a stop-loss). Changes apply to open positions at the next scan |
| 52-week high: check every (minutes) | `exit.high_52w_check_minutes` | 5–360, or blank = never sell at the 52-week high. 90 by default, and when missing from `settings.json`. Counted from 09:15; the first scan at or after each time does the check, so multiples of 5 are exact |
| Universe switches | `universe.indices` | Nifty 50 (default, always on), Nifty Next 50, Nifty 100 (= Nifty 50 + Next 50), Nifty Midcap 150, Nifty Smallcap 250, Nifty Microcap 250. Overlapping stocks are counted once; the card shows the live total |

**Feature flags (lock / unlock)**

The **Feature flags** card at the top of the Settings tab has one switch per group:

| Flag | Locks | Default |
|---|---|---|
| Crossover settings | Fast SMA, Slow SMA | on (editable) |
| Universe | the index-list switches | on |
| Protected holdings | the protected list | on |
| Max positions | max positions | on |
| Algo capital | algo capital | on |
| Reset button | the **Reset app** card | **off** (switch on to use it) |
| Training Model tab | nothing; it shows or hides the tab | **off** (hidden) |

- **Off = locked:** the fields are greyed out with 🔒, and any attempt to change them is refused, from the dashboard and from `settings-set`. The saved value keeps being used. Turning a flag off never resets a value.
- Each switch **saves immediately** and is logged. If you have unsaved edits, save or undo them first.
- **Unlocking is a separate step:** switch the flag on, then make the change. A save that unlocks a group and changes it at the same time is refused.
- Other settings (orders per day, order value, profit targets) have no flag and are always editable.
- In `settings.json` the flags are `features.edit_crossover`, `edit_universe`, `edit_protected`, `edit_max_positions`, `edit_capital`, `allow_reset` and `training_model` (`true`/`false`). If a flag is missing (older files), the edit flags are on and the other two are off.

**Reset app (start fresh)**

The **Reset app** card, just below the feature flags, wipes the algo's trading history and starts again with the algo capital. It's locked until you switch on the **Reset button** flag.

- **What it clears:** orders, open positions, signals, the equity curve, the engine log and old weekly reports. Cash goes back to the algo capital.
- **What it keeps:** `settings.json` (capital, limits, SMA, universe, protected holdings), the Kite login, the universe lists and the test-run results.
- **Nothing is lost:** a copy of the database goes to `data/archive/algo-reset-YYYYMMDD-HHMMSS.db`, and old reports to `data/archive/reports-reset-…/`.
- **Trading is paused afterwards** (the red **PAUSED** badge). Click **Resume** when you're ready.
- **How:** switch on the flag → type `RESET` → **Reset app and start fresh** → OK.
- **Live mode:** a reset only clears the algo's own records. It never sells or touches shares in your Kite account. It's **refused while the algo holds positions it bought with real money**, because the algo would forget them and never sell them. Wait until they sell, or sell them yourself in Kite, then reset. Leftover *paper* positions don't block it.
- Switch the flag off again afterwards so the button can't be clicked by accident.

**How saving works**
1. Edit the values, then click **Review changes**. Nothing is saved yet.
2. You see a table of *Now → New*, any ❌ errors (must be fixed), and ⚠️ warnings (just information).
3. Risky changes need a tick in **I understand** first:
   - protecting a stock the algo currently holds, which means it will never sell it;
   - removing a stock from protection, which means the algo may buy it.
   In **live** mode, any change that puts more money at risk also needs you to type `CONFIRM`.
4. Click **Save settings**. It applies at the next scan (within 5 minutes).

Every save:
- keeps all other settings and the `_help` notes;
- backs up the previous file to `data/archive/settings-YYYYMMDD-HHMMSS.json`;
- writes a line in the **Engine log**, e.g. "Max positions 5 → 6".

**Changing capital.** The algo's account is created once, with the capital at that time. After that, a new amount on the Settings tab **adds or withdraws the difference** from the algo's uninvested cash. Open positions are never touched. You can't withdraw more than the uninvested cash; the form tells you the lowest amount possible right now. If you changed `starting_capital` by hand in the file, the Settings tab points out the mismatch and fixes the file the next time you save.

**After changing SMA lengths or index lists**, click **Re-run test run** (on the Settings tab after saving, or on the Test run tab). It shows how the new rules would have done over 3 years. It takes a few minutes.

**Not on the Settings tab, on purpose:** `mode` (paper/live). Real-money trading can only be switched on by editing `settings.json` *and* `.env` ([section 4](#4-going-live)).

The rest of this section is for editing the file directly.

### 5.1 The two settings files

| File | On GitHub? | What it is | Should you edit it? |
|---|---|---|---|
| **`settings.template.json`** | ✅ Yes | The shared **template**, with safe defaults and built-in help notes. `protected_symbols` is empty (`[]`) | ❌ No. Leave it as the reference copy |
| **`settings.json`** | ❌ No (git-ignored, private) | **Your** settings. The algo reads this file. **Your protected holdings live here** | ✅ Yes. This is the only settings file you edit |

- `settings.json` is created automatically from the template the first time you run `./scripts/install_mac.sh`, `./scripts/install_ubuntu.sh` or `scripts\install_windows.ps1`. You can also create it yourself: `cp settings.template.json settings.json`.
- Because `settings.json` is git-ignored, your holdings, capital and mode are **never uploaded** to GitHub.
- Older installs used the name `config.json`. The installer renames it to `settings.json` automatically, and the algo still reads `config.json` if `settings.json` doesn't exist.
- Your API key and secret do **not** go in this file. They go in `.env` ([Kite Connect setup](../kite-setup/KITE_CONNECT_SETUP.md)).

### 5.2 How to edit it safely

1. Open it in TextEdit:
   ```bash
   open -e settings.json
   ```
2. Change **only the values** (right of the `:`), never the names (left of the `:`).
3. Entries whose names start with `_` (e.g. `"_help_mode"`) are help notes. The algo ignores them.
4. Keep the JSON punctuation intact:
   - text values in "double quotes": `"paper"`
   - numbers without quotes: `50000`
   - a comma at the end of every line except the last one inside `{ }` or `[ ]`
   - lists in square brackets: `["TCS", "INFY"]`
5. Save with **⌘ + S**.
6. **Check for mistakes:**
   ```bash
   .venv/bin/python -W ignore -m engine.cli settings
   ```
   ✅ It ends with `RESULT: settings look good ✅`. If you broke the JSON, it prints the exact line and column and the usual cause, such as a missing comma.

Changes apply at the next scan (within 5 minutes). Nothing needs restarting.

### 5.3 Protected holdings (stocks the algo must never touch)

If you already own shares that the algo must **never buy or sell**, list them in `settings.json`:

```json
"protected_symbols": ["NSE_SYMBOL_1", "NSE_SYMBOL_2", "NSE_SYMBOL_3"],
```

- Use the **NSE trading symbol exactly as Kite shows it**, in capitals, e.g. `"HDFCBANK"`, not "HDFC Bank".
- Protection works in three layers:
  1. the stock is removed from the list of stocks the algo scans
  2. the algo never tries to sell it, at any price
  3. if anything still tried, the order is refused at the last step before it reaches Kite
- It applies in **paper and live** mode.
- To confirm, run `.venv/bin/python -W ignore -m engine.cli settings`. It prints `protected (never bought or sold): …`. The dashboard's **Setup & help** tab also lists them, and the **Trading view** marks them **PROTECTED**.
- To remove protection, delete the symbol from the list, so that it reads `[]` if none are left.

### 5.4 Every setting explained

| Setting | Default | What it does |
|---|---|---|
| `mode` | `"paper"` | `"paper"` = pretend trades only. `"live"` = real orders, **and** needs `KITE_LIVE_CONFIRM` in `.env` |
| `protected_symbols` | `[]` | Stocks that are never bought or sold (see 5.3) |
| `features.edit_*` | `true` | Feature flags: whether the Settings tab may change crossover, universe, protected holdings, max positions, capital (see 5.0) |
| `features.allow_reset` | `false` | Feature flag: shows the **Reset app** button that archives all trades and starts fresh (see 5.0) |
| `features.training_model` | `false` | Feature flag: shows the **Training Model** tab (see 5.0) |
| `starting_capital` | `20000` | Rupees the algo may use. In paper mode, it applies when a new `data/algo.db` is created |
| `max_positions` | `5` | How many stocks it holds at once |
| `per_position_pct` | `20` | % of total equity put into each new stock |
| `data_source` | `"auto"` | `"auto"` = Kite when logged in, otherwise Yahoo. Or `"kite"` / `"yahoo"` |
| `strategy.fast_sma` / `slow_sma` | `6` / `30` | The crossover pair: BUY when the fast SMA crosses above the slow SMA |
| `strategy.high_lookback_days` | `252` | Sessions in "52 weeks": used by buy check 9, and as a sell level unless `exit.high_52w_check_minutes` is `null` |
| `exit.high_52w_check_minutes` | `90` | Minutes between checks of the 52-week high, from 09:15. A stock at or above it at a check is sold. `null` = never |
| `exit.profit_target_pct.large` | `4.98` | SELL a **large-cap** (Nifty 100) position when it's this % above the buy price. `null` = off |
| `exit.profit_target_pct.mid` | `9.98` | Same for **mid caps** (Nifty Midcap 150) |
| `exit.profit_target_pct.small` | `19.98` | Same for **small caps** (Nifty Smallcap 250 and anything outside the lists) |
| `strategy.min_history_days` | `260` | Minimum price history needed (check 1) |
| `verification.min_sma_spread_pct` | `0.1` | Fast SMA must be at least this % above the slow SMA (check 5) |
| `verification.require_close_above_slow` | `true` | Last close must be above the slow SMA (check 6) |
| `verification.require_ltp_above_slow` | `true` | Live price must be above the slow SMA (check 7) |
| `verification.min_avg_turnover_cr` | `1.0` | Minimum 20-day average daily turnover, in ₹ crore (check 8) |
| `verification.max_pct_of_52w_high` | `97.0` | Don't buy if price is already above this % of the 52-week high (check 9) |
| `verification.max_crossover_age_sessions` | `1` | How many sessions old a crossover may be (check 3) |
| `execution.product` | `"CNC"` | Delivery (hold overnight) |
| `execution.limit_buffer_pct` | `0.5` | Limit price = last price ± this % |
| `execution.entry_window_ist` | `["09:20", "15:15"]` | When new buys are allowed. Sells can happen all session |
| `execution.scan_interval_minutes` | `5` | Minutes between scans |
| `execution.watch_seconds` | `10` | Between scans, check the prices of held stocks this often and sell any that reached the profit target. `0` = off; anything from 1 to 3 counts as 3. Needs Kite prices |
| `execution.max_orders_per_day` | `10` | Safety cap. Buys count every order sent, rejected ones included; sells count accepted orders only. Stocks you square off yourself are left out |
| `execution.max_order_value` | `15000` | Safety cap per order, in ₹ |
| `execution.margin_reserve` | `0` | Rupees always left untouched. When the free money minus this reserve can't buy one share, the algo **stops buying** (see the margin check below). Optional: if it's missing, 0 is used |
| `execution.stop_loss_pct` | `null` | `null` = no stop-loss (the original rules). e.g. `15` sells after a 15% fall from the buy price. Easiest on the Settings tab: **Stop-loss %**, or tick **No stop-loss**. The Test run applies it too |
| `universe.indices` | `["NIFTY50"]` | NSE lists to scan. Options: `NIFTY50`, `NIFTYNEXT50`, `NIFTY100`, `NIFTY_MIDCAP150`, `NIFTY_SMALLCAP250`, `NIFTY_MICROCAP250`. Empty = Nifty 50 |
| `universe.refresh_days` | `7` | How often the stock lists are re-downloaded |

## 6. Command reference

```bash
PY settings              # check settings.json for mistakes, show protected holdings
PY settings-get          # the dashboard-editable settings as JSON
echo '{"values":{...}}' | PY settings-check   # check a change (saves nothing)
echo '{"values":{...},"confirmed":true}' | PY settings-set   # check + save (same rules as the Settings tab)
PY status                # mode, cash, positions, pause state (JSON)
PY kite-check            # is Kite up and is the algo connected? (read-only)
PY chart SYMBOL          # chart data used by the Trading view
PY scan                  # one cycle (respects entry window)
PY scan --force          # one cycle, ignore entry window (paper testing)
PY run-day               # the full weekday loop (what launchd runs)
PY report                # write this week's report
PY backtest 3            # replay the rules over the last 3 years
PY backtest 3 --exit-same-day   # what if every buy were sold the same day (prints only, not saved)
PY universe              # refresh constituents
PY pause | PY resume     # kill switch: no new orders, positions kept
PY exit-today-preview    # same as exit-all-preview (kept for older scripts)
PY exit-today            # same as exit-all, but asks you to type EXIT
PY exit-all-preview      # what Exit all trades except Protected would sell, and anything blocking it (JSON)
PY protected             # your protected stocks from Kite holdings, with day change and P&L (JSON, read-only)
PY square-off SYMBOL     # sell ONE algo position without pausing (asks you to type the symbol)
PY exit-all              # pause, then sell EVERY algo position (asks you to type EXIT ALL)
PY reset-preview         # what a reset would archive, and anything blocking it (JSON)
echo '{"confirm_text":"RESET"}' | PY reset   # archive trades and start fresh (needs features.allow_reset)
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
| Yellow **Buys stopped: no margin** badge | The money is used up. Hover over the badge for details. Buying resumes by itself when a position is sold or you add funds in Kite. To keep some cash aside, set `execution.margin_reserve` |
| Dashboard won't open | Mac: `launchctl kickstart -k gui/$(id -u)/com.kitesmaalgo.india.dashboard`. Linux: `systemctl --user restart kitesmaalgo-india-dashboard`. Windows: `Stop-ScheduledTask 'KiteSmaAlgoIndia Dashboard'; Start-ScheduledTask 'KiteSmaAlgoIndia Dashboard'`. Then check `logs/dashboard.err.log` |
| No scans today | Is it a holiday in `data/holidays.json`? Was the Mac asleep or off at 09:10? See `logs/engine.log`. Start by hand: Mac `launchctl kickstart gui/$(id -u)/com.kitesmaalgo.india.engine`, Linux `systemctl --user start kitesmaalgo-india-engine`, Windows `Start-ScheduledTask 'KiteSmaAlgoIndia Engine'` |
| Windows: `running scripts is disabled` | Start the installer with `powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1`. More Windows fixes: [Windows guide → Troubleshooting](../windows/WINDOWS_GUIDE.md#8-troubleshooting) |
| First scan of the day takes minutes | Normal: it is downloading price history. Log in to Kite before 09:10 to have most of it ready by the open. Your holdings are checked every 10 seconds meanwhile |
| `env_file` ❌ / `api_key_secret` ❌ | See [Kite setup → Troubleshooting](../kite-setup/KITE_CONNECT_SETUP.md#part-9-troubleshooting). On Windows the file is often saved as `.env.txt` |
| Linux: services stop when I log out | Lingering is off. Run `sudo loginctl enable-linger $USER` |
| "Kite not logged in today" | Click **Log in to Kite**. Tokens expire ~6 AM daily |
| Login redirect fails | The redirect URL in the Kite developer console must be exactly `http://127.0.0.1:5006/api/kite/callback` |
| Badge shows "LIVE (monitor only)" | `mode` is live, but either `KITE_LIVE_CONFIRM` isn't set exactly or you're not logged in |
| Orders `REJECTED` | Read the reason in the **Orders** tab. Common causes: insufficient funds, static IP not registered, price outside the circuit band |
| `No IPs configured for this app` | Add your public IP (shown by **Test Kite**) to your app in the Kite developer console. Buys retry by themselves every 15 minutes |
| Yellow **Buys stopped: order refused** badge | A buy failed. Hover for Kite's message. Buying pauses for 15 minutes and then retries; sells continue |
| Scan says "0 bought (no free slots: 5/5 positions held)" | Normal: all position slots are full. New buys start when a position sells, or raise **Max positions** |
| Scan says "daily order cap … reached" | Today's order cap is used up (rejected orders count). Buys restart tomorrow, or raise **Max orders per day** |
| "Kite permission/insufficient" in log | No historical-data entitlement. Candles fall back to Yahoo automatically |
| Yahoo errors / 429 | Rate limited. The next cycle retries; the day's candles are cached in `data/cache/` |
| `settings.json is not valid JSON` | Run `PY settings`. It shows the line with the mistake, usually a missing or extra comma |
| A protected stock still appears | Check the spelling matches Kite's NSE symbol, then run `PY settings` |
| Wrong cash/positions after testing | Settings tab → switch on **Reset button** → **Reset app** (type `RESET`). The old data is archived, then click **Resume** |
| Reset button greyed out | Switch on the **Reset button** feature flag. In live mode it is also refused while the algo holds real-money positions |

## 9. Emergency stop

1. **To stop new orders:** click **Pause** in the dashboard (or run `PY pause`). Positions are kept.
   **To also sell everything the algo holds** (protected stocks kept): click **Exit all trades except Protected** ([how it works](#exit-all-trades-except-protected-kill-switch-that-sells)).
2. To stop the engine completely: Mac `launchctl bootout gui/$(id -u)/com.kitesmaalgo.india.engine`; Linux `systemctl --user stop kitesmaalgo-india-engine` (add `systemctl --user disable --now kitesmaalgo-india-engine.timer` to stop future days); Windows: see [Windows guide → Emergency stop](../windows/WINDOWS_GUIDE.md#7-emergency-stop)
3. All other open positions stay in your Kite holdings. Exit them manually in Kite if needed, and they'll stop being tracked once sold.

## 10. Versions and releases

- Current version: the `VERSION` file at the repo root, also shown in the dashboard header.
- What changed in each version: [docs/changelog/CHANGELOG.md](../changelog/CHANGELOG.md).
- Releasing a change: `./scripts/release.sh patch|minor|major "summary"`, then `git push --follow-tags`.
- Updating your install to the latest version: `git pull`, then `./scripts/install_mac.sh` (Linux: `./scripts/install_ubuntu.sh`, Windows: `powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1`). Your `settings.json`, `.env` and `data/` are kept.

## 11. Uninstall

```bash
./scripts/uninstall_mac.sh     # Mac: removes launchd jobs + the .app; keeps data/
./scripts/uninstall_ubuntu.sh  # Linux: removes the systemd units + launcher; keeps data/
# Windows (PowerShell): powershell -ExecutionPolicy Bypass -File scripts\uninstall_windows.ps1   (tasks + shortcuts; keeps data\)
```

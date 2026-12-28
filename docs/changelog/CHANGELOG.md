# Changelog

Every change to this repository is listed here, newest first.

## How versions work

Versions follow **MAJOR.MINOR.PATCH** ([Semantic Versioning](https://semver.org)):

| Part | Goes up when… | Example |
|---|---|---|
| **MAJOR** | A change could break an existing setup, e.g. a renamed setting with no fallback | 1.x.x → 2.0.0 |
| **MINOR** | A new feature or behaviour change that keeps existing setups working | 1.3.x → 1.4.0 |
| **PATCH** | Docs, fixes or small tweaks | 1.4.0 → 1.4.1 |

- The current version is in the [`VERSION`](../../VERSION) file at the repo root, and is shown in the dashboard header.
- Each release has a git tag (`v1.4.0`, …). See the repo's **Tags** page, or run `git tag`.
- **To release a change:** run `./scripts/release.sh patch|minor|major "One-line summary"`. It bumps `VERSION`, adds a dated entry at the top of this file, commits, and tags. Then fill in the details and `git push --follow-tags`.

---

## [1.21.1] - 2026-12-28
### Fixed
- **Held stocks are now checked while the day's price history downloads.** The first scan of the day downloads about 750 stocks from Kite, which takes several minutes. Until it finished, no profit target was checked. Now holdings are checked every 10 seconds during it.
- **A slow answer from Kite no longer throws the download away.** Each request is tried up to 4 times, and progress is saved every 25 stocks, so the next scan asks only for what's missing. Two scans at once share the work.
### Changed
- **The download starts before the market opens** if you have logged in to Kite by then: from 09:10, when the engine starts. A login between 09:10 and 09:15 is noticed within about 20 seconds. The market open is never delayed; the first scan downloads whatever is left.
### Added
- 18 tests on a simulated slow Kite (150 in all).
### Unchanged
- What is bought and sold, and at which price. Only targets are checked during the download, as between scans.

## [1.21.0] - 2026-12-23
### Added
- **Training Model tab: pretend account.** ₹50,000 that follows the model's picks, with its holdings, sales and next purchases. A table compares it with this app and the paper trial from the same starting day, leaving out capital added or withdrawn. Needs signal model v0.3.0; no real orders.
- A link to the signal-model repository at the top of the tab.
- 2 tests (132 in all).
### Unchanged
- Trading. No order rule changed.

## [1.20.0] - 2026-12-23
### Added
- **Training Model tab**, next to Setup & help, behind a new feature flag that is **off** by default (Settings → Feature flags, or `features.training_model`). It shows the status of the separate signal-model project: last run, last and next training, how the model compares with simple rules, the latest scored signals and its log.
  - View only: it reads that project's saved results and can't run or change it. The scores are not used for any order.
  - With the flag off, the tab is hidden and nothing is read. If the project isn't on this computer, the tab says so.
  - It looks in the folder next to this one; set `SIGNAL_MODEL_DIR` for the dashboard to change that.
- 4 tests (130 in all).
### Unchanged
- Trading. No order rule changed.

## [1.19.0] - 2026-12-23
### Added
- **Test run → Paper trial.** A sub-tab that shows a separate paper-trading app running on the same computer: its equity, return, positions, orders and latest log lines, with a link to open it. The test run on past prices is now under **Past prices**.
  - View only: the dashboard sends nothing but reads, only to this computer, and an app that isn't in paper mode is never shown.
  - It looks on port 5008; set `PAPER_PORT` for the dashboard to change that. With no paper app running, the tab says so and nothing else changes.
- 4 tests (126 in all).
### Unchanged
- Trading. No engine file, setting or order rule changed.

## [1.18.0] - 2026-12-23
### Added
- **Held stocks are checked every 10 seconds between scans, and sold at once if they reach their profit target.** Before, a price that touched the target and fell back between two 5-minute scans was missed.
  - Same rules as the scan: protected stocks are never sold, nothing is sold while paused, and the daily order cap applies. Buys and the stop-loss stay on the 5-minute scan.
  - If Kite refuses a sell, that stock is left for 5 minutes before the next try here.
  - After each such sale, the engine log says whether the 5-minute scan alone would have missed it.
  - Needs Kite prices. Change or switch it off with `execution.watch_seconds` (default 10, `0` = off). A very short spike, or one that ends before the order fills, can still be missed.
- **Settings → 52-week high: check every (minutes).** 90 by default, 5 to 360, or blank to switch it off (`exit.high_52w_check_minutes`).
### Changed
- **The 52-week high is now checked every 90 minutes (10:45, 12:15, 13:45, 15:15) instead of at every scan**, so a breakout has time to run. A stock at or above its high at a check is sold; one that touched it and fell back is kept. This applies to open positions from the first scan after updating, with no change to `settings.json`.
  - The profit target comes first and is never held back. If a sell at the high doesn't go through, that stock is tried again at the next scan.
  - A check missed while the engine was stopped or paused is done once, at the next scan that may sell.
- With a blank target and nothing else switched on, those stocks are held until you sell them yourself. Settings warns about this.
- The Test run sells at the 52-week high only when the day closes at or above it, since daily prices can't show the 90-minute checks. The **Sells at** column and charts follow the setting. Buy check 9 (price at most 97% of the 52-week high) is unchanged.
- 29 tests (122 in all).

## [1.17.0] - 2026-12-22
### Added
- **Square off one stock.** The **Open positions** table has a **Square off** column: pick a stock, click **Square off**, check the details and confirm. The app sells all of that position and carries on trading, so the next scan can use the free slot and money.
  - Same rules as the kill switch: limit orders at 0.5%, 1%, then 2% below the live price, never under the lower circuit limit, and never more shares than Kite shows. Protected stocks can't be picked.
  - The stock isn't bought again on the same crossover, only on a new one.
  - Terminal: `PY square-off SYMBOL` and `PY square-off-preview SYMBOL`.
### Changed
- **Max orders per day** no longer counts a stock you square off yourself: neither the sale nor that day's buy of it. A position sold only in part keeps its buy in the count until the rest is squared off. The algo's own sells and the kill switch count as before.
- 16 tests (93 in all).

## [1.16.2] - 2026-12-22
### Fixed
- **The weekly report no longer counts capital you add or withdraw as profit or loss.** Raising the algo capital mid-week used to show as a huge week return.
  - Week return is now the week's profit divided by the starting equity plus any capital added that week. The report also says how much capital was added or withdrawn.
  - Each equity point now stores the capital at that moment. Points saved earlier are filled in from the settings changes in the engine log.
  - Reports already written keep their old figure until they are generated again.
- 6 tests (77 in all).

## [1.16.1] - 2026-12-21
### Fixed
- **The kill switch no longer prices a sell order under the stock's lower circuit limit.** Kite rejects such orders ("order price is lower than the current lower circuit limit"), so a stock trading near its limit stayed unsold. Each try now reads the limit with the live price and stops there.
  - If nobody buys at the limit, the result says so. A stock locked at its lower circuit still can't be sold until buyers return.
  - If Kite doesn't return the limit, the exit goes ahead with the last price, as before.
- 4 tests (71 in all).

## [1.16.0] - 2026-12-20
### Added
- **Protected stocks sub-tab** on the Positions tab, between **Open positions** and the kill switch. Read-only: it never places, changes or cancels an order.
  - Lists each protected stock you hold in Kite with quantity, average and last price, **day change** (₹ and %), **total P&L** (₹ and %), and a total row.
  - **Held since · days:** Kite doesn't report when you bought a stock, so you set the date once per stock and the tab counts the days held. Dates are saved in `data/protected_since.json`.
  - **Right panel**, like the Overview tab: tiles for current value, invested, total P&L and day change, a chart of their total value (one point per day the tab reads Kite, with the invested amount as a dashed line), and each stock's share of the total.
  - Reads your Kite holdings (settled and T1 shares) when Kite is logged in. Otherwise it shows the last read and its time. A protected stock you don't hold is flagged.
- Engine commands `protected` and `protected-since`; dashboard routes `GET /api/protected` and `POST /api/protected/since`.

## [1.15.1] - 2026-12-20
### Changed
- **Kill switch renamed "Exit all trades except Protected (N)"**, on the top button, its dialog and the Positions sub-tab, so the name says protected stocks are kept. What it sells is unchanged.
- **N now counts only the stocks it would sell.** Protected stocks are no longer counted.

## [1.15.0] - 2026-12-20
### Added
- **Exit all trades (kill switch).** A new red **Exit all trades · kill switch** sub-tab on the Positions tab, next to **Open positions**. It pauses trading, then sells **every** position the algo holds, whenever it was bought.
  - It lists each stock with its buy date, quantity and P&L first, and the button stays locked until you type **EXIT ALL**.
  - Protected holdings and shares you bought yourself are never sold. In live mode each sale is capped at what Kite shows in your account: holdings (including T1) plus today's positions.
  - The same limit-order retries, order lock and stay-paused behaviour as before.
  - Terminal: `PY exit-all` and `PY exit-all-preview`.
- **Tests that the app never sells protected holdings or shares you bought yourself in Kite** (`tests/test_never_sold.py`), on every path that sells: the scan (profit target, 52-week high, stop-loss), both kill-switch buttons, the order guard, and the Test run. This includes a protected stock you bought directly in Kite and never through the app: it is never listed, bought, sold or adopted as an algo position, at any price. Each test was checked by breaking the safeguard it covers and seeing it fail.
- 24 tests (57 in all). The exit tests now check that both buttons sell every position except protected stocks.

### Changed
- **The top kill-switch button now sells every position, not just today's buys.** It's renamed **Exit all trades (N)**, and sells everything the algo holds except protected stocks: the same as the Positions sub-tab. It keeps its two-click confirm; the sub-tab asks you to type EXIT ALL. Shares you bought yourself in Kite are still never sold.
- The Test run now leaves out protected holdings itself, as live trading does. Before, it relied on the caller having removed them; every caller already did, so results don't change.

## [1.14.1] - 2026-12-20
### Fixed
- **A partial index-list download was kept for a week.** If one NSE list (e.g. Midcap 150) failed to download during the weekly refresh, all its stocks counted as small-cap (19.98% profit target instead of 9.98%) until the next refresh. Now the last good list is kept for that size, and the download is retried an hour later. Positions keep the size they were bought with, as before.
- 2 tests (33 in all).

## [1.14.0] - 2026-12-20
### Added
- **Stop-loss on the Settings tab.** A **Stop-loss %** field (0.5–90) with a **No stop-loss** tick-box, ticked (off) by default.
  - The review explains the effect: at the next scan, any position the algo bought that is already that far below its buy price is sold. Protected holdings are never sold.
  - Turning it on or changing it in live mode needs a typed CONFIRM; switching it off doesn't.
  - Setup & help states the stop-loss in use, or "No stop-loss".
- 13 tests (31 in all).

### Fixed
- **The Test run ignored the stop-loss.** `execution.stop_loss_pct` was applied by the live scan but never by the test run. Now:
  - a day that touches both the stop and a target counts as stopped out (the cautious choice)
  - a gap down is filled at the open
  - the Exits tile, the trade list and the run's settings line show stop-loss exits
- A settings request without the stop-loss field, such as a dashboard page opened before this version, keeps the saved stop-loss instead of switching it off.

### Unchanged
- With the stop-loss off (the default): the same scans in 17 situations, test runs in 4 setups and settings checks on 112 changes as v1.13.1. The live stop-loss rule itself is unchanged.

## [1.13.1] - 2026-12-18
### Changed
- **Readability pass, no change in behaviour.** The 142-line scan in `runner.py` is now eight named steps: pick the broker, check sells, find signals, decide whether to buy, check money, place buys. The backtest, the Kite health check and the settings checker are split the same way. The dashboard's longest lines are broken up.
- **How "no change" was checked:** full scans in 17 situations on real past prices (paper, live, paused, watch-only, no slots, no money, daily cap, refused and unfilled orders), the backtest in four setups, the settings checker on 112 proposed changes, the health check in 7 situations, and every dashboard screen. Each gave the same result before and after.

### Fixed
- **Positions tab with no positions** showed the text `${smaLbl()}` instead of the SMA lengths.

## [1.13.0] - 2026-12-17
### Added
- **Exit today's trades.** A red button that pauses trading, then sells everything the algo bought today. Older positions, protected holdings and your own shares are kept. It shows the list before selling and the result for each stock afterwards. Also `engine.cli exit-today`. See [Runbook](../runbook/RUNBOOK.md#exit-todays-trades-kill-switch-that-sells).
- **`backtest 3 --exit-same-day`:** what if every buy had been sold the same day. Prints only; the saved test run is kept.
- **Offline tests** in `tests/` with a simulated Kite: `.venv/bin/python -W ignore -m unittest discover -s tests`.

### Fixed
- **Orders that fill around the 60-second cancel are recorded.** Before, shares filled just before the cancel, or a partly filled order, were logged as rejected and not tracked.
- **A brief network error while waiting for a fill** no longer stops the scan with the order unrecorded.
- **One order at a time.** The engine, a manual scan and an exit share a lock, so the same shares can't be sold twice.

## [1.12.2] - 2026-12-15
### Added
- **Architecture diagrams.** `docs/architecture/` has three images: the architecture, the API calls behind each dashboard action, and the data flow of one scan. Linked from both READMEs.

## [1.12.1] - 2026-12-15
### Fixed
- **Pause is checked again right before every live order.** While the pause file exists, no buy or sell is sent to Kite, whichever scan started it. The log shows `BLOCKED LIVE ...: trading is paused`. Added after a manual scan sent a live order while trading was paused (Kite refused it). The cause of that is not yet known.
- **Pausing during a scan stops the remaining buys.** Before, pause was only read when the scan started.
- **Settings -> Review & save works in live mode.** Ticking "I understand" or typing CONFIRM counted as a new settings edit and wiped the review panel, so live-mode changes could not be saved. Enter in the CONFIRM box now saves instead of re-running the review.

## [1.12.0] - 2026-12-07
### Added
- **Windows support.** `scripts/install_windows.ps1`, plus `install_windows.sh` to run it from Git Bash. It creates two Task Scheduler tasks for the signed-in user, with no admin rights needed:
  - **KiteSmaAlgoIndia Engine:** Mon–Fri 09:10 IST, converted to the PC's time zone. It wakes the PC, starts late if missed, and keeps the PC awake while it runs.
  - **KiteSmaAlgoIndia Dashboard:** starts at sign-in and restarts if it stops.

  The installer also adds a Start-menu shortcut, creates `.venv`, installs the libraries, checks for Python 3.9+ and Node 22.13+, and supports `-DryRun`. `scripts/windows/` holds the hidden launcher and the `.cmd` job files. `uninstall_windows.ps1` removes everything except your data.
- **[Windows guide](../windows/WINDOWS_GUIDE.md)**: prerequisites (winget or downloads), quick start, what gets installed, power settings, `.env`, commands, emergency stop, troubleshooting, update and uninstall.
- **`.env` setup for macOS, Ubuntu/Linux and Windows** in [Kite setup → Part 4](../kite-setup/KITE_CONNECT_SETUP.md#part-4-put-your-api-key-and-secret-into-env):
  - create and edit the file (TextEdit / nano / Notepad) and lock it (`chmod 600` / `icacls`);
  - one-line commands to set `KITE_LIVE_CONFIRM`;
  - environment variables as an alternative (systemd `EnvironmentFile`, Windows user variables).
- Quick start for Windows in both READMEs; Runbook section 1.2 Windows; Windows commands in troubleshooting, emergency stop, update and uninstall.
### Changed
- **`.env` edits reach the running engine at the next scan**, including switching `KITE_LIVE_CONFIRM` on or off. Before, the engine kept the values it read at 09:10.
- **A real environment variable overrides the same line in `.env`.** `kite-check` accepts environment variables when there is no `.env`, and so does the dashboard's "API key set" check.
- `.env` is read as UTF-8, and tolerates a Windows Notepad BOM, CRLF line endings, `export KEY=value` and quoted values.
- The dashboard runs Python from `.venv\Scripts\python.exe` on Windows, and always in UTF-8 mode. Engine commands typed by hand on Windows switch to UTF-8 mode by themselves, because `settings.json` contains ₹.
- `.gitattributes` keeps `.sh` files LF and `.cmd`/`.ps1` files CRLF on every system.

## [1.11.1] - 2026-12-07
### Docs
- **Quick start split into macOS and Ubuntu/Linux steps** in `README.md` and `docs/readme/README.md`. The Linux steps install git/curl/python3-venv with apt and Node 22 with nvm, then run `install_ubuntu.sh` before the test commands (it creates `.venv` and `settings.json`). They also cover `xdg-open` and the SSH tunnel for headless servers. The "How it works" diagram mentions systemd.

## [1.11.0] - 2026-12-07
### Added
- **Ubuntu/Linux installer: `scripts/install_ubuntu.sh`** (and `uninstall_ubuntu.sh`). It sets up the same things as the Mac installer, as systemd user services: the engine timer at 09:10 Asia/Kolkata Mon–Fri (runs at boot if the machine was off), the always-on dashboard on 127.0.0.1:5006, and an app-menu launcher. It also creates `.venv`, installs the Python libraries, checks for Node 22.13+, blocks sleep during the trading day where allowed, and turns on lingering so the services run without a login. `--dry-run` prints the unit files and changes nothing. Runbook section 1.1 covers headless servers (SSH tunnel for the dashboard and Kite login, register the server's IP with Kite).
### Changed
- Engine pop-up notifications use `notify-send` on Linux desktops (macOS unchanged).
- Docs say Node 22.13+ (the first version with `node:sqlite` available without a flag).

## [1.10.1] - 2026-12-07
### Fixed
- **Failed buys no longer flood Kite.** Before, when Kite refused orders (e.g. "No IPs configured for this app"), every 5-minute scan sent one order per verified signal, 12+ at a time. Now the first failed buy stops buying for that scan, and buys wait **15 minutes** before retrying. The dashboard shows **Buys stopped: order refused** with Kite's message, and the Engine log shows the next try time. Sells are not affected.
- **The daily order cap counts rejected buy orders.** Before, only accepted orders counted, so 34 orders were sent on a day capped at 10. Sells still count accepted orders only, so failed buys can never block an exit.
- **Settings changes reach the running engine at the next scan.** Before, the all-day loop read `settings.json` once at 09:10 and ignored Settings-tab changes until the next day, while manual scans used the new values. A broken file keeps the last good settings and logs a warning.
- **Skipped buys say why.** The scan line now ends with the reason, e.g. "0 bought (no free slots: 5/5 positions held)", "(buys on hold until 12:00 after a failed order)" or "(daily order cap 10 reached…)".
### Docs
- Static IP is now listed as required in the go-live steps, plus troubleshooting rows for the new messages.

## [1.10.0] - 2026-12-07
### Changed
- **Default algo capital is now ₹20,000** (was ₹50,000) for new installs: `settings.template.json`, the docs and the AI prompt. With 5 positions at 20% each, a buy is about ₹4,000.
- Existing `settings.json` files keep their value. Change it on the Settings tab: **Algo capital** (lowering it withdraws the difference from the algo's uninvested cash).

## [1.9.0] - 2026-12-07
### Added
- **Reset app** card on the Settings tab: one button archives the algo's trading history and starts fresh with the algo capital (e.g. after paper testing, before going live).
  - Clears orders, open positions, signals, the equity curve, the engine log and old weekly reports. Cash goes back to the algo capital.
  - Keeps `settings.json`, protected holdings, the Kite login, the universe lists and the test-run results.
  - A copy of the database goes to `data/archive/algo-reset-…db` first (a consistent copy, safe while the engine runs). Backups are never overwritten.
  - Trading is **paused** afterwards; click **Resume** to start.
- **New feature flag `features.allow_reset`**, **off by default** (also when missing from an older `settings.json`). The card is locked until you switch it on.
- **Safety checks**, enforced on the server:
  - the word `RESET` must be typed, and the browser asks once more;
  - in **live mode**, a reset is refused while the algo holds positions bought with real money, because the algo would forget them. Leftover paper positions don't block it;
  - a reset never sells or touches shares in your Kite account.
- Commands: `engine.cli reset-preview` and `engine.cli reset` (JSON on stdin), with the same rules as the dashboard.
### Docs
- Runbook 5.0 (Reset app), the going-live steps, the command reference, troubleshooting, Kite setup and the READMEs now use the Reset button instead of renaming `data/algo.db` by hand.

### Backtest (unchanged strategy, current settings: SMA 6/30, ₹50,000, 4 lists, Dec 2024 → Dec 2026)
- Return **−12.5%**, max drawdown −23.4%, 7 closed trades (all profitable; 4 target / 3 52-week high), avg hold 208 days. Identical to 1.8.0, as expected: a reset changes the algo's records, not its rules.

## [1.8.0] - 2026-12-07
### Added
- **Feature flags:** a new card at the top of the Settings tab with five switches that lock or unlock dashboard editing:
  - crossover settings (fast/slow SMA)
  - universe
  - protected holdings
  - max positions
  - algo capital
- **How locking works:**
  - Locked fields are greyed out with 🔒, and changes are refused on the server, from the dashboard or `settings-set`. The saved value keeps being used.
  - Each switch saves immediately and is logged.
  - Unlocking must be its own save: a save that unlocks a group and changes it at the same time is refused.
  - Stored in the new `features` section of `settings.json`. If it's missing, all flags are on.
- **Universe switches** for six NSE lists, with a live count of stocks to scan:
  - **Nifty 50 is the default and always on.**
  - Optional: Nifty Next 50, Nifty 100, Nifty Midcap 150, Nifty Smallcap 250, and the new **Nifty Microcap 250**.
### Changed
- New-install defaults (template): universe **Nifty 50**, max positions **5**, algo capital **₹50,000**. Existing `settings.json` files keep their values.
- An empty universe means Nifty 50.

### Backtest by universe (SMA 6/30, ₹50,000, Dec 2024 → Dec 2026)
| Universe (SMA 6/30, ₹50,000, size targets on) | Stocks | Return | Max drawdown | Closed trades | Exits (target / 52w high) | Avg hold |
|---|---|---|---|---|---|---|
| **Nifty 50 only (new default)** | 49 | **+6.0%** | **−11.2%** | 27 (all profitable) | 22 / 5 | 80 days |
| Nifty 50 + Next 50 | 98 | +5.3% | −14.0% | 30 (93% profitable) | 25 / 5 | 84 days |
| Nifty 50 + 100 + Midcap + Smallcap | 494 | −12.5% | −23.4% | 7 (all profitable) | 4 / 3 | 208 days |
| All six lists (+ Microcap 250) | 744 | −12.3% | −24.4% | 9 (all profitable) | 4 / 5 | 162 days |

## [1.7.0] - 2026-12-07
### Changed
- **New sell rule.** Sell at the 52-week high **or** at a profit target that depends on company size, whichever comes first:
  - **Large cap** (Nifty 100): **+4.98%** over the buy price
  - **Mid cap** (Nifty Midcap 150): **+9.98%**
  - **Small cap** (Nifty Smallcap 250, and anything outside these lists): **+19.98%**
- **How size is decided:** it comes from NSE's market-cap-ranked index lists, refreshed weekly. It's fixed when the stock is bought and stored with the position (new `cap_class` column, added automatically). Existing positions are classified at the first scan.
### Added
- New settings section `exit.profit_target_pct` (large / mid / small; `null` = off). An older `settings.json` without it uses the defaults above.
- The three targets are on the **Settings** tab. Changes apply to open positions at the next scan.
- **Dashboard:**
  - Positions show the size class and "Sells at" (the nearer exit).
  - The Trading view draws the profit-target line for held stocks.
  - The Test run tab shows why each trade was sold (target or 52-week high), the size class, and the target settings used.
- The backtest uses the same rule: it sells at the lower level reached, or at the open on a gap up.
### Fixed
- Target prices are rounded to the paisa, so a price exactly at the target triggers the sell.

### Backtest (same data, SMA 5/20, ₹50,000, Dec 2024 → Dec 2026)
- 52-week high only: **−25.2%**
- With the size targets: **−24.5%**
- Max drawdown is −33.8% in both cases. Losses come from positions with no stop-loss.

## [1.6.0] - 2026-12-07
### Added
- **Margin check before buys.** The algo stops buying when the money is used up:
  - **Paper mode:** the algo's own cash.
  - **Live mode:** the smaller of the algo's cash and the **free equity margin in your Kite account**.
  - In both modes, minus the new optional `execution.margin_reserve` (₹ always kept free, default 0).
- **What happens when buying stops:**
  - Remaining signals are skipped for that scan; sells continue.
  - The dashboard shows a yellow **Buys stopped: no margin** badge.
  - The Engine log gets one line, and a macOS notification is sent at most once a day.
  - Buying resumes by itself when money is free again.
  - If Kite's margin can't be read, no buys are made that scan (fail-safe).
### Fixed
- Order sizing now includes the limit-price buffer in live mode, so the worst-case cost of a buy stays inside the available money.
- An older `settings.json` without `margin_reserve` still passes `engine.cli settings`.

## [1.5.0] - 2026-12-07
### Added
- **Settings tab** in the dashboard. Change these without editing any file:
  - protected holdings
  - algo capital
  - max positions, max orders per day and max order value
  - fast/slow SMA
  - the index lists to scan
- **How saving works:**
  - **Review changes** shows *Now → New*, errors and warnings before anything is saved.
  - Risky changes need an explicit "I understand": protecting a stock the algo holds, or removing a protection. In live mode, any change that raises risk also needs the word `CONFIRM` typed.
  - Each save is atomic, keeps the `_help` notes, backs up the previous file to `data/archive/` and logs the change.
- **Changing capital** adds or withdraws the difference from the algo's uninvested cash. Before, a new `starting_capital` was silently ignored once the account existed. A hand-edited mismatch is shown and fixed on the next save.
- **Re-run test run** button on the Test run tab, and after SMA or index changes. The Test run tab shows the settings each run used.
- Commands: `engine.cli settings-get`, `settings-check` and `settings-set`, which use the same rules as the dashboard.
### Changed
- Dashboard labels (header, Signals columns, help) follow your SMA lengths and index lists instead of always saying 6/30.
- The dashboard only answers requests addressed to localhost, which blocks DNS-rebinding attacks.
- `mode` (paper/live) stays file-only on purpose.

## [1.4.0] - 2026-12-06
### Added
- **Beginner 9 AM guide:** [`docs/daily/DAILY_9AM_GUIDE.md`](../daily/DAILY_9AM_GUIDE.md). What to do each market morning, whether a login is needed (paper: no; live: yes, once a day), FAQs and fixes.
- **Versioning:** `VERSION` file, this changelog, git tags for every release, and `scripts/release.sh` for future releases.
- The dashboard header shows the running version.

## [1.3.1] - 2026-12-06
### Docs
- The daily 9 AM checklist and the "Do I need to log in every day?" answer were added to the README, the Runbook (section 2), Getting Started and the Kite setup guide.

## [1.3.0] - 2026-12-06
### Changed
- **Settings renamed for clarity:** `config.example.json` → **`settings.template.json`** (shared template with built-in `_help` notes), and `config.json` → **`settings.json`** (your private, git-ignored copy; protected holdings live here).
- Backwards compatible: `config.json` is still read if `settings.json` doesn't exist, and the installer renames it automatically.
### Added
- `engine.cli settings`: validates `settings.json`, points to the exact line of a JSON mistake, and lists protected holdings.
- A settings section in the README, a full settings reference in Runbook section 5, and editing tips in Getting Started.

## [1.2.0] - 2026-12-06
### Added
- **Trading view** dashboard tab: a per-stock chart with close, SMA 6, SMA 30, the 52-week-high sell line, bullish-crossover markers and the algo's buy/sell markers, plus the 9 checks at signal time and on the latest candle.
- **Kite health check:** `engine.cli kite-check` and the dashboard **Test Kite** button. A read-only check that Kite is reachable, credentials are set, today's login is valid, and profile, funds, quotes, historical data and holdings work, plus your public IP and trading mode.
### Changed
- Kite Connect setup guide rewritten: developer account, app creation, API key/secret, health check, static IP, DDPI, going live.
- Documentation reorganized into `docs/readme/`, `docs/kite-setup/`, `docs/runbook/` and `docs/prompt/`. The root README is now a landing page.

## [1.1.0] - 2026-12-06
### Added
- **Protected holdings** (`protected_symbols`): removed from the universe and blocked at the order layer for BUY and SELL, in paper and live mode.
- Beginner guide (`GETTING_STARTED.md`), Zerodha setup guide, and shareable AI prompts (`PROMPT.md`).
### Changed
- The universe is now the NSE lists directly: Nifty 100, Nifty Midcap 150, Nifty Smallcap 250.
- Personal settings are no longer committed; a template is shipped instead.

## [1.0.0] - 2026-12-05
### Added
- First release. A Python engine with:
  - 6/30 SMA crossover entries on completed daily candles, with 9 verification checks
  - 52-week-high exits
  - a paper broker and a Kite Connect broker (CNC limit orders)
  - safety guards and a SQLite state store
- Node.js dashboard (no npm dependencies): Overview, Positions, Signals, Orders, Weekly reports, Test run, Setup.
- Weekly HTML/JSON reports, a 3-year daily-bar backtest, and a macOS launchd scheduler (weekdays 09:10 IST) with a Mac app.
- README and Runbook.

# India Kite Trading Algo — SMA 6/30 Crossover
> ⚠️ This, one MUST try at one`s own risk, this is not an investment advice.


**Version:** see [`VERSION`](VERSION) · [Changelog](docs/changelog/CHANGELOG.md)

An autonomous equity-delivery algo for **Zerodha Kite** that runs on your **Mac, Ubuntu/Linux machine or Windows PC** on weekdays during Indian market hours. It comes with a local dashboard, a Trading view, weekly reports and a historical test run.

- **Buy:** the 6-day SMA crosses above the 30-day SMA on a completed daily candle, and the signal passes 9 verification checks.
- **Sell:** the price reaches a profit target set by company size: large cap +4.98%, mid cap +9.98%, small cap +19.98% over the buy price. Also at the 52-week high, checked every 90 minutes (adjustable, or off).
- **Universe:** Nifty 50 by default. Nifty Next 50, Nifty 100, Midcap 150, Smallcap 250 and Microcap 250 can each be switched on from the dashboard.
- **Feature flags:** lock or unlock dashboard editing of crossover settings, universe, protected holdings, max positions and capital, and the **Reset app** button (off by default).
- **Reset app:** one button archives all trades and starts fresh with the algo capital, e.g. before going live.
- **Exit all trades except Protected:** a red kill switch (top of every page, and a sub-tab under Positions) that pauses trading and sells every position the algo holds, except protected stocks ([how it works](docs/runbook/RUNBOOK.md#exit-all-trades-except-protected-kill-switch-that-sells)).
- **Protected holdings:** stocks you list are never bought or sold. Positions → **Protected stocks** shows them from your Kite holdings with day change, total P&L, days held and an overview panel (read-only).
- **Paper trading by default.**


## Documentation

| Folder | What's inside |
|---|---|
| 📘 **[docs/readme/](docs/readme/)** | [Project overview](docs/readme/README.md): strategy, the 9 checks, safety layers, test results, limitations. Also the [beginner guide](docs/readme/GETTING_STARTED.md), which covers install to first paper scan |
| 🔑 **[docs/kite-setup/](docs/kite-setup/)** | [Kite Connect setup](docs/kite-setup/KITE_CONNECT_SETUP.md): developer account, app, **`.env` with API key, secret and live confirm on macOS, Ubuntu and Windows**, the **"is Kite up?" health check**, static IP, DDPI, going live |
| 🪟 **[docs/windows/](docs/windows/)** | [Windows guide](docs/windows/WINDOWS_GUIDE.md): prerequisites, quick start, `install_windows.ps1` / `install_windows.sh`, `.env`, commands, troubleshooting |
| 🗺️ **[docs/architecture/](docs/architecture/)** | [Architecture diagrams](docs/architecture/ARCHITECTURE.md): how the parts fit together, what each button calls, and the data flow of one scan |
| 🛠️ **[docs/runbook/](docs/runbook/)** | [Runbook](docs/runbook/RUNBOOK.md): daily routine, dashboard guide, config reference, commands, troubleshooting, emergency stop |
| ☀️ **[docs/daily/](docs/daily/)** | [What to do at 9 AM](docs/daily/DAILY_9AM_GUIDE.md): beginner's morning routine. Paper mode needs nothing; live mode needs one Kite login per market day |
| 📝 **[docs/changelog/](docs/changelog/)** | [Changelog](docs/changelog/CHANGELOG.md): every version and what changed (current version in [`VERSION`](VERSION)) |
| 🤖 **[docs/prompt/](docs/prompt/)** | [Shareable AI prompts](docs/prompt/PROMPT.md): have an AI assistant set this up for you, or rebuild it from a spec |

## What do I need to do every day?

| Mode | At 9 AM on market days |
|---|---|
| **Paper** (default) | **Nothing.** No login needed; it runs by itself |
| **Live** (real orders) | **Log in to Kite once, before 09:15 IST**: dashboard → **Log in to Kite** → **Test Kite**. Zerodha's login expires daily around 6 AM and must be done by you (password + TOTP). If you skip it, the algo places **no** buys or sells that day |

Keep the computer on, plugged in and awake 09:15–15:30 (Windows: also signed in; locking is fine). Beginner guide: **[What to do at 9 AM](docs/daily/DAILY_9AM_GUIDE.md)**.

## Your settings file

| File | What it is |
|---|---|
| [`settings.template.json`](settings.template.json) | Shared template with help notes and no personal data. Don't edit it |
| `settings.json` | **Your private settings**: mode, capital, and the stocks the algo must never touch (`protected_symbols`). Created by the installer and never uploaded to GitHub |

**Easiest:** change it on the dashboard's **Settings** tab. It covers protected holdings, capital, max positions/orders/order value, SMA lengths, profit targets and index lists, with checks and a backup on every save. **Feature flags** on the same tab lock any of these groups so they can't be changed by accident. Paper/live mode is file-only on purpose.
How to edit the file by hand is in [Runbook → Settings](docs/runbook/RUNBOOK.md#5-settings-settingsjson).

## Quick start

You need Python 3.9+, Node.js 22.13+ and git. First time? Follow the [beginner guide](docs/readme/GETTING_STARTED.md) instead. Jump to: [macOS](#macos) · [Ubuntu / Linux](#ubuntu--linux) · [Windows](#windows).

### macOS

```bash
brew install python node git                             # skip what you already have
git clone <repo-url> kite-sma-algo && cd kite-sma-algo
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp settings.template.json settings.json                  # your private settings (paper mode)
.venv/bin/python -W ignore -m engine.cli settings        # check settings for mistakes
.venv/bin/python -W ignore -m engine.cli backtest 3      # historical test run
.venv/bin/python -W ignore -m engine.cli scan --force    # one paper scan
./scripts/install_mac.sh                                 # launchd scheduler + dashboard + Mac app
.venv/bin/python -W ignore -m engine.cli kite-check      # is Kite up and connected?
open http://localhost:5006
```

### Ubuntu / Linux

Ubuntu's own `nodejs` package is too old for the dashboard, so install Node 22 with [nvm](https://github.com/nvm-sh/nvm) (or from nodejs.org).

```bash
sudo apt update && sudo apt install -y git curl python3-venv
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.41.0/install.sh | bash && source ~/.bashrc
nvm install 22                                           # Node 22 LTS
git clone <repo-url> kite-sma-algo && cd kite-sma-algo
./scripts/install_ubuntu.sh --dry-run                    # optional: preview, changes nothing
./scripts/install_ubuntu.sh                              # .venv + settings.json + systemd timer + dashboard + launcher
.venv/bin/python -W ignore -m engine.cli settings        # check settings for mistakes
.venv/bin/python -W ignore -m engine.cli backtest 3      # historical test run
.venv/bin/python -W ignore -m engine.cli scan --force    # one paper scan
.venv/bin/python -W ignore -m engine.cli kite-check      # is Kite up and connected?
xdg-open http://localhost:5006                           # headless server: ssh -L 5006:localhost:5006 <server>
```

The Linux installer creates `.venv` and `settings.json` itself, so it runs before the test commands. Details, including headless servers and the static IP: [Runbook → Ubuntu / Linux](docs/runbook/RUNBOOK.md#11-ubuntu--linux).

### Windows

Windows 10 or 11, in **PowerShell**. Install the prerequisites once, then open a **new** PowerShell window:

```powershell
winget install -e --id Python.Python.3.12                # skip what you already have
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Git.Git
```

```powershell
cd $HOME                                                 # not a OneDrive-synced folder
git clone <repo-url> kite-sma-algo; cd kite-sma-algo
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 -DryRun   # optional: preview, changes nothing
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1           # .venv + settings.json + Task Scheduler + Start-menu shortcut
.venv\Scripts\python -W ignore -m engine.cli settings     # check settings for mistakes
.venv\Scripts\python -W ignore -m engine.cli backtest 3   # historical test run
.venv\Scripts\python -W ignore -m engine.cli scan --force # one paper scan
.venv\Scripts\python -W ignore -m engine.cli kite-check   # is Kite up and connected?
start http://localhost:5006
```

From Git Bash you can run `./scripts/install_windows.sh` instead. Like on Linux, the installer runs before the test commands. Full guide, including power settings and `.env`: [Windows guide](docs/windows/WINDOWS_GUIDE.md).

### Connect Zerodha (all systems)

Paper mode needs nothing more. To use your Kite account, put your **API key**, **API secret** and, only when going live, **`KITE_LIVE_CONFIRM`** in a private `.env` file. There are step-by-step commands for macOS, Ubuntu and Windows in [Kite Connect setup → Part 4](docs/kite-setup/KITE_CONNECT_SETUP.md#part-4-put-your-api-key-and-secret-into-env).


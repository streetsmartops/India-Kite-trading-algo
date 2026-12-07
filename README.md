# India Kite Trading Algo — SMA 6/30 Crossover

**Version:** see [`VERSION`](VERSION) · [Changelog](docs/changelog/CHANGELOG.md)

An autonomous equity-delivery algo for **Zerodha Kite** that runs on your Mac (or an Ubuntu/Linux machine) on weekdays during Indian market hours. It comes with a local dashboard, a Trading view, weekly reports and a historical test run.

- **Buy:** the 6-day SMA crosses above the 30-day SMA on a completed daily candle, and the signal passes 9 verification checks.
- **Sell:** the price reaches the stock's 52-week high, **or** a profit target set by company size: large cap +4.98%, mid cap +9.98%, small cap +19.98% over the buy price.
- **Universe:** Nifty 50 by default. Nifty Next 50, Nifty 100, Midcap 150, Smallcap 250 and Microcap 250 can each be switched on from the dashboard.
- **Feature flags:** lock or unlock dashboard editing of crossover settings, universe, protected holdings, max positions and capital, and the **Reset app** button (off by default).
- **Reset app:** one button archives all trades and starts fresh with the algo capital, e.g. before going live.
- **Protected holdings:** stocks you list are never bought or sold.
- **Paper trading by default.**

> ⚠️ This is educational software, not investment advice.

## Documentation

| Folder | What's inside |
|---|---|
| 📘 **[docs/readme/](docs/readme/)** | [Project overview](docs/readme/README.md): strategy, the 9 checks, safety layers, test results, limitations. Also the [beginner guide](docs/readme/GETTING_STARTED.md), which covers install to first paper scan |
| 🔑 **[docs/kite-setup/](docs/kite-setup/)** | [Kite Connect setup](docs/kite-setup/KITE_CONNECT_SETUP.md): developer account, app, API key & secret, the **"is Kite up?" health check**, static IP, DDPI, going live |
| 🛠️ **[docs/runbook/](docs/runbook/)** | [Runbook](docs/runbook/RUNBOOK.md): daily routine, dashboard guide, config reference, commands, troubleshooting, emergency stop |
| ☀️ **[docs/daily/](docs/daily/)** | [What to do at 9 AM](docs/daily/DAILY_9AM_GUIDE.md): beginner's morning routine. Paper mode needs nothing; live mode needs one Kite login per market day |
| 📝 **[docs/changelog/](docs/changelog/)** | [Changelog](docs/changelog/CHANGELOG.md): every version and what changed (current version in [`VERSION`](VERSION)) |
| 🤖 **[docs/prompt/](docs/prompt/)** | [Shareable AI prompts](docs/prompt/PROMPT.md): have an AI assistant set this up for you, or rebuild it from a spec |

## What do I need to do every day?

| Mode | At 9 AM on market days |
|---|---|
| **Paper** (default) | **Nothing.** No login needed; it runs by itself |
| **Live** (real orders) | **Log in to Kite once, before 09:15 IST**: dashboard → **Log in to Kite** → **Test Kite**. Zerodha's login expires daily around 6 AM and must be done by you (password + TOTP). If you skip it, the algo places **no** buys or sells that day |

Keep the Mac on, plugged in and awake 09:15–15:30. Beginner guide: **[What to do at 9 AM](docs/daily/DAILY_9AM_GUIDE.md)**.

## Your settings file

| File | What it is |
|---|---|
| [`settings.template.json`](settings.template.json) | Shared template with help notes and no personal data. Don't edit it |
| `settings.json` | **Your private settings**: mode, capital, and the stocks the algo must never touch (`protected_symbols`). Created by the installer and never uploaded to GitHub |

**Easiest:** change it on the dashboard's **Settings** tab. It covers protected holdings, capital, max positions/orders/order value, SMA lengths, profit targets and index lists, with checks and a backup on every save. **Feature flags** on the same tab lock any of these groups so they can't be changed by accident. Paper/live mode is file-only on purpose.
How to edit the file by hand is in [Runbook → Settings](docs/runbook/RUNBOOK.md#5-settings-settingsjson).

## Quick start

```bash
git clone <repo-url> kite-sma-algo && cd kite-sma-algo
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp settings.template.json settings.json                  # your private settings
.venv/bin/python -W ignore -m engine.cli settings        # check settings for mistakes
.venv/bin/python -W ignore -m engine.cli backtest 3      # historical test run
.venv/bin/python -W ignore -m engine.cli scan --force    # one paper scan
./scripts/install_mac.sh                                 # scheduler + dashboard + Mac app
# on Ubuntu/Linux instead: ./scripts/install_ubuntu.sh   # systemd timer + dashboard + launcher
.venv/bin/python -W ignore -m engine.cli kite-check      # is Kite up and connected?
open http://localhost:5006
```

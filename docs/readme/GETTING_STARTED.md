# Getting started: step-by-step for beginners

This guide assumes **no programming experience**. You'll copy and paste commands into the Mac **Terminal** app. Each step says what you should see.

> **Not on a Mac?** Windows: follow the [Windows guide](../windows/WINDOWS_GUIDE.md). Ubuntu/Linux: see the [Quick start](../../README.md#ubuntu--linux) and [Runbook → Ubuntu / Linux](../runbook/RUNBOOK.md#11-ubuntu--linux). The steps after installing (dashboard, paper mode, Kite setup) are the same everywhere.

> Everything runs **on your own Mac**. Nothing is sent anywhere except market-data requests and, in live mode only, orders to your own Zerodha account.
> **Paper trading is the default.** You can't lose money until you deliberately switch to live ([Kite Connect setup](../kite-setup/KITE_CONNECT_SETUP.md)).

---

## 0. What you need

- A Mac running macOS 13 or newer
- About 2 GB of free disk space
- An internet connection
- For live trading later: a Zerodha account

## 1. Open Terminal

Press **⌘ + Space**, type **Terminal**, and press **Return**. A window with a text prompt opens. Paste each command below into it and press **Return**.

## 2. Install the tools (one time)

**2a. Homebrew** (the Mac package installer). Skip this if `brew --version` already prints a version.

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

When it finishes, it prints two lines starting with `echo` under "Next steps". Copy and run those too.

**2b. Python, Node.js and Git:**

```bash
brew install python node git
```

Check them:

```bash
python3 --version && node --version && git --version
```

✅ You should see three version numbers. Node must be **22.13 or newer**.

## 3. Download the project

Pick a folder, for example your home folder, and download the code. Replace `<repo-url>` with the URL from the green **Code** button on the GitHub page.

```bash
cd ~ && git clone <repo-url> kite-sma-algo && cd kite-sma-algo
```

✅ `ls` should show `engine`, `dashboard`, `scripts`, `README.md`, and so on.

> From here on, every command assumes you're inside this folder. If you open a new Terminal window, run `cd ~/kite-sma-algo` first.

## 4. Install the Python libraries

```bash
python3 -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.txt
```

✅ It ends without red `ERROR` lines. This takes 1–3 minutes.

## 5. Create your settings file

```bash
cp settings.template.json settings.json && open -e settings.json
```

TextEdit opens. Change only these values if you want to, then save with **⌘ + S**:

| Setting | What it means | Default |
|---|---|---|
| `starting_capital` | Rupees the algo may use | `20000` |
| `max_positions` | How many stocks it holds at once | `5` |
| `universe.indices` | Which NSE lists to scan | `["NIFTY50"]` |
| `protected_symbols` | Stocks you already own that the algo must **never** buy or sell, e.g. `["TCS", "HDFCBANK"]` | `[]` |

Leave `"mode": "paper"` for now.

> **Easier after install:** once the dashboard is running (step 8), you can change these and more on the dashboard's **Settings** tab instead of editing the file: protected holdings, capital, limits, SMA lengths and index lists. See [Runbook → 5.0](../runbook/RUNBOOK.md#50-change-settings-from-the-dashboard-easiest).

> **Tips**
> - `settings.json` is **your private copy**. The `settings.template.json` next to it is the untouched template. Don't edit that one.
> - Lines starting with `"_help…"` are explanations; the algo ignores them.
> - Change only the values after the `:`, keep the quotes and commas, then check your file:

```bash
.venv/bin/python -W ignore -m engine.cli settings
```

✅ It ends with `RESULT: settings look good ✅` and lists your protected holdings.

## 6. Run the historical test

This replays the rules over the last 3 years on about 500 stocks. It takes about 5–10 minutes the first time.

```bash
.venv/bin/python -W ignore -m engine.cli backtest 3
```

✅ It ends with a summary like `"return_pct": …, "closed_trades": …`.

## 7. Run one paper scan

```bash
.venv/bin/python -W ignore -m engine.cli scan --force
```

✅ The last lines look like `Scan: 20 crossover candidates, 18 verified, 5 bought.` These are **paper** (pretend) trades.

## 8. Install the scheduler, dashboard and Mac app

```bash
./scripts/install_mac.sh
```

> **On Windows?** Follow the [Windows guide](../windows/WINDOWS_GUIDE.md) instead. It has the same steps with PowerShell commands and `install_windows.ps1`.
>
> **On Ubuntu Linux instead of a Mac?** Run `./scripts/install_ubuntu.sh`. It sets up the same schedule and dashboard with systemd and adds an app-menu launcher. You need Node 22.13+ first (from nodejs.org or nvm; Ubuntu's own `nodejs` is too old). Details: [Runbook → Ubuntu / Linux](../runbook/RUNBOOK.md#11-ubuntu--linux).

✅ The last line reads `Installed. Engine runs Mon-Fri 09:10 IST. Dashboard: http://localhost:5006 …`

You now have:
- an app called **Kite SMA Algo India** in your home folder's *Applications*, which opens the dashboard
- the algo starting by itself at **09:10 IST every weekday**
- the dashboard running in the background at **http://localhost:5006**

## 9. Open the dashboard

```bash
open http://localhost:5006
```

Take a tour:
- **Overview:** money, profit/loss, equity chart, engine log
- **Trading view:** a chart per stock with SMA 6, SMA 30, crossovers, the 52-week-high line, the profit-target sell line, and the 9 checks
- **Signals:** every crossover found. Click one to see the 9 checks
- **Test run:** the historical test from step 6
- **Setup & help:** the active rules

## 10. Keep your Mac awake during market hours

The algo only runs while the Mac is **on, awake and connected**, 09:15–15:30 IST on weekdays.
- Keep it plugged in. The scheduled job already stops the Mac from sleeping while it runs, but it can't wake a closed or sleeping Mac at 09:10.
- System Settings → *Battery / Energy* → turn on **"Prevent automatic sleeping when the display is off"** while on power.

## 11. Do I have to do anything every day?

- **Paper mode (what you have now): no.** It runs by itself every market day. No login is needed.
- **Live mode (later): yes, one Kite login every market day before 09:15 IST.** Open the dashboard and click **Log in to Kite**, then **Test Kite**. Zerodha's login expires each morning and must be done by you. Without it, the algo makes no trades that day. Step-by-step: **[What to do at 9 AM](../daily/DAILY_9AM_GUIDE.md)**.

## 12. Next steps

- Watch it in paper mode for a few weeks. Read the **Weekly reports** tab every weekend.
- When you're ready for real money, follow **[Kite Connect setup](../kite-setup/KITE_CONNECT_SETUP.md)**.
- For day-to-day operation, see **[RUNBOOK.md](../runbook/RUNBOOK.md)**.

## Uninstall

```bash
./scripts/uninstall_mac.sh      # on Linux: ./scripts/uninstall_ubuntu.sh
```

Then delete the folder if you want everything gone.

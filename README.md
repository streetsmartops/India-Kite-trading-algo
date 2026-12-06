# India Kite Trading Algo — SMA 6/30 Crossover

An autonomous equity-delivery algo for **Zerodha Kite** that runs on your Mac on weekdays during Indian market hours. It comes with a local dashboard, a Trading view, weekly reports and a historical test run.

- **Buy:** the 6-day SMA crosses above the 30-day SMA on a completed daily candle, and the signal passes 9 verification checks.
- **Sell:** the price reaches the stock's 52-week high.
- **Universe:** Nifty 100, Nifty Midcap 150 and Nifty Smallcap 250.
- **Protected holdings:** stocks you list are never bought or sold.
- **Paper trading by default.**

> ⚠️ This is educational software, not investment advice.

## Documentation

| Folder | What's inside |
|---|---|
| 📘 **[docs/readme/](docs/readme/)** | [Project overview](docs/readme/README.md): strategy, the 9 checks, safety layers, test results, limitations. Also the [beginner guide](docs/readme/GETTING_STARTED.md), which covers install to first paper scan |
| 🔑 **[docs/kite-setup/](docs/kite-setup/)** | [Kite Connect setup](docs/kite-setup/KITE_CONNECT_SETUP.md): developer account, app, API key & secret, the **"is Kite up?" health check**, static IP, DDPI, going live |
| 🛠️ **[docs/runbook/](docs/runbook/)** | [Runbook](docs/runbook/RUNBOOK.md): daily routine, dashboard guide, config reference, commands, troubleshooting, emergency stop |
| 🤖 **[docs/prompt/](docs/prompt/)** | [Shareable AI prompts](docs/prompt/PROMPT.md): have an AI assistant set this up for you, or rebuild it from a spec |

## Quick start

```bash
git clone <repo-url> kite-sma-algo && cd kite-sma-algo
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp config.example.json config.json
.venv/bin/python -W ignore -m engine.cli backtest 3      # historical test run
.venv/bin/python -W ignore -m engine.cli scan --force    # one paper scan
./scripts/install_mac.sh                                 # scheduler + dashboard + Mac app
.venv/bin/python -W ignore -m engine.cli kite-check      # is Kite up and connected?
open http://localhost:5006
```

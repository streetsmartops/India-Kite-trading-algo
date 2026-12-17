# Windows guide: install, `.env`, daily use

Run the algo on a **Windows 10 or 11** PC. It works the same as on a Mac:
- **Task Scheduler** starts the engine at 09:10 IST on weekdays.
- The dashboard runs in the background at **http://localhost:5006**.
- A **Kite SMA Algo India** Start-menu shortcut opens the dashboard.

No administrator rights are needed to run it, only to install the prerequisites if your PC asks.

> Everything here uses **PowerShell**: Start menu → type *PowerShell* → **Windows PowerShell**. Commands are typed inside the project folder. Git Bash works too, see [Quick start](#2-quick-start).

---

## 1. Prerequisites

| Tool | Version | Install with `winget` (built into Windows 10/11) | Or download |
|---|---|---|---|
| **Python** | 3.9 or newer (3.12 recommended) | `winget install -e --id Python.Python.3.12` | https://www.python.org/downloads/windows/ and tick **"Add python.exe to PATH"** on the first screen |
| **Node.js** | **22.13 or newer** (the current LTS is fine) | `winget install -e --id OpenJS.NodeJS.LTS` | https://nodejs.org (LTS) |
| **Git** | any | `winget install -e --id Git.Git` | https://git-scm.com/download/win (includes **Git Bash**) |
| **Zerodha** account | — | — | Needed only for Kite data and live trading ([Kite setup](../kite-setup/KITE_CONNECT_SETUP.md)) |

After installing, **close PowerShell and open a new window** so it finds the new programs. Then check:

```powershell
py --version        # or: python --version   -> Python 3.9+
node --version      # -> v22.13 or newer
git --version
```

✅ You should see three version numbers.

**Pick a folder that is not synced to OneDrive.** *Documents* and *Desktop* often are, and `.env` (your API secret) and the daily Kite token would be copied to the cloud. Your user folder is a good place, for example `C:\Users\<you>\kite-sma-algo`.

**Power settings for market days:**
- Settings → System → Power → **Screen and sleep**: set *"When plugged in, put my device to sleep after"* to **Never**, or at least past 15:30 IST.
- Control Panel → Power Options → *Change plan settings* → *Change advanced power settings* → Sleep → **Allow wake timers: Enable**. This lets the task wake a sleeping PC at 09:10.
- Stay **signed in**. Locking the screen (Win + L) is fine; signing out or shutting down stops the algo.

---

## 2. Quick start

In PowerShell:

```powershell
cd $HOME
git clone <repo-url> kite-sma-algo
cd kite-sma-algo
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 -DryRun   # optional: preview, changes nothing
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1           # .venv + settings.json + tasks + shortcut
.venv\Scripts\python -W ignore -m engine.cli settings        # check settings for mistakes
.venv\Scripts\python -W ignore -m engine.cli backtest 3      # historical test run
.venv\Scripts\python -W ignore -m engine.cli scan --force    # one paper scan
start http://localhost:5006
```

Or in **Git Bash**:

```bash
git clone <repo-url> kite-sma-algo && cd kite-sma-algo
./scripts/install_windows.sh --dry-run    # optional preview
./scripts/install_windows.sh              # runs install_windows.ps1 for you
```

`-ExecutionPolicy Bypass` lets this one script run without changing your PC's script policy.

✅ The installer ends with `Installed.` and shows the engine time in your time zone, for example `Mon,Tue,Wed,Thu,Fri at 09:10 India Standard Time`.

The algo starts in **paper mode** (no real orders), with ₹20,000 algo capital and the Nifty 50. Change settings on the dashboard's **Settings** tab.

---

## 3. What the installer creates

| Item | What it does |
|---|---|
| Task **KiteSmaAlgoIndia Engine** | Runs `engine.cli run-day` **Mon–Fri at 09:10 IST**, converted to your PC's time zone. It waits for 09:15, scans every 5 minutes until 15:30, then exits, and writes the weekly report after the last session of the week. It **wakes the PC** from sleep to run, **starts late** if the PC was off at 09:10, and keeps the PC awake while it runs |
| Task **KiteSmaAlgoIndia Dashboard** | Starts the dashboard on **127.0.0.1:5006** each time you sign in, and restarts it if it stops |
| Start menu → **Kite SMA Algo India** | Opens http://localhost:5006 |
| `.venv\` | The project's own Python with its libraries |
| `settings.json` | Your private settings, created from `settings.template.json` the first time (paper mode) |
| `logs\` | `engine.log`, `engine.err.log`, `dashboard.log`, `dashboard.err.log` |

The tasks run hidden. They appear in **Task Scheduler** (Start menu → *Task Scheduler* → *Task Scheduler Library*).

- **Outside India?** Run the installer again when daylight saving starts or ends, so 09:10 IST stays correct. In some time zones the engine starts the evening before and waits.
- **Locked-down work PC?** If the sign-in task is refused, the installer puts a dashboard shortcut in your *Startup* folder instead and says so.

---

## 4. Set up `.env`: API key, secret and live confirm

Do this when you connect your Zerodha account. Paper mode needs no `.env`. The full walk-through is in [Kite Connect setup → Part 4](../kite-setup/KITE_CONNECT_SETUP.md#part-4-put-your-api-key-and-secret-into-env). On Windows:

**1. Create the file and open it in Notepad**

```powershell
Copy-Item .env.example .env
notepad .env
```

**2. Fill in the values** from the Kite developer console (your app's page), then save with **Ctrl + S**:

```
KITE_API_KEY=a1b2c3d4e5f6g7h8
KITE_API_SECRET=0123456789abcdef0123456789abcdef
KITE_LIVE_CONFIRM=
```

- `KITE_API_KEY`: 16 characters, shown on the app page.
- `KITE_API_SECRET`: 32 characters, click **Show** to see it. Treat it like a bank password.
- `KITE_LIVE_CONFIRM`: leave **empty** until you go live.
- No spaces around `=`. Type the values in Notepad, not in a PowerShell command, because PowerShell keeps a history of typed commands.

**3. Check the name and lock the file to your account**

```powershell
Get-ChildItem -Force .env*                                  # must show .env, not .env.txt
icacls .env /inheritance:r /grant:r "${env:USERNAME}:(R,W)"  # only you can read it
```

If Notepad saved `.env.txt`, rename it: `Rename-Item .env.txt .env`.

**4. Check it**

```powershell
.venv\Scripts\python -W ignore -m engine.cli kite-check
```

✅ `env_file` and `api_key_secret` show ✅. `access_token` shows ❌ until you click **Log in to Kite** on the dashboard.

**5. Going live (only when ready):** the second switch is `KITE_LIVE_CONFIRM`. Set `"mode": "live"` in `settings.json` first ([Part 7](../kite-setup/KITE_CONNECT_SETUP.md#part-7-switch-to-live-only-when-ready)), then either edit the line in Notepad or run:

```powershell
(Get-Content .env) -replace '^KITE_LIVE_CONFIRM=.*','KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK' | Set-Content .env -Encoding utf8
```

The running engine picks it up at the next scan, with no restart. To turn live off again, empty the value (`KITE_LIVE_CONFIRM=`) or click **Pause**.

**Prefer Windows environment variables?** Start menu → *Edit environment variables for your account* → *User variables* → **New** for each name, then sign out and in. They override `.env`. See [Part 4f](../kite-setup/KITE_CONNECT_SETUP.md#4f-alternative-environment-variables-instead-of-env-advanced).

**Static IP for live orders:** Zerodha accepts API orders only from the IP registered on your app. **Test Kite** shows your public IP. In PowerShell: `curl.exe -s https://api.ipify.org`.

---

## 5. Command reference (Windows)

Where the other guides say `.venv/bin/python -W ignore -m engine.cli …`, use `.venv\Scripts\python -W ignore -m engine.cli …` on Windows.

| Task | PowerShell |
|---|---|
| Check settings | `.venv\Scripts\python -W ignore -m engine.cli settings` |
| One scan now | `.venv\Scripts\python -W ignore -m engine.cli scan --force` |
| Kite health check | `.venv\Scripts\python -W ignore -m engine.cli kite-check` |
| Pause / resume new orders | `.venv\Scripts\python -W ignore -m engine.cli pause` / `... resume` |
| Sell everything bought today | `.venv\Scripts\python -W ignore -m engine.cli exit-today` (asks you to type `EXIT`) |
| Next engine run | `Get-ScheduledTaskInfo 'KiteSmaAlgoIndia Engine'` (see *NextRunTime*) |
| Start the engine now (e.g. after a reboot mid-day) | `Start-ScheduledTask 'KiteSmaAlgoIndia Engine'` |
| Restart the dashboard | `Stop-ScheduledTask 'KiteSmaAlgoIndia Dashboard'; Start-ScheduledTask 'KiteSmaAlgoIndia Dashboard'` |
| Follow the engine log | `Get-Content logs\engine.log -Tail 50 -Wait` |
| Open the dashboard | `start http://localhost:5006` |

---

## 6. Daily routine

Same as on a Mac: **[What to do at 9 AM](../daily/DAILY_9AM_GUIDE.md)**.
- **Paper mode:** nothing to do. Keep the PC on and signed in.
- **Live mode:** before 09:15 IST, open the dashboard → **Log in to Kite** (password + TOTP) → **Test Kite**.

Windows shows no pop-up notifications from the algo. Check the dashboard instead.

---

## 7. Emergency stop

1. Click **Pause** on the dashboard (or run `.venv\Scripts\python -W ignore -m engine.cli pause`). No new orders are placed. To also sell what the algo bought today, click **Exit today's trades** ([how it works](../runbook/RUNBOOK.md#exit-todays-trades-kill-switch-that-sells)).
2. To stop the engine completely for today:
   ```powershell
   Stop-ScheduledTask 'KiteSmaAlgoIndia Engine'
   Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -like '*run-day*' | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
   ```
3. To stop future days as well: `Disable-ScheduledTask 'KiteSmaAlgoIndia Engine'`. Undo with `Enable-ScheduledTask`.
4. All other open positions stay in your Kite holdings. Exit them in Kite if needed.

---

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `running scripts is disabled on this system` | Start the installer exactly as shown: `powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1` |
| `python` opens the Microsoft Store | Install Python from python.org (or winget), then Settings → Apps → Advanced app settings → **App execution aliases** → turn off the two *python* entries |
| `node` / `py` not found right after installing | Close PowerShell and open a new window |
| `Node.js 22.13 or newer is needed` | Install the current LTS from nodejs.org, or `winget upgrade OpenJS.NodeJS.LTS` |
| Dashboard won't open | Restart it (see [section 5](#5-command-reference-windows)), then read `logs\dashboard.err.log`. Another program on port 5006 also stops it |
| No scans today | Holiday in `data\holidays.json`? Was the PC off, signed out or asleep with wake timers off at 09:10? Check Task Scheduler → the task → **History**, and `logs\engine.log`. Start it by hand with `Start-ScheduledTask 'KiteSmaAlgoIndia Engine'` |
| Engine runs at the wrong hour | Your time zone or daylight saving changed. Run the installer again |
| `env_file` ❌ but you created `.env` | It is called `.env.txt`. `Rename-Item .env.txt .env` |
| Kite login redirect fails | The redirect URL in the Kite developer console must be exactly `http://127.0.0.1:5006/api/kite/callback`, and the dashboard must be running |
| `UnicodeDecodeError` in a command | Run it through the project Python as shown (`.venv\Scripts\python -W ignore -m engine.cli …`). It switches to UTF-8 by itself |

More problems and fixes: [Runbook → Troubleshooting](../runbook/RUNBOOK.md#8-troubleshooting).

---

## 9. Update and uninstall

**Update to the latest version.** Your `settings.json`, `.env` and `data\` are kept.

```powershell
git pull
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1
```

**Uninstall** the tasks and shortcuts (`data\`, `settings.json` and `.env` are kept):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\uninstall_windows.ps1
```

Then delete the folder if you want everything gone.

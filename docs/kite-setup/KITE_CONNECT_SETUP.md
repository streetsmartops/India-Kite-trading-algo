# Kite Connect setup: developer account, app, API key & secret, health check

This guide connects the algo to **your own** Zerodha account. By the end, the built-in health check will confirm that **Kite is up and the algo is connected**.

> **Do this after** the algo already runs in paper mode ([Getting started](../readme/GETTING_STARTED.md)).
> **Time:** about 30 minutes, plus 1–2 working days if you still need DDPI.
> **Safety:** setting up Kite Connect does **not** turn on real trading. That needs two separate switches ([Part 7](#part-7-switch-to-live-only-when-ready)).
> Zerodha's screens, plans and prices change over time. If a label below looks different, look for the closest match, and always check the current pricing in the developer console.

---

## Contents

1. [Before you start](#part-1-before-you-start)
2. [Create the Kite Connect developer account](#part-2-create-the-kite-connect-developer-account)
3. [Create the Kite Connect app](#part-3-create-the-kite-connect-app)
4. [Put your API key and secret into `.env`](#part-4-put-your-api-key-and-secret-into-env)
5. [Account settings for unattended trading (static IP, DDPI)](#part-5-account-settings-for-unattended-trading)
6. [Log in and test that Kite is up and alive](#part-6-log-in-and-test-that-kite-is-up-and-alive)
7. [Switch to live (only when ready)](#part-7-switch-to-live-only-when-ready)
8. [Daily routine](#part-8-daily-routine)
9. [Troubleshooting](#part-9-troubleshooting)
10. [Security checklist](#part-10-security-checklist)

---

## Part 1: Before you start

Tick every row before continuing.

| ✔ | Requirement | How to check |
|---|---|---|
| ☐ | Active Zerodha **trading + demat** account | You can log in at https://kite.zerodha.com |
| ☐ | Your **Kite user ID** (Client ID), e.g. `AB1234` | Shown top-right in Kite, or in your Zerodha welcome email |
| ☐ | **2-factor login (TOTP)** set up | Kite → your ID (top right) → *My profile* → *Password & Security* |
| ☐ | **Free cash** at least equal to the algo's capital (default ₹50,000) | Kite → *Funds* → *Equity* → available margin |
| ☐ | The algo is installed and the dashboard opens | http://localhost:5006 shows the **PAPER trading** badge |

---

## Part 2: Create the Kite Connect developer account

The developer account is **separate** from your trading login. It's where you create the app that gives the algo its API key.

1. Open **https://developers.kite.trade** in your browser.
2. Click **Sign up**.
3. Fill in your name, email and a password for the developer console, then submit.
4. Open the verification email from Zerodha and click the link.
5. Go back to https://developers.kite.trade and **Log in** with that email and password.

✅ You should see the developer dashboard, with options such as **Create new app**, **Billing** and **Profile**.

### Choose a plan (and add credits if needed)

| Plan | What it gives | Works with this algo? |
|---|---|---|
| **Personal** (free) | Order placement, holdings, positions, funds, profile | ✅ Yes. Daily candles come from Yahoo Finance automatically (~15 min delayed) |
| **Connect** (paid, monthly) | Everything above **plus** historical candles and live market data | ✅ Yes, and all data then comes from Kite |

- For **Personal**, no payment is needed.
- For **Connect**, open **Billing → Add credits** and top up. The monthly fee is charged from these credits.
- You can switch plans later without changing any code. The health check tells you which data features your plan has.

---

## Part 3: Create the Kite Connect app

1. In the developer console, click **Create new app**.
2. Fill in the form **exactly** as below:

| Field | What to enter | Notes |
|---|---|---|
| **Type** | `Personal` (or `Connect`) | Must match the plan you picked |
| **App name** | `sma-crossover-algo` | Any name; only you see it |
| **Zerodha Client ID** | your Kite user ID, e.g. `AB1234` | Links the app to your trading account |
| **Redirect URL** | `http://127.0.0.1:5006/api/kite/callback` | ⚠️ **Must be exact**: `http`, not `https`; `127.0.0.1`, not `localhost`; port `5006`; no trailing slash |
| **Postback URL** | *(leave empty)* | Not used |
| **Description** | `Personal SMA crossover algo` | Any text |

3. Click **Create** (or **Save**).

✅ The app now appears in your app list. Click it to open its details page.

> **Why the redirect URL matters:** when you log in to Kite, Zerodha sends you back to this address with a one-time `request_token`. The dashboard listens on that exact address, swaps the token for today's access token, and saves it. If the URL differs by even one character, login fails.

---

## Part 4: Put your API key and secret into `.env`

The app's details page shows two values:

| Value | Looks like | What it is |
|---|---|---|
| **API key** | `a1b2c3d4e5f6g7h8` (16 characters) | Public identifier of your app |
| **API secret** | 32 characters, hidden until you click **Show** | Password for your app. **Treat it like a bank password** |

### 4a. Create your private settings file

In Terminal, inside the project folder:

```bash
cp .env.example .env
open -e .env
```

TextEdit opens with:

```
KITE_API_KEY=
KITE_API_SECRET=
KITE_LIVE_CONFIRM=
```

### 4b. Paste the values

1. In the developer console, copy the **API key** and paste it after `KITE_API_KEY=`.
2. Click **Show** next to the API secret, copy it, and paste it after `KITE_API_SECRET=`.
3. Leave `KITE_LIVE_CONFIRM=` **empty** for now.

The file should look like this, with your own values:

```
KITE_API_KEY=a1b2c3d4e5f6g7h8
KITE_API_SECRET=0123456789abcdef0123456789abcdef
KITE_LIVE_CONFIRM=
```

Rules:
- no spaces around `=`
- no quotes
- nothing after the value on the same line

Save with **⌘ + S** and close TextEdit.

### 4c. Lock the file down (recommended)

```bash
chmod 600 .env
```

This makes the file readable only by your Mac user. `.env` is already in `.gitignore`, so it will **never** be uploaded to GitHub.

### 4d. Quick check (no login needed yet)

```bash
.venv/bin/python -W ignore -m engine.cli kite-check
```

✅ Expected at this stage:

```
✅ kite_api_reachable   api.kite.trade answered (HTTP 200) in 120 ms
✅ env_file             .env file found
✅ api_key_secret       API key set (a1b2…h8), secret set (32 chars)
❌ access_token         no login yet
⏭️  profile              needs a valid login first
...
```

The ❌ on `access_token` is expected. You'll log in during [Part 6](#part-6-log-in-and-test-that-kite-is-up-and-alive).

---

## Part 5: Account settings for unattended trading

These two settings matter only for **live** orders, but sort them out early because DDPI takes a day or two.

### 5a. Static IP (if Zerodha requires it)

Under SEBI's retail-algo framework, Zerodha may only accept **API orders** from an IP address registered on your app. Logging in and reading data aren't affected.

1. Find your public IP. The health check prints it as `public_ip`, or run:
   ```bash
   curl -s https://api.ipify.org; echo
   ```
2. In the developer console → your app, find the **IP whitelist / Static IP** section and add that IP.
3. Home broadband usually has a **dynamic** IP that changes from time to time. When it changes, orders are rejected. Your options:
   - Ask your internet provider for a **static IP** (usually a small monthly add-on).
   - Run the algo on an always-on machine that has a static IP.

### 5b. DDPI, so the algo can sell

Selling shares from your demat normally needs a CDSL **TPIN/OTP** authorization. An unattended algo can't type that, so **sells at the 52-week high or a profit target would fail**.

1. Log in to **https://console.zerodha.com**.
2. Go to **Account → DDPI** (Demat Debit and Pledge Instruction) and follow the online steps. There's a small one-time fee.
3. Activation usually takes 1–2 working days. You'll get an email when it's done.

---

## Part 6: Log in and test that Kite is up and alive

### 6a. Log in from the dashboard

1. Open **http://localhost:5006**, or double-click the **Kite SMA Algo India** app.
2. Click **Log in to Kite** (top right).
3. On kite.zerodha.com, enter your **user ID**, **password** and the **TOTP** from your authenticator app.
4. The first time only, Kite asks you to **authorize the app**. Click **Authorize**.
5. You're sent back to the dashboard and a message shows **"✓ Logged in to Kite for today"**.

✅ The badge now reads **Kite connected AB1234**.

> **What happened behind the scenes:** Kite redirected to `http://127.0.0.1:5006/api/kite/callback?request_token=…&status=success`. The dashboard exchanged that one-time token, using your API secret, for today's **access token**, and saved it to `data/kite_token.json` (readable only by you). The token is valid until about **6 AM IST the next day**.

### 6b. Run the health check

Use either method.

**Option 1: dashboard.** Click **Test Kite** (top right). The **Setup & help** tab opens and shows a table of results.

**Option 2: Terminal.**

```bash
.venv/bin/python -W ignore -m engine.cli kite-check
```

✅ A healthy result looks like this:

```
Kite Connect health check — 2026-12-07T09:05:12+05:30

✅ kite_api_reachable   api.kite.trade answered (HTTP 200) in 110 ms
✅ env_file             .env file found
✅ api_key_secret       API key set (a1b2…h8), secret set (32 chars)
✅ access_token         token from 2026-12-07 (valid today)
✅ profile              logged in as AB1234 · exchanges: NSE, BSE, NFO, …
✅ funds                equity available ₹62,340 (algo capital ₹50,000)
✅ live_quote           NIFTY 50 = 24,512.35 (market open)
⚠️  historical_data      not available: Insufficient permission …
✅ holdings             14 holdings readable; protected and held: …
✅ public_ip            this Mac's public IP is 203.0.113.25
✅ trading_mode         PAPER — no real orders will be placed

RESULT: Kite is UP and the algo is connected ✅
```

### What each check means

| Check | Proves | If it fails |
|---|---|---|
| `kite_api_reachable` | Kite's API servers are up and reachable from your Mac | Internet or firewall problem, or a Kite outage. Retry in a few minutes |
| `env_file` / `api_key_secret` | Your credentials are in place | Redo [Part 4](#part-4-put-your-api-key-and-secret-into-env) |
| `access_token` | You logged in today | Click **Log in to Kite** |
| `profile` | Kite accepts your key + token, so you're truly authenticated | Log in again; if it persists, regenerate the secret ([Part 9](#part-9-troubleshooting)) |
| `funds` | The algo can see your available cash | ⚠️ means cash is low. Add funds or lower `starting_capital` |
| `live_quote` | Market data flows (NIFTY 50 price) | Check your plan; the market may be closed (it shows the last close) |
| `historical_data` | Candles from Kite (Connect plan) | ⚠️ is **normal on Personal**: Yahoo is used instead |
| `holdings` | Your demat is readable; lists protected holdings you hold | Log in again |
| `public_ip` | The IP to compare with your whitelisted IP | Update the whitelist if it changed |
| `trading_mode` | Whether real orders are possible | Informational |

> The health check is **read-only**. It never places, changes or cancels an order.

### 6c. Watch one paper scan using Kite data

```bash
.venv/bin/python -W ignore -m engine.cli scan --force
```

After it finishes, the dashboard badge should read **Data: kite**, or **yahoo** on the Personal plan for candles. Live prices still come from Kite.

---

## Part 7: Switch to live (only when ready)

Run the algo in paper mode with Kite connected for at least a few weeks, and read the weekly reports first.

1. **Protect core holdings.** In `settings.json`, list any shares the algo must never buy or sell:
   ```json
   "protected_symbols": ["SYMBOL1", "SYMBOL2"]
   ```
2. **Switch 1:** in `settings.json`, set `"mode": "live"`.
3. **Switch 2:** in `.env`, set `KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK`, typed exactly like that.
4. **Optional:** start live P&L from zero: dashboard → Settings → switch on the **Reset button** flag → **Reset app** (type `RESET`) → click **Resume** when ready. Paper history is archived in `data/archive/`.
5. Run `kite-check` again. `trading_mode` should say **LIVE — real orders enabled**.

To stop live trading at once, click **Pause** in the dashboard, or undo **either** switch.

---

## Part 8: Daily routine

Kite access tokens **expire every day at about 6 AM IST**, and Zerodha requires you to log in yourself. **Paper mode needs no login; live mode needs one login per market day.** Full checklist: [Runbook → Daily operation](../runbook/RUNBOOK.md#2-daily-operation-what-to-do-at-9-am-on-market-days).

| When | Do |
|---|---|
| Each trading day, before 09:15 IST | Dashboard → **Log in to Kite** → **Test Kite** shows "Kite is UP and the algo is connected" |
| If you forget | The algo runs **monitor-only** that day (no orders) and shows a macOS notification |
| Weekends | Nothing; read the weekly report |

---

## Part 9: Troubleshooting

| Symptom | Cause → fix |
|---|---|
| Login page shows **"Invalid redirect URL"** or the browser shows "can't connect" after login | The redirect URL in your app must be exactly `http://127.0.0.1:5006/api/kite/callback`, and the dashboard must be running (`launchctl kickstart -k gui/$(id -u)/com.kitesmaalgo.india.dashboard`) |
| Dashboard shows **"⚠ Kite login failed"** | Wrong `KITE_API_SECRET`, or extra spaces in `.env`. Copy it again from the console |
| `Invalid api_key` | The key belongs to a different app, or has a typo. Copy it again |
| `Token is invalid or has expired` | Normal after 6 AM. Log in again |
| `profile` fails right after login | Regenerate the secret: developer console → your app → **Regenerate secret**, update `.env`, log in again |
| `kite_api_reachable` fails | No internet, a VPN or firewall blocking it, or a Kite outage. Try `curl -I https://api.kite.trade` |
| `historical_data` ⚠️ | Expected on the **Personal** plan. Nothing to fix |
| Live orders rejected: **IP not allowed** | Your public IP changed. Update the app's IP whitelist ([Part 5a](#5a-static-ip-if-zerodha-requires-it)) |
| Sell rejected: **authorization / TPIN** | DDPI isn't active ([Part 5b](#5b-ddpi-so-the-algo-can-sell)) |
| Orders rejected: **insufficient funds** | Add funds, or lower `starting_capital` / `execution.max_order_value` |

---

## Part 10: Security checklist

- ☐ `.env` exists only on your Mac, has `chmod 600`, and is **not** committed (it's in `.gitignore`).
- ☐ You never paste your API secret, Kite password or TOTP into chats, emails or AI prompts.
- ☐ The dashboard listens only on `127.0.0.1`, so it can't be reached from other computers.
- ☐ If you suspect the secret leaked: **Regenerate secret** in the console, update `.env`, log in again.
- ☐ Live mode needs **both** switches. Keep `KITE_LIVE_CONFIRM` empty until you're sure.

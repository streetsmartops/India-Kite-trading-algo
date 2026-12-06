# Zerodha Kite Connect: developer account setup

This guide connects the algo to **your own** Zerodha account so it can place real orders. Do it only after you've run the algo in **paper mode** (the default) and are happy with how it behaves.

> **Time needed:** about 30–45 minutes, plus waiting time for DDPI activation if you don't already have it.
> **Cost:** see [Step 3](#step-3-choose-a-plan). Zerodha's pricing and rules change, so always check the developer console for the current terms.

---

## Before you start: checklist

| # | You need | How to check |
|---|---|---|
| 1 | An active **Zerodha trading + demat account** | You can log in at https://kite.zerodha.com |
| 2 | **2-factor login (TOTP)** enabled on Kite | Kite → profile → *My profile* → *Password & Security* |
| 3 | **DDPI** (or POA) active on your demat | Console → *Account* → *Segments / DDPI*. See [Step 7](#step-7-enable-ddpi-so-the-algo-can-sell) for why it's required |
| 4 | Free cash in the account equal to your algo capital (e.g. ₹50,000) | Kite → *Funds* |
| 5 | The algo installed and working in paper mode | Dashboard at http://localhost:5006 shows **PAPER trading** |

---

## Step 1: Open the developer console

1. Go to **https://developers.kite.trade**.
2. Click **Sign up** (or **Login** if you already have a developer account).
3. Sign up with your email, verify it, and log in.
   The developer account is separate from your trading login, but you'll link your Zerodha **Client ID** (e.g. `AB1234`) to the app in Step 4.

## Step 2: Add billing credits (only for paid plans)

Paid plans are billed from prepaid credits in the developer console:
**Billing → Add credits.**

## Step 3: Choose a plan

The plans Zerodha has offered:

| Plan | What you get | Does this algo work with it? |
|---|---|---|
| **Personal** (free) | Orders, positions, holdings, funds. **No** historical candles or live market-data streaming | ✅ Yes. Orders and live prices go through Kite, and daily candles come from Yahoo Finance automatically (~15 min delayed) |
| **Connect** (paid monthly) | Everything above **plus** historical candles and live market data | ✅ Yes. All data comes from Kite, which is more accurate and faster |

Start with **Personal** if you want zero cost. You can upgrade later without changing any code.

## Step 4: Create the app

1. In the console click **Create new app**.
2. Fill in the form exactly like this:

| Field | Value |
|---|---|
| **Type** | Personal (or Connect) |
| **App name** | anything, e.g. `sma-crossover-algo` |
| **Zerodha Client ID** | your Kite user ID, e.g. `AB1234` |
| **Redirect URL** | `http://127.0.0.1:5006/api/kite/callback` ← **must be exactly this** |
| **Postback URL** | leave empty |
| **Description** | e.g. `Personal SMA crossover algo` |

3. Click **Create**.

> If you changed the dashboard port, the redirect URL's port must match it.

## Step 5: Copy your API key and secret

1. Open the app you just created.
2. Copy the **API key** and the **API secret**. Click *Show* to reveal the secret.
3. In the project folder, create your private settings file:

```bash
cp .env.example .env
open -e .env
```

4. Paste them in and save:

```
KITE_API_KEY=your_api_key_here
KITE_API_SECRET=your_api_secret_here
KITE_LIVE_CONFIRM=
```

> 🔒 **Never share or commit `.env`.** It's already listed in `.gitignore`. If the secret ever leaks, click **Regenerate secret** in the console.

## Step 6: Register your static IP (if Zerodha requires it)

Under SEBI's retail-algo framework, Zerodha may only accept **API orders** from an IP address you've registered on the app.

1. Find your public IP:
   ```bash
   curl -s https://api.ipify.org; echo
   ```
2. In the developer console, open your app and add that IP in the **IP whitelist / Static IP** section.
3. **Home internet usually has a changing (dynamic) IP.** If yours changes, orders will be rejected. Your options:
   - ask your internet provider for a **static IP** add-on, or
   - run the algo on an always-on machine that has a static IP.

Viewing data and logging in work without this. Only order placement is affected.

## Step 7: Enable DDPI so the algo can sell

When you sell shares from your demat, CDSL normally asks for a **TPIN/OTP** authorization. An unattended algo can't type that in, so **sell orders would fail** at the 52-week high.

- Activate **DDPI** in Console → *Account* → *DDPI* (online, small one-time fee, takes about 1–2 working days).
- Without DDPI, you'd have to pre-authorize each sale yourself in Kite every day, which defeats the point.

## Step 8: First login test (still in paper mode)

1. Make sure `config.json` still has `"mode": "paper"`.
2. Open the dashboard (http://localhost:5006) and click **Log in to Kite**.
3. Log in on kite.zerodha.com with your Kite ID, password and TOTP.
4. You'll be sent back to the dashboard. The badge should say **Kite connected AB1234**, and **Data: kite** after the next scan.

If you see "Kite login failed", see [Troubleshooting](#troubleshooting).

## Step 9: Protect your core holdings

If you already own shares you **never** want the algo to touch, list them in `config.json`:

```json
"protected_symbols": ["SYMBOL1", "SYMBOL2"]
```

Protected symbols are removed from the universe and blocked at the order level, for both buy and sell, in paper and live mode. Use the NSE trading symbol, exactly as Kite shows it.

## Step 10: Switch to live

Only when you're ready. **Both** switches are required:

1. `config.json` → `"mode": "live"`
2. `.env` → `KITE_LIVE_CONFIRM=I_ACCEPT_LIVE_TRADING_RISK`
3. Optional, so live P&L starts from zero: move the paper database aside:
   ```bash
   mv data/algo.db data/algo.paper.db
   ```
4. Open the dashboard. The badge should show **LIVE — real orders**.

To stop live trading at any time, click **Pause** (blocks new orders instantly), or undo either switch.

## Every trading day

Kite access tokens **expire every morning around 6 AM IST**. Before 09:15 IST each trading day:

1. Open the dashboard.
2. Click **Log in to Kite** and finish the login.

If you forget, the algo runs **monitor-only** that day (no orders) and shows a macOS notification.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "Kite login failed" | The redirect URL in the console must be exactly `http://127.0.0.1:5006/api/kite/callback`. Check that `.env` has the correct key and secret with no spaces |
| `Invalid api_key` | You copied the key from a different app, or added stray characters. Copy it again |
| `Token is invalid or has expired` | Normal after 6 AM. Log in again |
| Orders rejected: IP not allowed | Register your current public IP ([Step 6](#step-6-register-your-static-ip-if-zerodha-requires-it)) |
| Sell rejected: authorization / TPIN | DDPI isn't active ([Step 7](#step-7-enable-ddpi-so-the-algo-can-sell)) |
| Orders rejected: insufficient funds | Add funds, or lower `starting_capital` / `max_order_value` |
| "Insufficient permission" for historical data | You're on the Personal plan. Fine: the algo uses Yahoo candles automatically |

# What to do at 9 AM on market days (beginner guide)

This page answers one question: **"What do I have to do each morning so the algo can trade?"**
No technical knowledge is needed.

---

## Step 0: Which mode am I in?

Open the dashboard (double-click **Kite SMA Algo India**, or go to http://localhost:5006) and look at the first badge at the top:

| Badge says | Your mode | Go to |
|---|---|---|
| 🟡 **PAPER trading** | Practice mode, pretend money | [Paper mode](#paper-mode-nothing-to-do) |
| 🔴 **LIVE — real orders** | Real money | [Live mode](#live-mode-the-9-am-routine) |
| 🔴 **LIVE (monitor only)** | Live mode, but **not logged in today** | [Live mode](#live-mode-the-9-am-routine) (log in now) |

---

## Paper mode: nothing to do

✅ **No login. No clicks. Nothing.**

The algo starts by itself at 09:10 on every market day and practises with pretend money. Open the dashboard whenever you're curious.

The only thing it needs is **your computer switched on and awake** between 09:15 and 15:30 (on Windows, also signed in; a locked screen is fine).

---

## Live mode: the 9 AM routine

Real-money trading **is automatic**, but Zerodha requires **you** to log in **once every market day**. Your Kite login expires every morning at about 6 AM, and only you can log in again, with your password and TOTP.

**It takes about 2 minutes. Do it any time between 06:00 and 09:15.** Before 09:10 is best: the algo then uses the last minutes before the open to download prices.

### ☐ 1. Wake up the computer

- Switch it on, plug in the charger, open the lid, and check that Wi-Fi works.
- Keep it this way until 15:30. **If the computer sleeps (or, on Windows, you sign out), the algo stops.**

### ☐ 2. Open the dashboard

Double-click **Kite SMA Algo India** (Mac: home folder → *Applications*; Windows: Start menu; Linux: app menu), or open **http://localhost:5006** in your browser.

### ☐ 3. Click "Log in to Kite"

The button is at the top right.

- If you **don't see** the button, you're already logged in for today. Skip to step 5.

### ☐ 4. Log in on the Zerodha page

1. Enter your **Kite user ID** and **password**.
2. Enter the **6-digit TOTP** from your authenticator app.
3. You're sent back to the dashboard and see **"✓ Logged in to Kite for today"**.

### ☐ 5. Click "Test Kite"

Wait a few seconds. You should see:

> **Kite is UP and the algo is connected ✅**

If you see ❌ marks, read the "What to do" column next to each one, or see [Problems](#problems) below.

### ☐ 6. Check the badges

| Badge | Should say |
|---|---|
| Mode | **LIVE — real orders** |
| Kite | **Kite connected** + your user ID |
| Market | **Market open** (from 09:15) |
| Pause | **No** red **PAUSED** badge |

### ☐ 7. Leave it running ✅

That's it. The algo now:
- checks your algo positions every 10 seconds and **sells** any that reach their profit target (large +4.98%, mid +9.98%, small +19.98%)
- every 90 minutes (10:45, 12:15, 13:45, 15:15) also **sells** any that are at their 52-week high
- looks for new 6/30 SMA crossovers that pass all 9 checks and **buys** them (09:20–15:15)
- stops by itself at 15:30

You can close the dashboard window. The algo keeps running in the background.

---

## Questions beginners ask

**Can I skip the login and still have it trade?**
No. Without today's login the algo is **monitor-only**: no buys and **no sells**, not even at a profit target. A macOS notification reminds you.

**Can the login be automated?**
No. Zerodha requires you to log in yourself, and the algo never stores your password or TOTP. One login covers the whole day.

**I logged in late, at 11:30. Is that a problem?**
No. The algo starts trading at the next 5-minute scan.

**What about weekends and holidays?**
Do nothing. The algo knows the NSE holiday list and stays idle.

**I'm travelling and can't log in.**
The algo simply won't trade that day. Your existing shares stay safe in your demat account.

**How do I stop it immediately?**
Click **Pause** on the dashboard. No new orders are placed. Click **Resume** to continue.

**How do I sell everything it bought today?**
Click the red **Exit today's trades** button, check the list, then click **Sell N stocks now**. It works from 09:15 to 15:30 while you're logged in to Kite. Trading then stays paused until you click **Resume**. Stocks bought on earlier days are kept. [More detail](../runbook/RUNBOOK.md#exit-todays-trades-kill-switch-that-sells)

**Will it ever sell my protected stocks?**
No. Anything listed in `protected_symbols` in `settings.json` is never bought or sold.

---

## Problems

| You see | Do this |
|---|---|
| Yellow **Buys stopped: order refused** badge | Kite refused a buy. Hover over the badge for the reason. The most common one is "No IPs configured": add your IP in the Kite developer console ([Kite setup](../kite-setup/KITE_CONNECT_SETUP.md)). The algo tries again every 15 minutes |
| Yellow **Buys stopped: no margin** badge | Not an error. All the money is in use, so the algo only sells for now. It starts buying again by itself when money is free (after a sale, or when you add funds in Kite) |
| Dashboard won't open | Restart the computer (Windows: sign in again), then double-click **Kite SMA Algo India** again |
| "⚠ Kite login failed" | Try **Log in to Kite** again. If it keeps failing, see [Kite setup → Troubleshooting](../kite-setup/KITE_CONNECT_SETUP.md#part-9-troubleshooting) |
| Test Kite: ❌ `access_token` | You're not logged in today. Do steps 3–4 |
| Test Kite: ❌ `kite_api_reachable` | Check your internet. Kite may be down; try again in 5 minutes |
| Badge says **LIVE (monitor only)** | You haven't logged in today, or live mode isn't fully switched on ([Kite setup → Part 7](../kite-setup/KITE_CONNECT_SETUP.md#part-7-switch-to-live-only-when-ready)) |
| Red **PAUSED** badge | Someone clicked Pause. Click **Resume** if you want trading to continue |

---

## Printable one-line version

> **Market day, before 09:15:** Computer on → open dashboard → **Log in to Kite** (password + TOTP) → **Test Kite** shows ✅ → leave it running.
> **Paper mode or holiday:** do nothing.

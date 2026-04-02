# How to Use — Setup & Command Reference

This guide walks you through environment setup and executing trades, including SPX iron condors.

## Project Structure

```
etrade_python_client/
├── config.ini.example          # Copy to config.ini
├── oauth_tokens.json.example   # Copy to oauth_tokens.json
├── ibkr_config.ini.example     # Copy to ibkr_config.ini (IBKR)
├── etrade_python_client.py     # E*TRADE OAuth authentication
├── dual_trade_cli.py           # CLI for placing orders
├── iron_condor.py              # SPX iron condor strategy
└── mcp_server/
    ├── etrade_client.py        # E*TRADE API client
    ├── ibkr_client.py          # IBKR API client
    └── tools.py                # Shared trading tools
```

---

## Table of Contents

1. [Environment Setup](#1-environment-setup)
2. [E*TRADE Configuration](#2-etrade-configuration)
3. [IBKR Configuration (Optional)](#3-ibkr-configuration-optional)
4. [Authentication](#4-authentication)
5. [Placing Trades](#5-placing-trades)
6. [SPX Iron Condor](#6-spx-iron-condor)
7. [Alpaca and Tradier (Multi-Platform)](#7-alpaca-and-tradier-multi-platform)
8. [Troubleshooting](#8-troubleshooting)

---

## 1. Environment Setup

### Prerequisites

- **Python 3.8 or higher** — [Download](https://www.python.org/downloads/) and ensure "Add Python to PATH" is checked during install
- **Windows**: If `python` is not found, use `py` instead, or add Python to PATH

### Step 1: Create Virtual Environment

From the project root:

```powershell
cd etrade_python_client
python -m venv venv
```

On Windows, if `python` is not found:

```powershell
py -m venv venv
```

### Step 2: Activate Virtual Environment

**Windows (PowerShell):**
```powershell
.\venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
venv\Scripts\activate.bat
```

**Linux / macOS:**
```bash
source venv/bin/activate
```

### Step 3: Install Dependencies

From `etrade_python_client`:

```powershell
pip install -r ..\requirements.txt
```

Required packages: `rauth`, `requests`, `ib_insync`.

### Step 4: Run Commands

All commands below assume you are in `etrade_python_client` with the venv activated. You can also run without activating by using the full path:

```powershell
.\venv\Scripts\python.exe iron_condor.py --summary
```

---

## 2. E*TRADE Configuration

### Create Config Files

```powershell
copy config.ini.example config.ini
copy oauth_tokens.json.example oauth_tokens.json
```

### Edit `config.ini`

Open `config.ini` and set your E*TRADE API credentials:

```ini
[DEFAULT]
CONSUMER_KEY = your_consumer_key_here
CONSUMER_SECRET = your_consumer_secret_here
SANDBOX_BASE_URL=https://apisb.etrade.com
PROD_BASE_URL=https://api.etrade.com
```

- Get credentials from [E*TRADE Developer Portal](https://developer.etrade.com/)
- Use sandbox URLs for testing; switch to production when ready

### Optional: Email (order notifications)

To send a confirmation email after every order:

```ini
[EMAIL]
SMTP_HOST = smtp.gmail.com
SMTP_PORT = 587
SMTP_USER = your_email@gmail.com
SMTP_PASSWORD = your_app_password
FROM_ADDR = your_email@gmail.com
NOTIFY_EMAIL = your_email@gmail.com
```

- **NOTIFY_EMAIL**: Address to receive order confirmations (optional). When set, an email is sent after every `place-etrade`, `place-ibkr`, or `place-dual`.
- Or use `--email you@example.com` on any place command to send to a specific address for that run.
- For Gmail, use an [App Password](https://support.google.com/accounts/answer/185833), not your regular password.

---

## 3. IBKR Configuration (Optional)

Required only for IBKR paper trading and SPX iron condor (IBKR legs).

### Step 1: Install TWS or IB Gateway

- Download [TWS](https://www.interactivebrokers.com/en/trading/tws.php) or [IB Gateway](https://www.interactivebrokers.com/en/trading/ibgateway-stable.php)
- Enable **Paper Trading** in your IBKR account
- Start TWS or IB Gateway in **Paper** mode

### Step 2: Enable API

- TWS: **Edit → Global Configuration → API → Settings**
- Check **Enable ActiveX and Socket Clients**
- Note the port (TWS Paper: `7497`, IB Gateway Paper: `4002`)

### Step 3: Create IBKR Config

```powershell
copy ibkr_config.ini.example ibkr_config.ini
```

Edit `ibkr_config.ini`:

```ini
[DEFAULT]
HOST=127.0.0.1
PORT=7497
CLIENT_ID=1
ACCOUNT=
CURRENCY=USD
EXCHANGE=SMART
```

- `PORT`: `7497` for TWS Paper, `4002` for IB Gateway Paper
- `ACCOUNT`: Leave empty to use default paper account

---

## 4. Authentication

Before placing E*TRADE orders, authenticate to generate OAuth tokens:

```powershell
python etrade_python_client.py
```

Follow the prompts to log in via browser. This creates/updates `oauth_tokens.json`.

**Re-authenticate** if you see auth errors or token expiry.

---

## 5. Placing Trades

### Dual-Broker CLI (`dual_trade_cli.py`)

Place **live** on E*TRADE and **paper** on IBKR from one interface.

**Interactive mode:**
```powershell
python dual_trade_cli.py
```

**Place on both platforms:**
```powershell
python dual_trade_cli.py place-dual --symbol AAPL --action BUY --quantity 1
```

**Place E*TRADE only (live):**
```powershell
python dual_trade_cli.py place-etrade --symbol AAPL --action BUY --quantity 1
```

**Place IBKR only (paper):**
```powershell
python dual_trade_cli.py place-ibkr --symbol AAPL --action BUY --quantity 1
```

**Limit order:**
```powershell
python dual_trade_cli.py place-dual --symbol AAPL --action BUY --quantity 1 --price-type LIMIT --limit-price 150.00
```

**Orders and cancels:**
```powershell
python dual_trade_cli.py orders-etrade --status OPEN
python dual_trade_cli.py orders-ibkr
python dual_trade_cli.py cancel-etrade --order-id <order_id>
python dual_trade_cli.py cancel-ibkr --order-id <order_id>
```

**IBKR all trades (executed + failed + open):**
```powershell
python dual_trade_cli.py ibkr-trades
```
*Note: Shows orders from the current session only. For iron condor, run both in the same interactive session: `iron-condor ibkr` then `ibkr-trades`. For full history, use TWS → Account → Trade Log.*

**IBKR combined summary (open orders + session trades + historical executions):**
```powershell
python dual_trade_cli.py ibkr-summary
python dual_trade_cli.py ibkr-summary --time 20260225 --symbol SPX
```

**IBKR historical executions:**
```powershell
python dual_trade_cli.py ibkr-executions
python dual_trade_cli.py ibkr-executions --time 20260201
python dual_trade_cli.py ibkr-executions --symbol BE
```

**Other commands:**
```powershell
python dual_trade_cli.py accounts
python dual_trade_cli.py balance --account-id <account_id_key>
python dual_trade_cli.py quote AAPL
```

---

## 6. SPX Iron Condor

The iron condor strategy uses 4 legs:

- **Leg 1:** Put Sell ~15Δ, 1 DTE  
- **Leg 2:** Put Buy ~0Δ, 2 DTE  
- **Leg 3:** Call Sell ~15Δ, 1 DTE  
- **Leg 4:** Call Buy ~0Δ, 2 DTE  

Market data comes from IBKR (TWS/IB Gateway must be running for summary and IBKR placement).

### Standalone Script (`iron_condor.py`)

**Print summary only (no placement):**
```powershell
python iron_condor.py --summary
```

**Export summary to Markdown:**
```powershell
python iron_condor.py --summary --export iron_condor_summary.md
```

**Place on IBKR (paper) — market order (default):**
```powershell
python iron_condor.py --place-ibkr
```

**Place with limit order (explicit):**
```powershell
python iron_condor.py --place-ibkr --order-type LMT
```

**Place with GTC (Good Till Cancelled) — persists until filled or cancelled:**
```powershell
python iron_condor.py --place-ibkr --order-term GOOD_UNTIL_CANCEL
python iron_condor.py --place-etrade --account YOUR_ACCOUNT_ID_KEY --order-term GOOD_UNTIL_CANCEL
```

**Place on IBKR (paper) — limit order:**
```powershell
python iron_condor.py --place-ibkr --order-type LMT
```

**Place on E*TRADE (live):**
```powershell
python iron_condor.py --place-etrade --account YOUR_ACCOUNT_ID_KEY
```

Get `YOUR_ACCOUNT_ID_KEY` from `python dual_trade_cli.py accounts`.

**Place on both IBKR and E*TRADE:**
```powershell
python iron_condor.py --place-ibkr --place-etrade --account YOUR_ACCOUNT_ID_KEY
```

**Send summary to email:**
```powershell
python iron_condor.py --summary --email you@example.com
python iron_condor.py --place-ibkr --email you@example.com
```

Configure the `[EMAIL]` section in `config.ini` for this to work.

### Via Dual-Broker CLI

```powershell
python dual_trade_cli.py iron-condor --summary
python dual_trade_cli.py iron-condor --place-ibkr
python dual_trade_cli.py iron-condor --place-ibkr --order-term GOOD_UNTIL_CANCEL
python dual_trade_cli.py iron-condor --place-ibkr --order-type LMT
python dual_trade_cli.py iron-condor --place-etrade --account <account_id_key>
python dual_trade_cli.py iron-condor --place-ibkr --place-etrade --account <account_id_key>
python dual_trade_cli.py iron-condor --place-tradier --order-type LMT
```

**Note:** Alpaca does not support SPX index options. Use Tradier or IBKR for SPX iron condors. Tradier supports SPX in sandbox (paper) mode.

---

## 7. Alpaca and Tradier (Multi-Platform)

### Platform Switching

You can place orders on multiple platforms and switch between them:

| Platform | Stock Orders | Iron Condor | Paper/Live |
|----------|--------------|-------------|------------|
| **IBKR** | Yes | Yes (SPX) | Paper (TWS/Gateway) |
| **E*TRADE** | Yes | Yes (SPX, 4 legs) | Live |
| **Alpaca** | Yes | No (SPX not supported) | Paper + Live |
| **Tradier** | Yes | Yes (SPX) | Sandbox + Live |

### Config: config.ini

Add credentials for Alpaca and Tradier in `config.ini`:

```ini
[ALPACA]
API_KEY = your_key
API_SECRET = your_secret
PAPER = true

[TRADIER]
ACCESS_TOKEN = your_token
ACCOUNT_ID = 
SANDBOX = true
```

### Commands

**Place on Alpaca (stocks only):**
```powershell
python dual_trade_cli.py place-alpaca --symbol AAPL --action BUY --quantity 1
```

**Place on Tradier:**
```powershell
python dual_trade_cli.py place-tradier --symbol BE --action BUY --quantity 1
```

**Place on multiple platforms at once:**
```powershell
python dual_trade_cli.py place-multi --platform ibkr,alpaca,tradier --symbol BE --action BUY --quantity 1
```

**Iron condor on Tradier (SPX paper trading):**
```powershell
python iron_condor.py --place-tradier --order-type LMT
```

---

## 8. Troubleshooting

| Issue | Solution |
|-------|----------|
| `Python was not found` | Use `py` instead of `python`, or add Python to PATH. On Windows, disable the Microsoft Store `python` alias in Settings → Apps → App execution aliases. |
| `ib_insync not found` | Run `pip install ib_insync` (or `pip install -r requirements.txt`). |
| IBKR connection refused | Ensure TWS or IB Gateway is running in **Paper** mode. Check `PORT` in `ibkr_config.ini` (7497 for TWS, 4002 for IB Gateway). |
| `ibkr-executions` returns empty | Paper accounts often don't store historical executions via the API. Use TWS/IB Gateway → Account → Trade Log for full history. Try `--time` with today's date (YYYYMMDD) for recent fills. |
| E*TRADE auth error | Run `python etrade_python_client.py` to re-authenticate. |
| `--account required for --place-etrade` | Get your account ID key with `python dual_trade_cli.py accounts` and pass it with `--account <id>`. |
| No default account | Use `--account-id <account_id_key>` in commands that support it. |
| Alpaca SPX error | Alpaca does not support SPX index options. Use Tradier or IBKR for SPX iron condors. |
| Tradier ACCESS_TOKEN | Get from [Tradier Developer](https://developer.tradier.com). Use sandbox token for paper. |

### Security

**Never commit these files:**

- `config.ini` — API credentials  
- `oauth_tokens.json` — OAuth tokens  
- `*.log` — May contain sensitive data  

They are listed in `.gitignore`.

---

## See Also

- [README.md](README.md) — Overview  

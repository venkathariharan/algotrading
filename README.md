# Algotrading — E*TRADE + IBKR Order Placement & Iron Condor

Place orders on E*TRADE (live) and IBKR (paper), and run SPX iron condor strategy.

## Project Structure

```
algotrading/
├── README.md
├── requirements.txt
└── etrade_python_client/
    ├── README.md
    ├── HOW_TO_USE.md
    ├── config.ini.example          # Copy to config.ini
    ├── oauth_tokens.json.example   # Copy to oauth_tokens.json
    ├── ibkr_config.ini.example     # Copy to ibkr_config.ini (for IBKR)
    ├── etrade_python_client.py     # E*TRADE OAuth authentication
    ├── dual_trade_cli.py           # CLI: place orders on both platforms
    ├── iron_condor.py              # SPX iron condor: summarize & place
    └── mcp_server/
        ├── etrade_client.py        # E*TRADE API client
        ├── ibkr_client.py          # IBKR API client
        └── tools.py                # Shared trading tools
```

## Capabilities

- **E*TRADE**: Place stock orders (live)
- **IBKR**: Place stock/options orders (paper)
- **Dual**: Place same order on both platforms
- **Iron Condor**: Build and place 4-leg SPX iron condor (Put Sell 15Δ 1DTE, Put Buy 0Δ 2DTE, Call Sell 15Δ 1DTE, Call Buy 0Δ 2DTE)

## Quick Start

```powershell
cd etrade_python_client
python -m venv venv
.\venv\Scripts\activate
pip install -r ..\requirements.txt
copy config.ini.example config.ini
copy oauth_tokens.json.example oauth_tokens.json
```

Edit `config.ini` with E*TRADE credentials, then authenticate:

```powershell
python etrade_python_client.py
```

## Commands

### Iron Condor (standalone)

```powershell
python iron_condor.py --summary
python iron_condor.py --summary --export summary.md
python iron_condor.py --place-ibkr
python iron_condor.py --place-etrade --account YOUR_ACCOUNT_ID_KEY
python iron_condor.py --place-ibkr --place-etrade --account YOUR_ACCOUNT_ID_KEY
```

### Dual-Broker CLI (interactive or command-line)

```powershell
python dual_trade_cli.py
python dual_trade_cli.py accounts
python dual_trade_cli.py place-dual --symbol AAPL --action BUY --quantity 1
python dual_trade_cli.py place-etrade --symbol AAPL --action BUY --quantity 1
python dual_trade_cli.py place-ibkr --symbol AAPL --action BUY --quantity 1
python dual_trade_cli.py iron-condor --summary
python dual_trade_cli.py iron-condor --place-ibkr --place-etrade --account YOUR_ACCOUNT_ID_KEY
```

## IBKR Setup

1. Start TWS or IB Gateway in **Paper** mode
2. Enable API (Edit → Global Configuration → API → Settings)
3. Copy `ibkr_config.ini.example` to `ibkr_config.ini` (port 7497 for TWS Paper, 4002 for IB Gateway)

## Documentation

- [HOW_TO_USE.md](etrade_python_client/HOW_TO_USE.md) — Setup and command reference

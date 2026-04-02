# E*TRADE + IBKR Trading

Place orders on E*TRADE (live) and IBKR (paper), and run SPX iron condor strategy.

## File Structure

```
etrade_python_client/
├── config.ini.example, oauth_tokens.json.example, ibkr_config.ini.example
├── etrade_python_client.py    # OAuth auth
├── dual_trade_cli.py          # Place orders (E*TRADE + IBKR)
├── iron_condor.py             # SPX iron condor
└── mcp_server/
    ├── etrade_client.py       # E*TRADE API
    ├── ibkr_client.py         # IBKR API
    └── tools.py               # Shared tools
```

## Setup

1. Create venv and install: `pip install -r ..\requirements.txt`
2. Copy `config.ini.example` → `config.ini`, `oauth_tokens.json.example` → `oauth_tokens.json`
3. Edit `config.ini` with E*TRADE API credentials
4. Run `python etrade_python_client.py` to authenticate
5. For IBKR: copy `ibkr_config.ini.example` → `ibkr_config.ini`, start TWS/IB Gateway in Paper mode

## Iron Condor

```powershell
python iron_condor.py --summary
python iron_condor.py --place-ibkr
python iron_condor.py --place-etrade --account <account_id_key>
```

## Dual-Broker CLI

```powershell
python dual_trade_cli.py
python dual_trade_cli.py place-dual --symbol AAPL --action BUY --quantity 1
python dual_trade_cli.py iron-condor --place-ibkr --place-etrade --account <account_id_key>
```

See [HOW_TO_USE.md](HOW_TO_USE.md) for full reference.

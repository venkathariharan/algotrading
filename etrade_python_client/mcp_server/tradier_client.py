"""Tradier API Client - stocks and multileg options (sandbox + live)."""
import configparser
import os
from typing import Any, Dict, List, Optional

import requests


def _occ_symbol(symbol: str, expiry: str, right: str, strike: float) -> str:
    """Build OCC option symbol for Tradier: ROOT(6) + YYMMDD + C/P + strike(8)."""
    root = symbol.strip().upper().ljust(6)[:6].replace(" ", "")
    yy = str(expiry)[2:4]
    mm = str(expiry)[4:6]
    dd = str(expiry)[6:8]
    strike_str = "%08d" % int(float(strike) * 1000)
    return f"{root}{yy}{mm}{dd}{right.upper()[0]}{strike_str}"


class TradierClient:
    """Tradier Brokerage API client for stocks and multileg options."""

    def __init__(self, sandbox: bool = True):
        self.config = configparser.ConfigParser()
        config_path = os.path.join(os.path.dirname(__file__), "..", "config.ini")
        self.config.read(config_path)
        self.token = self._get_config("ACCESS_TOKEN", "")
        if not self.token:
            raise ValueError("TRADIER ACCESS_TOKEN required in config.ini [TRADIER]")
        self.sandbox = sandbox
        self.base = "https://sandbox.tradier.com/v1" if sandbox else "https://api.tradier.com/v1"
        self.account_id = self._get_config("ACCOUNT_ID", "").strip()

    def _get_config(self, key: str, default: str) -> str:
        try:
            return self.config.get("TRADIER", key, fallback=default).strip()
        except (KeyError, configparser.NoSectionError):
            return default

    def _get_account(self) -> str:
        """Get account ID - from config or fetch first account."""
        if self.account_id:
            return self.account_id
        r = requests.get(
            f"{self.base}/accounts",
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=10,
        )
        if r.status_code != 200:
            raise ValueError(f"Failed to get Tradier accounts: {r.text}")
        data = r.json()
        accounts = data.get("accounts", {}).get("account", [])
        if isinstance(accounts, dict):
            accounts = [accounts]
        if not accounts:
            raise ValueError("No Tradier accounts found")
        return str(accounts[0].get("account_number", ""))

    def place_stock_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        order_type: str = "market",
        limit_price: Optional[float] = None,
        duration: str = "day",
    ) -> Dict[str, Any]:
        """Place a stock order."""
        acct = self._get_account()
        url = f"{self.base}/accounts/{acct}/orders"
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        data = {
            "class": "equity",
            "symbol": symbol.upper(),
            "side": "buy" if side.upper() in ("BUY", "BUY_TO_COVER") else "sell",
            "quantity": str(quantity),
            "type": order_type.lower(),
            "duration": "gtc" if duration.upper() == "GOOD_UNTIL_CANCEL" else "day",
        }
        if order_type.lower() == "limit" and limit_price is not None:
            data["price"] = str(limit_price)

        r = requests.post(url, data=data, headers=headers, timeout=30)
        if r.status_code not in (200, 201):
            err = r.json() if r.text else {}
            return {"error": err.get("error", err.get("message", r.text))}
        resp = r.json()
        order = resp.get("order", {}) if isinstance(resp.get("order"), dict) else {}
        return {
            "order_id": str(order.get("id", resp.get("id", ""))),
            "status": order.get("status", "pending"),
            "symbol": symbol,
            "filled": 0,
            "remaining": quantity,
        }

    def place_multileg_order(
        self,
        underlying: str,
        legs: List[Dict[str, Any]],
        quantity: int = 1,
        order_type: str = "market",
        limit_price: Optional[float] = None,
        duration: str = "day",
    ) -> Dict[str, Any]:
        """
        Place multileg options order (e.g. iron condor).
        legs: list of {option_symbol (OCC), side, quantity}
        """
        acct = self._get_account()
        url = f"{self.base}/accounts/{acct}/orders"
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}

        data = {
            "class": "multileg",
            "symbol": underlying.upper(),
            "type": order_type.lower(),
            "duration": "gtc" if duration.upper() == "GOOD_UNTIL_CANCEL" else "day",
        }
        if order_type.lower() == "limit" and limit_price is not None:
            data["price"] = str(abs(limit_price))

        for i, leg in enumerate(legs):
            data[f"option_symbol[{i}]"] = leg["occ_symbol"]
            data[f"side[{i}]"] = "buy_to_open" if leg.get("action") == "BUY" else "sell_to_open"
            data[f"quantity[{i}]"] = str(leg.get("quantity", quantity))

        r = requests.post(url, data=data, headers=headers, timeout=30)
        if r.status_code not in (200, 201):
            err = r.json() if r.text else {}
            return {"error": err.get("error", err.get("message", r.text))}
        resp = r.json()
        order = resp.get("order", {}) if isinstance(resp.get("order"), dict) else {}
        return {
            "order_id": str(order.get("id", resp.get("id", ""))),
            "status": order.get("status", "pending"),
            "filled": 0,
            "remaining": quantity,
        }

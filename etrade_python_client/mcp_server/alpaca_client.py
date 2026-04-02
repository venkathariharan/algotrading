"""Alpaca API Client - stocks and multi-leg options (paper + live)."""
import configparser
import os
from typing import Any, Dict, List, Optional

try:
    from alpaca.trading.client import TradingClient
    from alpaca.trading.requests import MarketOrderRequest, LimitOrderRequest
    from alpaca.trading.enums import OrderSide, TimeInForce, OrderClass
    _ALPACA_AVAILABLE = True
except ImportError:
    _ALPACA_AVAILABLE = False
    TradingClient = None  # type: ignore


def _occ_symbol(symbol: str, expiry: str, right: str, strike: float) -> str:
    """Build OCC option symbol: ROOT(6) + YYMMDD + C/P + strike(8)."""
    root = symbol.strip().upper().ljust(6)[:6].replace(" ", "")
    yy = str(expiry)[2:4]
    mm = str(expiry)[4:6]
    dd = str(expiry)[6:8]
    strike_str = "%08d" % int(float(strike) * 1000)
    return f"{root}{yy}{mm}{dd}{right.upper()[0]}{strike_str}"


class AlpacaClient:
    """Alpaca Trading API client for stocks and multi-leg options."""

    def __init__(self, paper: bool = True):
        if not _ALPACA_AVAILABLE:
            raise RuntimeError("alpaca-py not installed. Run: pip install alpaca-py")
        self.config = configparser.ConfigParser()
        config_path = os.path.join(os.path.dirname(__file__), "..", "config.ini")
        self.config.read(config_path)
        key = self._get_config("API_KEY", "")
        secret = self._get_config("API_SECRET", "")
        if not key or not secret:
            raise ValueError("ALPACA API_KEY and API_SECRET required in config.ini [ALPACA]")
        self.paper = paper
        self.client = TradingClient(key, secret, paper=paper)

    def _get_config(self, key: str, default: str) -> str:
        try:
            return self.config.get("ALPACA", key, fallback=default).strip()
        except (KeyError, configparser.NoSectionError):
            return default

    def place_stock_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        order_type: str = "market",
        limit_price: Optional[float] = None,
        time_in_force: str = "day",
    ) -> Dict[str, Any]:
        """Place a stock order."""
        side_enum = OrderSide.BUY if side.upper() in ("BUY", "BUY_TO_COVER") else OrderSide.SELL
        tif = TimeInForce.GTC if time_in_force.upper() == "GOOD_UNTIL_CANCEL" else TimeInForce.DAY

        if order_type.upper() == "MARKET":
            req = MarketOrderRequest(symbol=symbol.upper(), qty=quantity, side=side_enum, time_in_force=tif)
        else:
            if limit_price is None:
                raise ValueError("limit_price required for limit orders")
            req = LimitOrderRequest(
                symbol=symbol.upper(),
                qty=quantity,
                side=side_enum,
                time_in_force=tif,
                limit_price=str(limit_price),
            )
        order = self.client.submit_order(req)
        return {
            "order_id": str(order.id),
            "status": order.status.value if hasattr(order.status, "value") else str(order.status),
            "symbol": order.symbol,
            "filled": float(getattr(order.filled_qty, "qty", 0) or 0),
            "remaining": float(getattr(order.qty, "qty", 0) or 0) - float(getattr(order.filled_qty, "qty", 0) or 0),
        }

    def place_mleg_order(
        self,
        legs: List[Dict[str, Any]],
        quantity: int = 1,
        order_type: str = "limit",
        limit_price: Optional[float] = None,
        time_in_force: str = "day",
    ) -> Dict[str, Any]:
        """
        Place multi-leg options order (e.g. iron condor).
        legs: list of {symbol (OCC), side, position_intent, ratio_qty}
        limit_price: negative for credit strategies
        """
        import requests
        base = "https://paper-api.alpaca.markets" if self.paper else "https://api.alpaca.markets"
        url = f"{base}/v2/orders"
        headers = {
            "APCA-API-KEY-ID": self._get_config("API_KEY", ""),
            "APCA-API-SECRET-KEY": self._get_config("API_SECRET", ""),
            "Content-Type": "application/json",
        }
        tif = "gtc" if time_in_force.upper() == "GOOD_UNTIL_CANCEL" else "day"
        payload = {
            "order_class": "mleg",
            "type": order_type.lower(),
            "qty": str(quantity),
            "time_in_force": tif,
            "legs": [
                {
                    "side": "buy" if leg.get("action") == "BUY" else "sell",
                    "position_intent": "buy_to_open" if leg.get("action") == "BUY" else "sell_to_open",
                    "symbol": leg["occ_symbol"],
                    "ratio_qty": str(leg.get("ratio_qty", 1)),
                }
                for leg in legs
            ],
        }
        if order_type.lower() == "limit" and limit_price is not None:
            payload["limit_price"] = str(limit_price)
        if order_type.lower() == "market":
            payload["type"] = "market"
            payload.pop("limit_price", None)

        r = requests.post(url, json=payload, headers=headers, timeout=30)
        if r.status_code not in (200, 201):
            err = r.json() if r.text else {}
            return {"error": err.get("message", err.get("detail", f"HTTP {r.status_code}"))}
        data = r.json()
        return {
            "order_id": data.get("id", ""),
            "status": data.get("status", ""),
            "filled": float(data.get("filled_qty", 0) or 0),
            "remaining": float(data.get("qty", 0) or 0) - float(data.get("filled_qty", 0) or 0),
        }

    def get_account(self) -> Dict[str, Any]:
        """Get account info."""
        try:
            acc = self.client.get_account()
            return {
                "id": acc.id,
                "status": acc.status,
                "buying_power": getattr(acc, "buying_power", None),
                "equity": getattr(acc, "equity", None),
            }
        except Exception as e:
            return {"error": str(e)}

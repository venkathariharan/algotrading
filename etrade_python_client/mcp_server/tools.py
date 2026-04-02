"""Trading tools for E*TRADE, IBKR, Alpaca, and Tradier."""
from typing import Any, Dict, List, Optional
from mcp_server.etrade_client import EtradeClient
from mcp_server.ibkr_client import IbkrClient


class EtradeTools:
    """Tools for E*TRADE operations"""
    
    def __init__(self):
        self.client = EtradeClient()
    
    def get_accounts(self) -> Dict[str, Any]:
        """Get list of E*TRADE accounts"""
        try:
            accounts = self.client.get_accounts()
            if accounts is None:
                return {"accounts": [], "count": 0, "error": "Failed to retrieve accounts"}
            if not isinstance(accounts, list):
                accounts = []
            return {
                "accounts": accounts,
                "count": len(accounts)
            }
        except Exception as e:
            return {"accounts": [], "count": 0, "error": str(e)}
    
    def get_account_balance(self, account_id_key: str) -> Dict[str, Any]:
        """Get account balance"""
        balance = self.client.get_account_balance(account_id_key)
        return balance or {"error": "Could not retrieve balance"}
    
    def get_quote(self, symbol: str) -> Dict[str, Any]:
        """Get market quote for a symbol"""
        quote = self.client.get_quote(symbol)
        return quote or {"error": "Could not retrieve quote"}
    
    def place_order(self, account_id_key: str, symbol: str, 
                   action: str, quantity: int, 
                   price_type: str = "MARKET",
                   limit_price: Optional[float] = None,
                   order_term: str = "GOOD_FOR_DAY") -> Dict[str, Any]:
        """
        Place a stock or options order
        
        :param account_id_key: Account ID key
        :param symbol: Stock or option symbol
        :param action: "BUY", "SELL", "BUY_TO_COVER", "SELL_SHORT"
        :param quantity: Number of shares/contracts
        :param price_type: "MARKET" or "LIMIT"
        :param limit_price: Limit price (required if price_type is LIMIT)
        :param order_term: "GOOD_FOR_DAY", "IMMEDIATE_OR_CANCEL", "FILL_OR_KILL"
        :return: Order result
        """
        order_details = {
            "symbol": symbol,
            "order_action": action,
            "quantity": quantity,
            "price_type": price_type,
            "limit_price": limit_price if price_type == "LIMIT" else "",
            "order_term": order_term
        }
        
        result = self.client.place_order(account_id_key, order_details)
        return result
    
    def get_orders(self, account_id_key: str, status: str = "OPEN") -> Dict[str, Any]:
        """
        Get orders for an account by status
        
        :param account_id_key: Account ID key
        :param status: Order status (OPEN, EXECUTED, CANCELLED, REJECTED, EXPIRED, INDIVIDUAL_FILLS)
        :return: Orders data
        """
        orders = self.client.get_orders(account_id_key, status)
        return orders or {"error": "Could not retrieve orders"}
    
    def get_order(self, account_id_key: str, order_id: str) -> Dict[str, Any]:
        """
        Get specific order details by order ID
        
        :param account_id_key: Account ID key
        :param order_id: Order ID
        :return: Order details
        """
        order = self.client.get_order(account_id_key, order_id)
        return order or {"error": "Order not found"}
    
    def cancel_order(self, account_id_key: str, order_id: str) -> Dict[str, Any]:
        """
        Cancel an order
        
        :param account_id_key: Account ID key
        :param order_id: Order ID to cancel
        :return: Cancel result
        """
        result = self.client.cancel_order(account_id_key, order_id)
        return result


class IbkrTools:
    """MCP Tools for IBKR operations (paper trading recommended)"""

    def __init__(self):
        self.client = IbkrClient()

    def place_order(self, order_details: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return self.client.place_order(order_details)
        except Exception as e:
            return {"error": str(e)}

    def get_open_orders(self) -> Dict[str, Any]:
        try:
            orders = self.client.get_open_orders()
            return {"orders": orders, "count": len(orders)}
        except Exception as e:
            return {"orders": [], "count": 0, "error": str(e)}

    def cancel_order(self, order_id: int) -> Dict[str, Any]:
        try:
            return self.client.cancel_order(order_id)
        except Exception as e:
            return {"error": str(e)}

    def get_all_trades(self) -> Dict[str, Any]:
        try:
            return self.client.get_all_trades()
        except Exception as e:
            return {"executed": [], "failed": [], "open": [], "total": 0, "error": str(e)}

    def get_historical_executions(
        self,
        time_filter: Optional[str] = None,
        symbol: Optional[str] = None,
        sec_type: Optional[str] = None,
        side: Optional[str] = None,
        acct_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        try:
            execs = self.client.get_historical_executions(
                time_filter=time_filter,
                symbol=symbol,
                sec_type=sec_type,
                side=side,
                acct_code=acct_code,
            )
            return {"executions": execs, "count": len(execs)}
        except Exception as e:
            return {"executions": [], "count": 0, "error": str(e)}


class AlpacaTools:
    """Tools for Alpaca operations (paper + live)."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from mcp_server.alpaca_client import AlpacaClient
            import configparser
            import os
            config = configparser.ConfigParser()
            config.read(os.path.join(os.path.dirname(__file__), "..", "config.ini"))
            paper = config.get("ALPACA", "PAPER", fallback="true").lower() == "true"
            self._client = AlpacaClient(paper=paper)
        return self._client

    def place_order(self, order_details: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return self.client.place_stock_order(
                symbol=order_details.get("symbol", ""),
                side=order_details.get("action", "BUY"),
                quantity=int(order_details.get("quantity", 1)),
                order_type="market" if order_details.get("order_type", "MKT") == "MKT" else "limit",
                limit_price=order_details.get("limit_price"),
                time_in_force=order_details.get("order_term", "GOOD_FOR_DAY"),
            )
        except Exception as e:
            return {"error": str(e)}

    def place_mleg_order(self, legs: List[Dict[str, Any]], quantity: int = 1,
                         order_type: str = "limit", limit_price: Optional[float] = None,
                         order_term: str = "GOOD_FOR_DAY") -> Dict[str, Any]:
        """
        Place multi-leg options order (e.g. iron condor).
        legs must have: occ_symbol, action, ratio_qty (optional, default 1)
        """
        try:
            prepared = [{"occ_symbol": leg["occ_symbol"], "action": leg["action"],
                        "ratio_qty": leg.get("ratio_qty", 1)} for leg in legs]
            return self.client.place_mleg_order(
                legs=prepared,
                quantity=quantity,
                order_type=order_type.lower(),
                limit_price=limit_price,
                time_in_force=order_term,
            )
        except Exception as e:
            return {"error": str(e)}


class TradierTools:
    """Tools for Tradier operations (sandbox + live)."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from mcp_server.tradier_client import TradierClient
            import configparser
            import os
            config = configparser.ConfigParser()
            config.read(os.path.join(os.path.dirname(__file__), "..", "config.ini"))
            sandbox = config.get("TRADIER", "SANDBOX", fallback="true").lower() == "true"
            self._client = TradierClient(sandbox=sandbox)
        return self._client

    def place_order(self, order_details: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return self.client.place_stock_order(
                symbol=order_details.get("symbol", ""),
                side=order_details.get("action", "BUY"),
                quantity=int(order_details.get("quantity", 1)),
                order_type="market" if order_details.get("order_type", "MKT") == "MKT" else "limit",
                limit_price=order_details.get("limit_price"),
                duration=order_details.get("order_term", "GOOD_FOR_DAY"),
            )
        except Exception as e:
            return {"error": str(e)}

    def place_multileg_order(self, underlying: str, legs: List[Dict[str, Any]],
                             quantity: int = 1, order_type: str = "market",
                             limit_price: Optional[float] = None,
                             order_term: str = "GOOD_FOR_DAY") -> Dict[str, Any]:
        """
        Place multileg options order.
        legs must have: occ_symbol, action, quantity (optional)
        """
        try:
            prepared = [{"occ_symbol": leg["occ_symbol"], "action": leg["action"],
                        "quantity": leg.get("quantity", quantity)} for leg in legs]
            return self.client.place_multileg_order(
                underlying=underlying,
                legs=prepared,
                quantity=quantity,
                order_type=order_type.lower(),
                limit_price=limit_price,
                duration=order_term,
            )
        except Exception as e:
            return {"error": str(e)}


class MultiBrokerTools:
    """Aggregate tools for E*TRADE, IBKR, Alpaca, and Tradier trading."""

    def __init__(self):
        self.etrade = EtradeTools()
        self.ibkr = IbkrTools()
        self.alpaca = AlpacaTools()
        self.tradier = TradierTools()

    # E*TRADE passthroughs
    def get_accounts(self) -> Dict[str, Any]:
        return self.etrade.get_accounts()

    def get_account_balance(self, account_id_key: str) -> Dict[str, Any]:
        return self.etrade.get_account_balance(account_id_key)

    def get_quote(self, symbol: str) -> Dict[str, Any]:
        return self.etrade.get_quote(symbol)

    def place_order(self, account_id_key: str, symbol: str,
                    action: str, quantity: int,
                    price_type: str = "MARKET",
                    limit_price: Optional[float] = None,
                    order_term: str = "GOOD_FOR_DAY") -> Dict[str, Any]:
        return self.etrade.place_order(
            account_id_key, symbol, action, quantity,
            price_type, limit_price, order_term
        )

    def get_orders(self, account_id_key: str, status: str = "OPEN") -> Dict[str, Any]:
        return self.etrade.get_orders(account_id_key, status)

    def get_order(self, account_id_key: str, order_id: str) -> Dict[str, Any]:
        return self.etrade.get_order(account_id_key, order_id)

    def cancel_order(self, account_id_key: str, order_id: str) -> Dict[str, Any]:
        return self.etrade.cancel_order(account_id_key, order_id)

    # IBKR tools
    def place_order_ibkr(self, order_details: Dict[str, Any]) -> Dict[str, Any]:
        return self.ibkr.place_order(order_details)

    def get_ibkr_open_orders(self) -> Dict[str, Any]:
        return self.ibkr.get_open_orders()

    def cancel_order_ibkr(self, order_id: int) -> Dict[str, Any]:
        return self.ibkr.cancel_order(order_id)

    def get_ibkr_all_trades(self) -> Dict[str, Any]:
        return self.ibkr.get_all_trades()

    def get_ibkr_historical_executions(
        self,
        time_filter: Optional[str] = None,
        symbol: Optional[str] = None,
        sec_type: Optional[str] = None,
        side: Optional[str] = None,
        acct_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.ibkr.get_historical_executions(
            time_filter=time_filter,
            symbol=symbol,
            sec_type=sec_type,
            side=side,
            acct_code=acct_code,
        )

    def get_ibkr_history(self) -> Dict[str, Any]:
        """Get IBKR account summary and executions."""
        try:
            return {
                "account_summary": self.ibkr.client.get_account_summary(),
                "executions": self.ibkr.client.get_executions(),
            }
        except Exception as e:
            return {"error": str(e)}

    # Dual routing
    def place_order_dual(self,
                         etrade_account_id_key: str,
                         etrade_symbol: str,
                         etrade_action: str,
                         etrade_quantity: int,
                         etrade_price_type: str = "MARKET",
                         etrade_limit_price: Optional[float] = None,
                         etrade_order_term: str = "GOOD_FOR_DAY",
                         ibkr_order_details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        etrade_result = self.place_order(
            etrade_account_id_key,
            etrade_symbol,
            etrade_action,
            etrade_quantity,
            etrade_price_type,
            etrade_limit_price,
            etrade_order_term,
        )

        if ibkr_order_details is None:
            ibkr_action = "BUY" if etrade_action in ("BUY", "BUY_TO_COVER") else "SELL"
            ibkr_order_details = {
                "symbol": etrade_symbol,
                "action": ibkr_action,
                "quantity": etrade_quantity,
                "order_type": "MKT" if etrade_price_type == "MARKET" else "LMT",
                "limit_price": etrade_limit_price,
                "order_term": etrade_order_term,
                "sec_type": "STK",
            }

        ibkr_result = self.place_order_ibkr(ibkr_order_details)

        return {
            "etrade": etrade_result,
            "ibkr": ibkr_result,
        }

    def place_order_alpaca(self, order_details: Dict[str, Any]) -> Dict[str, Any]:
        """Place stock order on Alpaca."""
        return self.alpaca.place_order(order_details)

    def place_order_tradier(self, order_details: Dict[str, Any]) -> Dict[str, Any]:
        """Place stock order on Tradier."""
        return self.tradier.place_order(order_details)

    def place_order_multi(
        self,
        symbol: str,
        action: str,
        quantity: int,
        platforms: List[str],
        account_id_key: Optional[str] = None,
        price_type: str = "MARKET",
        limit_price: Optional[float] = None,
        order_term: str = "GOOD_FOR_DAY",
    ) -> Dict[str, Any]:
        """
        Place order on multiple platforms. platforms: list of ibkr, etrade, alpaca, tradier.
        """
        results = {}
        od = {
            "symbol": symbol,
            "action": action,
            "quantity": quantity,
            "order_type": "MKT" if price_type == "MARKET" else "LMT",
            "limit_price": limit_price,
            "order_term": order_term,
        }
        for p in platforms:
            p = p.lower()
            if p == "ibkr":
                results["ibkr"] = self.place_order_ibkr(od)
            elif p == "etrade":
                if not account_id_key:
                    results["etrade"] = {"error": "account_id_key required for E*TRADE"}
                else:
                    results["etrade"] = self.place_order(
                        account_id_key, symbol, action, quantity,
                        price_type, limit_price, order_term
                    )
            elif p == "alpaca":
                results["alpaca"] = self.place_order_alpaca(od)
            elif p == "tradier":
                results["tradier"] = self.place_order_tradier(od)
        return results


"""IBKR API Client Wrapper for MCP Server (paper trading via TWS/IB Gateway)."""
import configparser
import logging
import os
from typing import Any, Dict, List, Optional

logger = logging.getLogger('my_logger')

try:
    from ib_insync import IB, Stock, Option, Contract, ComboLeg, Order, ExecutionFilter
except Exception as exc:  # pragma: no cover - runtime dependency
    IB = None  # type: ignore
    Stock = Option = Contract = ComboLeg = Order = ExecutionFilter = None  # type: ignore
    _IB_IMPORT_ERROR = exc
else:
    _IB_IMPORT_ERROR = None


class IbkrClient:
    """Wrapper class for IBKR API operations using ib_insync."""

    def __init__(self):
        self.config = configparser.ConfigParser()
        config_path = os.path.join(os.path.dirname(__file__), '..', 'ibkr_config.ini')
        self.config.read(config_path)
        self.ib = None
        self.host = self._get_config("HOST", "127.0.0.1")
        self.port = int(self._get_config("PORT", "7497"))
        self.client_id = int(self._get_config("CLIENT_ID", "1"))
        self.account = self._get_config("ACCOUNT", "").strip() or None
        self.default_currency = self._get_config("CURRENCY", "USD")
        self.default_exchange = self._get_config("EXCHANGE", "SMART")

    def _get_config(self, key: str, default: str) -> str:
        try:
            return self.config["DEFAULT"].get(key, default)
        except (KeyError, configparser.NoSectionError):
            return default

    def _ensure_ib(self):
        if _IB_IMPORT_ERROR:
            raise RuntimeError(
                "ib_insync is not installed. Run: pip install ib_insync"
            ) from _IB_IMPORT_ERROR
        if self.ib is None:
            self.ib = IB()
        if not self.ib.isConnected():
            self.ib.connect(self.host, self.port, clientId=self.client_id, timeout=5)
        return self.ib

    def _build_single_contract(self, details: Dict[str, Any]):
        sec_type = details.get("sec_type", "STK").upper()
        symbol = details.get("symbol")
        exchange = details.get("exchange", self.default_exchange)
        currency = details.get("currency", self.default_currency)

        if not symbol:
            raise ValueError("symbol is required for IBKR orders")

        if sec_type == "OPT":
            expiry = details.get("expiry")
            strike = details.get("strike")
            right = details.get("right")
            multiplier = details.get("multiplier", "100")
            trading_class = details.get("trading_class", "")
            if not all([expiry, strike, right]):
                raise ValueError("expiry, strike, and right are required for OPT orders")
            return Option(
                symbol,
                expiry,
                float(strike),
                right,
                exchange=exchange,
                currency=currency,
                multiplier=str(multiplier),
                tradingClass=trading_class,
            )

        return Stock(symbol, exchange=exchange, currency=currency)

    def _build_combo_contract(self, details: Dict[str, Any]):
        symbol = details.get("symbol")
        exchange = details.get("exchange", self.default_exchange)
        currency = details.get("currency", self.default_currency)
        legs = details.get("legs") or []

        if not symbol:
            raise ValueError("symbol is required for combo orders")
        if not legs:
            raise ValueError("legs are required for combo orders")

        ib = self._ensure_ib()
        combo = Contract()
        combo.symbol = symbol
        combo.secType = "BAG"
        combo.exchange = exchange
        combo.currency = currency
        combo.comboLegs = []

        for leg in legs:
            leg_contract = self._build_single_contract(leg)
            ib.qualifyContracts(leg_contract)
            combo_leg = ComboLeg()
            combo_leg.conId = leg_contract.conId
            combo_leg.ratio = int(leg.get("ratio", 1))
            combo_leg.action = leg.get("action", "BUY")
            combo_leg.exchange = leg.get("exchange", exchange)
            combo.comboLegs.append(combo_leg)

        return combo

    def place_order(self, order_details: Dict[str, Any]) -> Dict[str, Any]:
        ib = self._ensure_ib()

        order_type = order_details.get("order_type", "MKT").upper()
        action = order_details.get("action", "BUY").upper()
        quantity = int(order_details.get("quantity", 1))
        limit_price = order_details.get("limit_price")

        if order_details.get("legs"):
            contract = self._build_combo_contract(order_details)
        else:
            contract = self._build_single_contract(order_details)
            ib.qualifyContracts(contract)

        # Map order_term to IBKR TIF (Time In Force)
        order_term = order_details.get("order_term", "GOOD_FOR_DAY").upper()
        tif_map = {
            "GOOD_FOR_DAY": "DAY",
            "GOOD_UNTIL_CANCEL": "GTC",
            "IMMEDIATE_OR_CANCEL": "IOC",
            "FILL_OR_KILL": "FOK",
        }
        tif = tif_map.get(order_term, "DAY")

        order = Order()
        order.action = action
        order.totalQuantity = quantity
        order.orderType = order_type
        order.tif = tif
        if order_type == "LMT":
            if limit_price is None:
                raise ValueError("limit_price is required for LMT orders")
            order.lmtPrice = float(limit_price)
        if self.account:
            order.account = self.account

        trade = ib.placeOrder(contract, order)
        ib.sleep(0.5)

        return {
            "order_id": trade.order.orderId,
            "status": trade.orderStatus.status,
            "filled": trade.orderStatus.filled,
            "remaining": trade.orderStatus.remaining,
        }

    def get_open_orders(self) -> List[Dict[str, Any]]:
        ib = self._ensure_ib()
        results = []
        for trade in ib.openTrades():
            contract = trade.contract
            results.append({
                "order_id": trade.order.orderId,
                "status": trade.orderStatus.status,
                "action": trade.order.action,
                "quantity": trade.order.totalQuantity,
                "symbol": getattr(contract, "symbol", None),
                "sec_type": getattr(contract, "secType", None),
            })
        return results

    def cancel_order(self, order_id: int) -> Dict[str, Any]:
        ib = self._ensure_ib()
        for trade in ib.openTrades():
            if trade.order.orderId == int(order_id):
                ib.cancelOrder(trade.order)
                return {"order_id": order_id, "status": "CANCELLED"}
        return {"error": f"Order {order_id} not found in open orders"}

    def get_executions(self) -> List[Dict[str, Any]]:
        """Get executions (fills) from this session."""
        ib = self._ensure_ib()
        results = []
        for fill in ib.fills():
            exec_obj = fill.execution
            contract = fill.contract
            results.append({
                "exec_id": exec_obj.execId,
                "order_id": exec_obj.orderId,
                "time": str(exec_obj.time) if exec_obj.time else None,
                "symbol": getattr(contract, "symbol", None),
                "sec_type": getattr(contract, "secType", None),
                "side": exec_obj.side,
                "shares": exec_obj.shares,
                "price": exec_obj.price,
                "account": exec_obj.acctNumber,
            })
        return results

    def get_historical_executions(
        self,
        time_filter: Optional[str] = None,
        symbol: Optional[str] = None,
        sec_type: Optional[str] = None,
        side: Optional[str] = None,
        acct_code: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get historical executions via reqExecutions, with fallback to session fills.
        Note: Paper accounts often don't store historical executions; reqExecutions may
        return empty. In that case we fall back to fills() (current session only).
        time_filter: "yyyymmdd hh:mm:ss" - only executions after this time
        symbol, sec_type, side, acct_code: optional filters
        """
        ib = self._ensure_ib()

        def _fill_to_dict(fill):
            exec_obj = fill.execution
            contract = fill.contract
            return {
                "exec_id": exec_obj.execId,
                "order_id": exec_obj.orderId,
                "time": str(exec_obj.time) if exec_obj.time else None,
                "symbol": getattr(contract, "symbol", None),
                "sec_type": getattr(contract, "secType", None),
                "side": exec_obj.side,
                "shares": exec_obj.shares,
                "price": exec_obj.price,
                "account": exec_obj.acctNumber,
            }

        # Try reqExecutions (may return empty for paper accounts - IBKR limitation)
        use_filter = any([time_filter, symbol, sec_type, side, acct_code or self.account])
        if use_filter:
            exec_filter = ExecutionFilter(
                clientId=self.client_id,
                acctCode=(acct_code or self.account or ""),
                time=time_filter or "",
                symbol=symbol or "",
                secType=sec_type or "",
                exchange="",
                side=side or "",
            )
            fills = ib.reqExecutions(exec_filter)
        else:
            exec_filter = ExecutionFilter(
                clientId=self.client_id,
                acctCode=(self.account or ""),
                time="",
                symbol="",
                secType="",
                exchange="",
                side="",
            )
            fills = ib.reqExecutions(exec_filter)

        results = [_fill_to_dict(f) for f in fills]

        # Fallback: if reqExecutions returned empty, use session fills (ib.fills())
        # Paper accounts often don't support historical executions via reqExecutions
        if not results:
            session_fills = ib.fills()
            results = [_fill_to_dict(f) for f in session_fills]
            # Apply filters to session fills
            if symbol:
                results = [r for r in results if (r.get("symbol") or "").upper() == symbol.upper()]
            if side:
                results = [r for r in results if (r.get("side") or "").upper() == side.upper()]

        return results

    def get_all_trades(self) -> Dict[str, Any]:
        """
        Get all trades (executed, failed, open) from this session.
        Returns: {executed: [...], failed: [...], open: [...], total: N}
        """
        ib = self._ensure_ib()
        all_trades = ib.trades()

        def _trade_to_dict(t):
            contract = t.contract
            status = t.orderStatus.status
            filled = getattr(t.orderStatus, "filled", 0) or 0
            if hasattr(t, "filled") and callable(t.filled):
                filled = t.filled()
            sym = getattr(contract, "symbol", None)
            sec = getattr(contract, "secType", None)
            # BAG = combo (e.g. iron condor); show as "SPX BAG" for clarity
            display_sym = f"{sym} BAG" if sec == "BAG" else sym
            return {
                "order_id": t.order.orderId,
                "status": status,
                "symbol": display_sym,
                "sec_type": sec,
                "action": t.order.action,
                "quantity": t.order.totalQuantity,
                "filled": filled,
                "remaining": getattr(t.orderStatus, "remaining", 0),
                "avg_price": getattr(t.orderStatus, "avgFillPrice", 0),
                "advanced_error": getattr(t, "advancedError", "") or "",
            }

        executed = []
        failed = []
        open_list = []

        for t in all_trades:
            d = _trade_to_dict(t)
            status = d["status"]
            if status == "Filled":
                executed.append(d)
            elif status in ("Cancelled", "ApiCancelled"):
                failed.append(d)
            else:
                open_list.append(d)

        return {
            "executed": executed,
            "failed": failed,
            "open": open_list,
            "total": len(all_trades),
        }

    def get_account_summary(self) -> List[Dict[str, Any]]:
        """Get account summary (balance, equity, etc.)."""
        ib = self._ensure_ib()
        summary = ib.accountSummary()
        return [
            {
                "account": av.account,
                "tag": av.tag,
                "value": av.value,
                "currency": av.currency,
            }
            for av in summary
        ]

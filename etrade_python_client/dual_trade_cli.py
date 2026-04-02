#!/usr/bin/env python
"""
Dual-Broker Command Line Interface
Place live trades on E*TRADE and paper trades on IBKR from a single CLI.
"""
import sys
import os
import json
import argparse
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp_server.tools import MultiBrokerTools
from email_utils import get_notify_email


def print_json(data, indent=2):
    """Pretty print JSON data."""
    print(json.dumps(data, indent=indent))


def get_default_account(tools: MultiBrokerTools) -> Optional[str]:
    """Get the first/default E*TRADE account ID key."""
    result = tools.get_accounts()
    if "error" in result or not result.get("accounts"):
        return None
    accounts = result.get("accounts", [])
    if accounts:
        return accounts[0].get("accountIdKey")
    return None


# --- E*TRADE commands (same as etrade_cli) ---

def cmd_accounts(tools: MultiBrokerTools):
    """List E*TRADE accounts."""
    print("\n" + "=" * 80)
    print("E*TRADE ACCOUNTS")
    print("=" * 80)
    result = tools.get_accounts()
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    accounts = result.get("accounts", [])
    count = result.get("count", 0)
    print(f"\nTotal Accounts: {count}\n")
    for i, acc in enumerate(accounts, 1):
        print(f"Account {i}: {acc.get('accountName', 'N/A')}")
        print(f"  Account ID: {acc.get('accountId')}")
        print(f"  Account ID Key: {acc.get('accountIdKey')}")
        print(f"  Type: {acc.get('accountDesc')} ({acc.get('accountType')})")
        print(f"  Mode: {acc.get('accountMode')}")
        print(f"  Status: {acc.get('accountStatus')}")
        print()


def cmd_balance(tools: MultiBrokerTools, account_id_key: Optional[str] = None):
    """Get E*TRADE account balance."""
    if not account_id_key:
        account_id_key = get_default_account(tools)
        if not account_id_key:
            print("Error: No accounts found and no account_id_key provided")
            return
        print(f"Using default account: {account_id_key}")
    print("\n" + "=" * 80)
    print("E*TRADE ACCOUNT BALANCE")
    print("=" * 80)
    result = tools.get_account_balance(account_id_key)
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    print_json(result)


def cmd_quote(tools: MultiBrokerTools, symbol: str):
    """Get market quote."""
    print("\n" + "=" * 80)
    print(f"MARKET QUOTE: {symbol.upper()}")
    print("=" * 80)
    result = tools.get_quote(symbol.upper())
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    print_json(result)


def _send_order_email(email_to: str, platform: str, symbol: str, action: str, quantity: int,
                      result: dict, limit_price: Optional[float] = None):
    """Send order confirmation email."""
    from datetime import datetime
    from email_utils import send_email
    body = f"Order placed on {platform}\n\n"
    body += f"Symbol: {symbol}\nAction: {action}\nQuantity: {quantity}\n"
    if limit_price is not None:
        body += f"Limit Price: {limit_price}\n"
    body += f"\nResult: {result}\n"
    body += f"\nTime: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    subject = f"Order Placed: {action} {quantity} {symbol} @ {platform}"
    err = send_email(email_to, subject, body)
    if err:
        print(f"\nEmail notification failed: {err}")
    else:
        print(f"\nConfirmation sent to {email_to}")


def cmd_place_etrade(tools: MultiBrokerTools, symbol: str, action: str, quantity: int,
                     account_id_key: Optional[str] = None, price_type: str = "MARKET",
                     limit_price: Optional[float] = None, order_term: str = "GOOD_FOR_DAY",
                     email_to: Optional[str] = None):
    """Place order on E*TRADE only (live)."""
    if not account_id_key:
        account_id_key = get_default_account(tools)
        if not account_id_key:
            print("Error: No accounts found and no account_id_key provided")
            return
        print(f"Using default account: {account_id_key}")
    print("\n" + "=" * 80)
    print("PLACE ORDER (E*TRADE LIVE)")
    print("=" * 80)
    print(f"Symbol: {symbol} | Action: {action} | Qty: {quantity} | Type: {price_type}")
    result = tools.place_order(
        account_id_key, symbol.upper(), action, quantity,
        price_type, limit_price, order_term
    )
    if "error" in result:
        print(f"\nError: {result['error']}")
        if email_to:
            _send_order_email(email_to, "E*TRADE", symbol, action, quantity, result, limit_price)
    elif result.get("success"):
        print("\n[SUCCESS] E*TRADE order placed!")
        print(f"Order ID: {result.get('order_id')}")
        if email_to:
            _send_order_email(email_to, "E*TRADE", symbol, action, quantity, result, limit_price)
    else:
        print_json(result)
        if email_to:
            _send_order_email(email_to, "E*TRADE", symbol, action, quantity, result, limit_price)


def cmd_place_ibkr(tools: MultiBrokerTools, order_details: dict, email_to: Optional[str] = None):
    """Place order on IBKR only (paper)."""
    print("\n" + "=" * 80)
    print("PLACE ORDER (IBKR PAPER)")
    print("=" * 80)
    result = tools.place_order_ibkr(order_details)
    if "error" in result:
        print(f"\nError: {result['error']}")
    else:
        print("\n[SUCCESS] IBKR paper order placed!")
        print(f"Order ID: {result.get('order_id')} | Status: {result.get('status')}")
        if email_to:
            _send_order_email(
                email_to, "IBKR", order_details.get("symbol", ""),
                order_details.get("action", ""), order_details.get("quantity", 0),
                result, order_details.get("limit_price")
            )
        print_json(result)


def cmd_place_dual(tools: MultiBrokerTools, symbol: str, action: str, quantity: int,
                  account_id_key: Optional[str] = None, price_type: str = "MARKET",
                  limit_price: Optional[float] = None, order_term: str = "GOOD_FOR_DAY",
                  email_to: Optional[str] = None):
    """Place order on both E*TRADE (live) and IBKR (paper)."""
    if not account_id_key:
        account_id_key = get_default_account(tools)
        if not account_id_key:
            print("Error: No accounts found and no account_id_key provided")
            return
        print(f"Using default account: {account_id_key}")
    print("\n" + "=" * 80)
    print("PLACE ORDER (E*TRADE LIVE + IBKR PAPER)")
    print("=" * 80)
    print(f"Symbol: {symbol} | Action: {action} | Qty: {quantity} | Type: {price_type}")
    result = tools.place_order_dual(
        account_id_key, symbol.upper(), action, quantity,
        price_type, limit_price, order_term, ibkr_order_details=None
    )
    print("\n--- E*TRADE (Live) ---")
    etrade = result.get("etrade", {})
    if "error" in etrade:
        print(f"Error: {etrade['error']}")
    elif etrade.get("success"):
        print(f"[SUCCESS] Order ID: {etrade.get('order_id')}")
    else:
        print_json(etrade)
    print("\n--- IBKR (Paper) ---")
    ibkr = result.get("ibkr", {})
    if "error" in ibkr:
        print(f"Error: {ibkr['error']}")
    else:
        print(f"[SUCCESS] Order ID: {ibkr.get('order_id')} | Status: {ibkr.get('status')}")
    if email_to and (etrade.get("success") or ibkr.get("order_id")):
        body = f"Order placed on E*TRADE + IBKR\n\nSymbol: {symbol} | Action: {action} | Qty: {quantity}\n\n"
        body += f"E*TRADE: {etrade}\nIBKR: {ibkr}"
        from datetime import datetime
        from email_utils import send_email
        subject = f"Order Placed: {action} {quantity} {symbol}"
        err = send_email(email_to, subject, body)
        if err:
            print(f"\nEmail notification failed: {err}")
        else:
            print(f"\nConfirmation sent to {email_to}")


def cmd_place_alpaca(tools: MultiBrokerTools, order_details: dict, email_to: Optional[str] = None):
    """Place order on Alpaca (paper or live)."""
    print("\n" + "=" * 80)
    print("PLACE ORDER (ALPACA)")
    print("=" * 80)
    result = tools.place_order_alpaca(order_details)
    if "error" in result:
        print(f"\nError: {result['error']}")
    else:
        print("\n[SUCCESS] Alpaca order placed!")
        print(f"Order ID: {result.get('order_id')} | Status: {result.get('status')}")
        if email_to:
            _send_order_email(
                email_to, "Alpaca", order_details.get("symbol", ""),
                order_details.get("action", ""), order_details.get("quantity", 0),
                result, order_details.get("limit_price")
            )
        print_json(result)


def cmd_place_tradier(tools: MultiBrokerTools, order_details: dict, email_to: Optional[str] = None):
    """Place order on Tradier (sandbox or live)."""
    print("\n" + "=" * 80)
    print("PLACE ORDER (TRADIER)")
    print("=" * 80)
    result = tools.place_order_tradier(order_details)
    if "error" in result:
        print(f"\nError: {result['error']}")
    else:
        print("\n[SUCCESS] Tradier order placed!")
        print(f"Order ID: {result.get('order_id')} | Status: {result.get('status')}")
        if email_to:
            _send_order_email(
                email_to, "Tradier", order_details.get("symbol", ""),
                order_details.get("action", ""), order_details.get("quantity", 0),
                result, order_details.get("limit_price")
            )
        print_json(result)


def cmd_place_multi(tools: MultiBrokerTools, symbol: str, action: str, quantity: int,
                    platforms: List[str], account_id_key: Optional[str] = None,
                    price_type: str = "MARKET", limit_price: Optional[float] = None,
                    order_term: str = "GOOD_FOR_DAY", email_to: Optional[str] = None):
    """Place order on multiple platforms (ibkr, etrade, alpaca, tradier)."""
    print("\n" + "=" * 80)
    print(f"PLACE ORDER (Multi: {', '.join(platforms)})")
    print("=" * 80)
    print(f"Symbol: {symbol} | Action: {action} | Qty: {quantity} | Type: {price_type}")
    result = tools.place_order_multi(
        symbol=symbol.upper(), action=action, quantity=quantity,
        platforms=platforms, account_id_key=account_id_key,
        price_type=price_type, limit_price=limit_price, order_term=order_term,
    )
    for p, res in result.items():
        print(f"\n--- {p.upper()} ---")
        if "error" in res:
            print(f"Error: {res['error']}")
        else:
            print(f"[SUCCESS] Order ID: {res.get('order_id')} | Status: {res.get('status')}")
    if email_to and any(not r.get("error") for r in result.values()):
        body = f"Order placed on {', '.join(platforms)}\n\nSymbol: {symbol} | Action: {action} | Qty: {quantity}\n\n"
        body += "\n".join(f"{k}: {v}" for k, v in result.items())
        from datetime import datetime
        from email_utils import send_email
        subject = f"Order Placed: {action} {quantity} {symbol}"
        err = send_email(email_to, subject, body)
        if err:
            print(f"\nEmail notification failed: {err}")
        else:
            print(f"\nConfirmation sent to {email_to}")


def cmd_orders_etrade(tools: MultiBrokerTools, status: str = "OPEN",
                      account_id_key: Optional[str] = None):
    """Get E*TRADE orders."""
    if not account_id_key:
        account_id_key = get_default_account(tools)
        if not account_id_key:
            print("Error: No accounts found")
            return
    print("\n" + "=" * 80)
    print(f"E*TRADE ORDERS (Status: {status})")
    print("=" * 80)
    result = tools.get_orders(account_id_key, status)
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    orders = result.get("OrdersResponse", {}).get("Order", [])
    if not orders:
        print(f"No {status.lower()} orders found.")
    else:
        for i, order in enumerate(orders, 1):
            print(f"\nOrder {i}: ID={order.get('orderId')}")
            if "OrderDetail" in order and order["OrderDetail"]:
                details = order["OrderDetail"][0] if isinstance(order["OrderDetail"], list) else order["OrderDetail"]
                if "Instrument" in details and details["Instrument"]:
                    inst = details["Instrument"][0] if isinstance(details["Instrument"], list) else details["Instrument"]
                    print(f"  Symbol: {inst.get('Product', {}).get('symbol')} | Action: {inst.get('orderAction')} | Qty: {inst.get('orderedQuantity')}")
                print(f"  Price: {details.get('priceType')} | Status: {details.get('status')}")


def cmd_orders_ibkr(tools: MultiBrokerTools):
    """Get IBKR open orders (paper)."""
    print("\n" + "=" * 80)
    print("IBKR OPEN ORDERS (Paper)")
    print("=" * 80)
    result = tools.get_ibkr_open_orders()
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    orders = result.get("orders", [])
    count = result.get("count", 0)
    if count == 0:
        print("No open orders.")
    else:
        for o in orders:
            print(f"  Order {o.get('order_id')}: {o.get('action')} {o.get('quantity')} {o.get('symbol')} ({o.get('sec_type')}) - {o.get('status')}")


def cmd_order_etrade(tools: MultiBrokerTools, order_id: str,
                     account_id_key: Optional[str] = None):
    """Get E*TRADE order details."""
    if not account_id_key:
        account_id_key = get_default_account(tools)
        if not account_id_key:
            print("Error: No accounts found")
            return
    result = tools.get_order(account_id_key, order_id)
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    print_json(result)


def cmd_cancel_etrade(tools: MultiBrokerTools, order_id: str,
                      account_id_key: Optional[str] = None):
    """Cancel E*TRADE order."""
    if not account_id_key:
        account_id_key = get_default_account(tools)
        if not account_id_key:
            print("Error: No accounts found")
            return
    result = tools.cancel_order(account_id_key, order_id)
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    print("[SUCCESS] E*TRADE order cancelled!")


def cmd_cancel_ibkr(tools: MultiBrokerTools, order_id: int):
    """Cancel IBKR order (paper)."""
    result = tools.cancel_order_ibkr(order_id)
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    print(f"[SUCCESS] IBKR order {order_id} cancelled!")


def cmd_iron_condor(summary_only: bool = False, place_ibkr: bool = False,
                    place_etrade: bool = False, place_alpaca: bool = False,
                    place_tradier: bool = False, account_id_key: Optional[str] = None,
                    tools: Optional["MultiBrokerTools"] = None,
                    order_term: str = "GOOD_FOR_DAY",
                    order_type: str = "MKT",
                    data_source: str = "etrade"):
    """SPX Iron Condor: summarize and optionally place on IBKR, E*TRADE, Alpaca, or Tradier."""
    from iron_condor import (
        summarize_and_print, place_ibkr as place_ibkr_fn, place_etrade as place_etrade_fn,
        place_alpaca as place_alpaca_fn, place_tradier as place_tradier_fn,
    )
    order_data = summarize_and_print(data_source=data_source)
    if not order_data:
        return
    if summary_only:
        return
    if place_ibkr:
        print(f"\nPlacing on IBKR (paper) - {order_type} order, {order_term}...")
        if tools:
            od = dict(order_data["ibkr_order"])
            od["order_term"] = order_term
            od["order_type"] = order_type
            if order_type == "MKT":
                od.pop("limit_price", None)
            result = tools.place_order_ibkr(od)
        else:
            result = place_ibkr_fn(order_data, order_type=order_type, order_term=order_term)
        print("Result:", result)
    if place_etrade:
        acc = account_id_key or (get_default_account(tools or MultiBrokerTools()) if tools else None)
        if not acc:
            print("Error: No E*TRADE account. Use --account or run 'accounts' first.")
            return
        print(f"\nPlacing on E*TRADE (live) - {order_term}...")
        result = place_etrade_fn(order_data, acc, order_term=order_term)
        print("Result:", result)
    if place_alpaca:
        print(f"\nPlacing on Alpaca - {order_type} order, {order_term}...")
        result = place_alpaca_fn(order_data, order_type=order_type, order_term=order_term)
        print("Result:", result)
    if place_tradier:
        print(f"\nPlacing on Tradier - {order_type} order, {order_term}...")
        result = place_tradier_fn(order_data, order_type=order_type, order_term=order_term)
        print("Result:", result)


def cmd_ibkr_trades(tools: MultiBrokerTools):
    """Show all IBKR trades: executed, failed (cancelled), and open."""
    result = tools.get_ibkr_all_trades()
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    print("\n" + "=" * 60)
    print("IBKR ALL TRADES (Executed + Failed + Open)")
    print("=" * 60)
    executed = result.get("executed", [])
    failed = result.get("failed", [])
    open_list = result.get("open", [])
    total = result.get("total", 0)

    print("\n--- EXECUTED ---")
    if not executed:
        print("  (none)")
    else:
        for t in executed:
            print("  #{} | {} {} {} | filled {} @ {} | {}".format(
                t.get("order_id"), t.get("action"), t.get("quantity"), t.get("symbol"),
                t.get("filled"), t.get("avg_price"), t.get("status")))

    print("\n--- FAILED (Cancelled/Rejected) ---")
    if not failed:
        print("  (none)")
    else:
        for t in failed:
            err = t.get("advanced_error", "")
            print("  #{} | {} {} {} | {} {}".format(
                t.get("order_id"), t.get("action"), t.get("quantity"), t.get("symbol"),
                t.get("status"), f"| {err}" if err else ""))

    print("\n--- OPEN ---")
    if not open_list:
        print("  (none)")
    else:
        for t in open_list:
            print("  #{} | {} {} {} | remaining {} | {}".format(
                t.get("order_id"), t.get("action"), t.get("quantity"), t.get("symbol"),
                t.get("remaining"), t.get("status")))

    print(f"\n  Total: {total} trade(s)")
    if total == 0:
        print("\n  Note: Shows orders from this session only. For iron condor, run both in same session:")
        print("  > iron-condor ibkr")
        print("  > ibkr-trades")


def cmd_ibkr_summary(tools: MultiBrokerTools, time_filter: Optional[str] = None,
                     symbol: Optional[str] = None):
    """Combined IBKR summary: open orders, session trades, and historical executions."""
    print("\n" + "=" * 70)
    print("IBKR TRADES SUMMARY (Open Orders + Session Trades + Historical Executions)")
    print("=" * 70)

    # 1. Open orders
    print("\n--- OPEN ORDERS ---")
    result = tools.get_ibkr_open_orders()
    if "error" in result:
        print(f"  Error: {result['error']}")
    else:
        orders = result.get("orders", [])
        if not orders:
            print("  (none)")
        else:
            for o in orders:
                sym = o.get("symbol", "")
                if o.get("sec_type") == "BAG":
                    sym = sym + " BAG" if sym else "SPX BAG"
                print("  #{} | {} {} {} | {}".format(
                    o.get("order_id"), o.get("action"), o.get("quantity"),
                    sym or o.get("symbol"), o.get("status")))

    # 2. Session trades (executed, failed, open)
    print("\n--- SESSION TRADES (this connection) ---")
    result = tools.get_ibkr_all_trades()
    if "error" in result:
        print(f"  Error: {result['error']}")
    else:
        executed = result.get("executed", [])
        failed = result.get("failed", [])
        open_list = result.get("open", [])
        total = result.get("total", 0)
        if total == 0:
            print("  (none)")
            print("  Note: Place iron condor in same session to see it here.")
        else:
            for t in executed:
                print("  #{} | {} {} {} | filled {} @ {} | {}".format(
                    t.get("order_id"), t.get("action"), t.get("quantity"), t.get("symbol"),
                    t.get("filled"), t.get("avg_price"), t.get("status")))
            for t in failed:
                err = t.get("advanced_error", "")
                print("  #{} | {} {} {} | {} {}".format(
                    t.get("order_id"), t.get("action"), t.get("quantity"), t.get("symbol"),
                    t.get("status"), f"| {err}" if err else ""))
            for t in open_list:
                print("  #{} | {} {} {} | remaining {} | {}".format(
                    t.get("order_id"), t.get("action"), t.get("quantity"), t.get("symbol"),
                    t.get("remaining"), t.get("status")))
        print(f"  Total: {total} trade(s)")

    # 3. Historical executions
    print("\n--- HISTORICAL EXECUTIONS (fills) ---")
    tf = (time_filter + " 00:00:00") if time_filter and " " not in time_filter else time_filter
    result = tools.get_ibkr_historical_executions(
        time_filter=tf, symbol=symbol,
    )
    if "error" in result:
        print(f"  Error: {result['error']}")
    else:
        execs = result.get("executions", [])
        count = result.get("count", 0)
        if count == 0:
            print("  (none)")
            print("  Note: Paper accounts often don't store historical executions via API.")
            print("  For full history: TWS/IB Gateway → Account → Trade Log")
        else:
            for ex in execs:
                print("  {} | {} {} {} @ {} | Order #{}".format(
                    ex.get("time", "N/A"), ex.get("side", ""), ex.get("shares", ""),
                    ex.get("symbol", ""), ex.get("price", ""), ex.get("order_id", ""),
                ))
        print(f"  Total: {count} execution(s)")

    print("\n" + "=" * 70)


def cmd_ibkr_executions(tools: MultiBrokerTools, time_filter: Optional[str] = None,
                        symbol: Optional[str] = None, side: Optional[str] = None,
                        account: Optional[str] = None):
    """Show IBKR historical executions (full history, not just current session)."""
    result = tools.get_ibkr_historical_executions(
        time_filter=time_filter,
        symbol=symbol,
        side=side,
        acct_code=account,
    )
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    execs = result.get("executions", [])
    count = result.get("count", 0)
    print("\n" + "=" * 60)
    print("IBKR HISTORICAL EXECUTIONS")
    print("=" * 60)
    if count == 0:
        print("  No executions found.")
        print("\n  Note: Paper accounts often don't store historical executions via the API.")
        print("  For full history, use TWS/IB Gateway: Account → Trade Log")
    else:
        for ex in execs:
            print("  {} | {} {} {} @ {} | Order #{}".format(
                ex.get("time", "N/A"), ex.get("side", ""), ex.get("shares", ""),
                ex.get("symbol", ""), ex.get("price", ""), ex.get("order_id", ""),
            ))
    print(f"\n  Total: {count} execution(s)")


def cmd_ibkr_history(tools: MultiBrokerTools):
    """Show IBKR account summary and executions."""
    result = tools.get_ibkr_history()
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    print("\n" + "=" * 60)
    print("IBKR ACCOUNT SUMMARY")
    print("=" * 60)
    for row in result.get("account_summary", []):
        print("  {}: {} {}".format(row.get("tag", ""), row.get("value", ""), row.get("currency") or ""))
    print("\n" + "=" * 60)
    print("IBKR EXECUTIONS (Fills from this session)")
    print("=" * 60)
    execs = result.get("executions", [])
    if not execs:
        print("  No executions in this session.")
    else:
        for ex in execs:
            print("  {} | {} {} {} @ {} | Order #{}".format(
                ex.get("time", "N/A"), ex.get("side", ""), ex.get("shares", ""),
                ex.get("symbol", ""), ex.get("price", ""), ex.get("order_id", ""),
            ))


def interactive_mode():
    """Interactive REPL for dual trading."""
    tools = MultiBrokerTools()
    print("=" * 80)
    print("Dual-Broker CLI (E*TRADE Live + IBKR Paper)")
    print("=" * 80)
    print("\nE*TRADE (live): accounts, balance, quote, place-etrade, orders-etrade, order-etrade, cancel-etrade")
    print("IBKR (paper):   place-ibkr, orders-ibkr, cancel-ibkr")
    print("Alpaca:         place-alpaca")
    print("Tradier:        place-tradier")
    print("Dual:           place-dual (E*TRADE + IBKR)")
    print("Multi:          place-multi --platform ibkr,alpaca,tradier")
    print("Iron Condor:    iron-condor [summary|ibkr|etrade|tradier|both]")
    print("\nType 'help' for details, 'exit' to quit.")
    print("=" * 80)

    while True:
        try:
            line = input("\n> ").strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()

            if cmd in ("exit", "quit"):
                print("Goodbye!")
                break
            if cmd == "help":
                print("\nCommands:")
                print("  accounts              - List E*TRADE accounts")
                print("  balance [id]          - E*TRADE balance")
                print("  quote <symbol>        - Market quote")
                print("  place-etrade <sym> <action> <qty> [id] [MKT|LIMIT] [limit_price]")
                print("  place-ibkr <sym> <action> <qty> [MKT|LMT] [limit_price]  (paper)")
                print("  place-dual <sym> <action> <qty> [id] [MKT|LIMIT] [limit_price]  (live+paper)")
                print("  orders-etrade [id] [status]")
                print("  orders-ibkr           - IBKR open orders")
                print("  order-etrade <order_id> [id]")
                print("  cancel-etrade <order_id> [id]")
                print("  cancel-ibkr <order_id>")
                print("  ibkr-history           - Account summary and executions (current session)")
                print("  ibkr-executions [--time YYYYMMDD] [--symbol X] [--side BUY|SELL] - Historical executions")
                print("  ibkr-trades           - All trades: executed, failed (cancelled), open")
                print("  ibkr-summary [--time YYYYMMDD] [--symbol X] - Open orders + session trades + executions")
                print("  iron-condor [summary|ibkr|etrade|tradier|both] [gtc] [lmt] [account] - SPX (Tradier supports SPX paper)")
                continue

            if cmd == "accounts":
                cmd_accounts(tools)
            elif cmd == "balance":
                cmd_balance(tools, parts[1] if len(parts) > 1 else None)
            elif cmd == "quote":
                if len(parts) < 2:
                    print("Usage: quote <symbol>")
                else:
                    cmd_quote(tools, parts[1])
            elif cmd == "place-etrade":
                if len(parts) < 4:
                    print("Usage: place-etrade <symbol> <action> <quantity> [account_id] [MKT|LIMIT] [limit_price]")
                else:
                    sym, act, qty = parts[1], parts[2], int(parts[3])
                    acc = parts[4] if len(parts) > 4 and len(parts[4]) > 20 else None
                    pt = parts[5] if len(parts) > 5 else (parts[4] if acc and len(parts) > 4 else "MARKET")
                    lp = float(parts[6]) if len(parts) > 6 and pt == "LIMIT" else (float(parts[5]) if not acc and len(parts) > 5 and pt == "LIMIT" else None)
                    cmd_place_etrade(tools, sym, act, qty, acc, pt, lp, email_to=get_notify_email())
            elif cmd == "place-ibkr":
                if len(parts) < 4:
                    print("Usage: place-ibkr <symbol> <action> <quantity> [MKT|LMT] [limit_price]")
                else:
                    od = {"symbol": parts[1], "action": parts[2], "quantity": int(parts[3]),
                          "order_type": parts[4] if len(parts) > 4 else "MKT",
                          "sec_type": "STK"}
                    if od["order_type"] == "LMT" and len(parts) > 5:
                        od["limit_price"] = float(parts[5])
                    cmd_place_ibkr(tools, od, email_to=get_notify_email())
            elif cmd == "place-dual":
                if len(parts) < 4:
                    print("Usage: place-dual <symbol> <action> <quantity> [account_id] [MKT|LIMIT] [limit_price]")
                else:
                    sym, act, qty = parts[1], parts[2], int(parts[3])
                    acc = parts[4] if len(parts) > 4 and len(parts[4]) > 20 else None
                    pt = parts[5] if len(parts) > 5 else (parts[4] if acc and len(parts) > 4 else "MARKET")
                    lp = float(parts[6]) if len(parts) > 6 and pt == "LIMIT" else (float(parts[5]) if not acc and len(parts) > 5 and pt == "LIMIT" else None)
                    cmd_place_dual(tools, sym, act, qty, acc, pt, lp, email_to=get_notify_email())
            elif cmd == "orders-etrade":
                acc = parts[1] if len(parts) > 1 and len(parts[1]) > 20 else None
                status = parts[2] if len(parts) > 2 else (parts[1] if not acc and len(parts) > 1 else "OPEN")
                cmd_orders_etrade(tools, status, acc)
            elif cmd == "orders-ibkr":
                cmd_orders_ibkr(tools)
            elif cmd == "order-etrade":
                if len(parts) < 2:
                    print("Usage: order-etrade <order_id> [account_id]")
                else:
                    cmd_order_etrade(tools, parts[1], parts[2] if len(parts) > 2 else None)
            elif cmd == "cancel-etrade":
                if len(parts) < 2:
                    print("Usage: cancel-etrade <order_id> [account_id]")
                else:
                    cmd_cancel_etrade(tools, parts[1], parts[2] if len(parts) > 2 else None)
            elif cmd == "cancel-ibkr":
                if len(parts) < 2:
                    print("Usage: cancel-ibkr <order_id>")
                else:
                    cmd_cancel_ibkr(tools, int(parts[1]))
            elif cmd == "ibkr-history":
                cmd_ibkr_history(tools)
            elif cmd == "ibkr-executions":
                # Parse optional args: ibkr-executions [--time 20260201] [--symbol BE] [--side BUY]
                tf = None
                sym = None
                sid = None
                i = 1
                while i < len(parts):
                    if parts[i] == "--time" and i + 1 < len(parts):
                        tf = parts[i + 1] + " 00:00:00"
                        i += 2
                    elif parts[i] == "--symbol" and i + 1 < len(parts):
                        sym = parts[i + 1]
                        i += 2
                    elif parts[i] == "--side" and i + 1 < len(parts):
                        sid = parts[i + 1]
                        i += 2
                    else:
                        i += 1
                cmd_ibkr_executions(tools, time_filter=tf, symbol=sym, side=sid)
            elif cmd == "ibkr-trades":
                cmd_ibkr_trades(tools)
            elif cmd == "ibkr-summary":
                tf = None
                sym = None
                i = 1
                while i < len(parts):
                    if parts[i] == "--time" and i + 1 < len(parts):
                        tf = parts[i + 1]
                        i += 2
                    elif parts[i] == "--symbol" and i + 1 < len(parts):
                        sym = parts[i + 1]
                        i += 2
                    else:
                        i += 1
                cmd_ibkr_summary(tools, time_filter=tf, symbol=sym)
            elif cmd == "iron-condor":
                mode = parts[1].lower() if len(parts) > 1 else "summary"
                order_term = "GOOD_FOR_DAY"
                order_type = "MKT"
                acc = None
                i = 2
                while i < len(parts):
                    if parts[i].lower() == "gtc":
                        order_term = "GOOD_UNTIL_CANCEL"
                    elif parts[i].lower() in ("lmt", "limit"):
                        order_type = "LMT"
                    elif len(parts[i]) > 20:
                        acc = parts[i]
                    i += 1
                cmd_iron_condor(
                    summary_only=(mode == "summary"),
                    place_ibkr=(mode in ("ibkr", "both")),
                    place_etrade=(mode in ("etrade", "both")),
                    place_alpaca=(mode == "alpaca"),
                    place_tradier=(mode in ("tradier", "both")),
                    account_id_key=acc,
                    tools=tools,
                    order_term=order_term,
                    order_type=order_type,
                )
            else:
                print(f"Unknown command: {cmd}. Type 'help' for commands.")
        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"Error: {e}")
            import traceback
            traceback.print_exc()


def main():
    parser = argparse.ArgumentParser(
        description="Multi-Platform CLI: E*TRADE, IBKR, Alpaca, Tradier",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python dual_trade_cli.py                    # Interactive mode
  python dual_trade_cli.py accounts
  python dual_trade_cli.py place-dual --symbol AAPL --action BUY --quantity 1
  python dual_trade_cli.py place-ibkr --symbol AAPL --action BUY --quantity 1
  python dual_trade_cli.py place-alpaca --symbol AAPL --action BUY --quantity 1
  python dual_trade_cli.py place-tradier --symbol AAPL --action BUY --quantity 1
  python dual_trade_cli.py place-multi --platform ibkr,alpaca,tradier --symbol BE --action BUY --quantity 1
  python dual_trade_cli.py iron-condor --place-tradier --order-type LMT
  python dual_trade_cli.py ibkr-executions --time 20260201
        """
    )
    sub = parser.add_subparsers(dest="command", help="Command")

    sub.add_parser("accounts", help="List E*TRADE accounts")
    p = sub.add_parser("balance", help="E*TRADE balance")
    p.add_argument("--account-id", help="Account ID key")
    p = sub.add_parser("quote", help="Market quote")
    p.add_argument("symbol", help="Symbol")

    p = sub.add_parser("place-etrade", help="Place E*TRADE order (live)")
    p.add_argument("--account-id", help="Account ID key")
    p.add_argument("--symbol", required=True)
    p.add_argument("--action", required=True, choices=["BUY", "SELL", "BUY_TO_COVER", "SELL_SHORT"])
    p.add_argument("--quantity", type=int, required=True)
    p.add_argument("--price-type", default="MARKET", choices=["MARKET", "LIMIT"])
    p.add_argument("--limit-price", type=float)
    p.add_argument("--order-term", default="GOOD_FOR_DAY", choices=["GOOD_FOR_DAY", "GOOD_UNTIL_CANCEL", "IMMEDIATE_OR_CANCEL", "FILL_OR_KILL"])
    p.add_argument("--email", help="Send confirmation to this email (or use NOTIFY_EMAIL in config)")

    p = sub.add_parser("place-ibkr", help="Place IBKR order (paper)")
    p.add_argument("--symbol", required=True)
    p.add_argument("--action", required=True, choices=["BUY", "SELL"])
    p.add_argument("--quantity", type=int, required=True)
    p.add_argument("--order-type", default="MKT", choices=["MKT", "LMT"])
    p.add_argument("--limit-price", type=float)
    p.add_argument("--order-term", default="GOOD_FOR_DAY", choices=["GOOD_FOR_DAY", "GOOD_UNTIL_CANCEL", "IMMEDIATE_OR_CANCEL", "FILL_OR_KILL"])
    p.add_argument("--sec-type", default="STK", choices=["STK", "OPT"])
    p.add_argument("--expiry", help="Option expiry YYYYMMDD")
    p.add_argument("--strike", type=float, help="Option strike")
    p.add_argument("--right", choices=["C", "P"], help="Call or Put")
    p.add_argument("--email", help="Send confirmation to this email (or use NOTIFY_EMAIL in config)")

    p = sub.add_parser("place-dual", help="Place on E*TRADE (live) + IBKR (paper)")
    p.add_argument("--account-id", help="Account ID key")
    p.add_argument("--symbol", required=True)
    p.add_argument("--action", required=True, choices=["BUY", "SELL", "BUY_TO_COVER", "SELL_SHORT"])
    p.add_argument("--quantity", type=int, required=True)
    p.add_argument("--price-type", default="MARKET", choices=["MARKET", "LIMIT"])
    p.add_argument("--limit-price", type=float)
    p.add_argument("--order-term", default="GOOD_FOR_DAY", choices=["GOOD_FOR_DAY", "GOOD_UNTIL_CANCEL", "IMMEDIATE_OR_CANCEL", "FILL_OR_KILL"])
    p.add_argument("--email", help="Send confirmation to this email (or use NOTIFY_EMAIL in config)")

    p = sub.add_parser("place-alpaca", help="Place order on Alpaca (paper or live)")
    p.add_argument("--symbol", required=True)
    p.add_argument("--action", required=True, choices=["BUY", "SELL"])
    p.add_argument("--quantity", type=int, required=True)
    p.add_argument("--order-type", default="MKT", choices=["MKT", "LMT"])
    p.add_argument("--limit-price", type=float)
    p.add_argument("--order-term", default="GOOD_FOR_DAY", choices=["GOOD_FOR_DAY", "GOOD_UNTIL_CANCEL"])
    p.add_argument("--email", help="Send confirmation to this email")

    p = sub.add_parser("place-tradier", help="Place order on Tradier (sandbox or live)")
    p.add_argument("--symbol", required=True)
    p.add_argument("--action", required=True, choices=["BUY", "SELL"])
    p.add_argument("--quantity", type=int, required=True)
    p.add_argument("--order-type", default="MKT", choices=["MKT", "LMT"])
    p.add_argument("--limit-price", type=float)
    p.add_argument("--order-term", default="GOOD_FOR_DAY", choices=["GOOD_FOR_DAY", "GOOD_UNTIL_CANCEL"])
    p.add_argument("--email", help="Send confirmation to this email")

    p = sub.add_parser("place-multi", help="Place on multiple platforms (--platform ibkr,alpaca,tradier)")
    p.add_argument("--platform", required=True, help="Comma-separated: ibkr,etrade,alpaca,tradier")
    p.add_argument("--account-id", help="Account ID key (required for etrade)")
    p.add_argument("--symbol", required=True)
    p.add_argument("--action", required=True, choices=["BUY", "SELL"])
    p.add_argument("--quantity", type=int, required=True)
    p.add_argument("--price-type", default="MARKET", choices=["MARKET", "LIMIT"])
    p.add_argument("--limit-price", type=float)
    p.add_argument("--order-term", default="GOOD_FOR_DAY", choices=["GOOD_FOR_DAY", "GOOD_UNTIL_CANCEL"])
    p.add_argument("--email", help="Send confirmation to this email")

    p = sub.add_parser("orders-etrade", help="E*TRADE orders")
    p.add_argument("--account-id", help="Account ID key")
    p.add_argument("--status", default="OPEN", choices=["OPEN", "EXECUTED", "CANCELLED", "REJECTED", "EXPIRED", "INDIVIDUAL_FILLS"])
    p = sub.add_parser("orders-ibkr", help="IBKR open orders (paper)")
    p = sub.add_parser("order-etrade", help="E*TRADE order details")
    p.add_argument("--account-id", help="Account ID key")
    p.add_argument("--order-id", required=True)
    p = sub.add_parser("cancel-etrade", help="Cancel E*TRADE order")
    p.add_argument("--account-id", help="Account ID key")
    p.add_argument("--order-id", required=True)
    p = sub.add_parser("cancel-ibkr", help="Cancel IBKR order (paper)")
    p.add_argument("--order-id", type=int, required=True)
    sub.add_parser("ibkr-history", help="IBKR account summary and executions (current session)")
    sub.add_parser("ibkr-trades", help="All IBKR trades: executed, failed, open")
    p = sub.add_parser("ibkr-summary", help="Combined: open orders + session trades + historical executions")
    p.add_argument("--time", help="From date for executions: YYYYMMDD (e.g. 20260225)")
    p.add_argument("--symbol", help="Filter executions by symbol (e.g. SPX)")
    p = sub.add_parser("ibkr-executions", help="IBKR historical executions (full history)")
    p.add_argument("--time", help="From date: YYYYMMDD (e.g. 20260201)")
    p.add_argument("--symbol", help="Filter by symbol (e.g. BE)")
    p.add_argument("--side", choices=["BUY", "SELL"], help="Filter by side")
    p.add_argument("--account", help="Filter by account code")
    p = sub.add_parser("iron-condor", help="SPX Iron Condor: summarize and place on IBKR, E*TRADE, or Tradier")
    p.add_argument("--summary", action="store_true", help="Print summary only")
    p.add_argument("--place-ibkr", action="store_true", help="Place on IBKR paper")
    p.add_argument("--place-etrade", action="store_true", help="Place on E*TRADE live")
    p.add_argument("--place-alpaca", action="store_true", help="Place on Alpaca (SPX not supported; will error)")
    p.add_argument("--place-tradier", action="store_true", help="Place on Tradier (sandbox or live)")
    p.add_argument("--data-source", choices=["etrade", "ibkr"], default="etrade",
                   help="Market data source: etrade (no IBKR) or ibkr")
    p.add_argument("--order-type", default="MKT", choices=["MKT", "LMT"],
                    help="IBKR order type: MKT (market, default) or LMT (limit)")
    p.add_argument("--order-term", default="GOOD_FOR_DAY", choices=["GOOD_FOR_DAY", "GOOD_UNTIL_CANCEL"],
                    help="Time in force: GOOD_FOR_DAY (default) or GOOD_UNTIL_CANCEL (GTC)")
    p.add_argument("--account", help="E*TRADE account ID key (required for --place-etrade)")

    args = parser.parse_args()

    if not args.command:
        interactive_mode()
        return

    tools = MultiBrokerTools()
    try:
        if args.command == "accounts":
            cmd_accounts(tools)
        elif args.command == "balance":
            cmd_balance(tools, getattr(args, "account_id", None))
        elif args.command == "quote":
            cmd_quote(tools, args.symbol)
        elif args.command == "place-etrade":
            if getattr(args, "price_type", None) == "LIMIT" and not getattr(args, "limit_price", None):
                print("Error: --limit-price required when --price-type is LIMIT")
                sys.exit(1)
            email_to = getattr(args, "email", None) or get_notify_email()
            cmd_place_etrade(tools, args.symbol, args.action, args.quantity,
                            getattr(args, "account_id", None),
                            getattr(args, "price_type", "MARKET"),
                            getattr(args, "limit_price", None),
                            getattr(args, "order_term", "GOOD_FOR_DAY"),
                            email_to=email_to)
        elif args.command == "place-ibkr":
            od = {"symbol": args.symbol, "action": args.action, "quantity": args.quantity,
                  "order_type": getattr(args, "order_type", "MKT"),
                  "order_term": getattr(args, "order_term", "GOOD_FOR_DAY"),
                  "sec_type": getattr(args, "sec_type", "STK")}
            if od["sec_type"] == "OPT":
                od["expiry"] = getattr(args, "expiry", None)
                od["strike"] = getattr(args, "strike", None)
                od["right"] = getattr(args, "right", None)
            if od["order_type"] == "LMT":
                od["limit_price"] = getattr(args, "limit_price", None)
            email_to = getattr(args, "email", None) or get_notify_email()
            cmd_place_ibkr(tools, od, email_to=email_to)
        elif args.command == "place-dual":
            if getattr(args, "price_type", None) == "LIMIT" and not getattr(args, "limit_price", None):
                print("Error: --limit-price required when --price-type is LIMIT")
                sys.exit(1)
            email_to = getattr(args, "email", None) or get_notify_email()
            cmd_place_dual(tools, args.symbol, args.action, args.quantity,
                          getattr(args, "account_id", None),
                          getattr(args, "price_type", "MARKET"),
                          getattr(args, "limit_price", None),
                          getattr(args, "order_term", "GOOD_FOR_DAY"),
                          email_to=email_to)
        elif args.command == "place-alpaca":
            od = {"symbol": args.symbol, "action": args.action, "quantity": args.quantity,
                  "order_type": getattr(args, "order_type", "MKT"),
                  "order_term": getattr(args, "order_term", "GOOD_FOR_DAY")}
            if od["order_type"] == "LMT":
                od["limit_price"] = getattr(args, "limit_price", None)
            email_to = getattr(args, "email", None) or get_notify_email()
            cmd_place_alpaca(tools, od, email_to=email_to)
        elif args.command == "place-tradier":
            od = {"symbol": args.symbol, "action": args.action, "quantity": args.quantity,
                  "order_type": getattr(args, "order_type", "MKT"),
                  "order_term": getattr(args, "order_term", "GOOD_FOR_DAY")}
            if od["order_type"] == "LMT":
                od["limit_price"] = getattr(args, "limit_price", None)
            email_to = getattr(args, "email", None) or get_notify_email()
            cmd_place_tradier(tools, od, email_to=email_to)
        elif args.command == "place-multi":
            if getattr(args, "price_type", None) == "LIMIT" and not getattr(args, "limit_price", None):
                print("Error: --limit-price required when --price-type is LIMIT")
                sys.exit(1)
            platforms = [p.strip() for p in args.platform.split(",") if p.strip()]
            email_to = getattr(args, "email", None) or get_notify_email()
            cmd_place_multi(tools, args.symbol, args.action, args.quantity,
                           platforms=platforms,
                           account_id_key=getattr(args, "account_id", None),
                           price_type=getattr(args, "price_type", "MARKET"),
                           limit_price=getattr(args, "limit_price", None),
                           order_term=getattr(args, "order_term", "GOOD_FOR_DAY"),
                           email_to=email_to)
        elif args.command == "orders-etrade":
            cmd_orders_etrade(tools, getattr(args, "status", "OPEN"),
                             getattr(args, "account_id", None))
        elif args.command == "orders-ibkr":
            cmd_orders_ibkr(tools)
        elif args.command == "order-etrade":
            cmd_order_etrade(tools, args.order_id, getattr(args, "account_id", None))
        elif args.command == "cancel-etrade":
            cmd_cancel_etrade(tools, args.order_id, getattr(args, "account_id", None))
        elif args.command == "cancel-ibkr":
            cmd_cancel_ibkr(tools, args.order_id)
        elif args.command == "ibkr-history":
            cmd_ibkr_history(tools)
        elif args.command == "ibkr-trades":
            cmd_ibkr_trades(tools)
        elif args.command == "ibkr-summary":
            cmd_ibkr_summary(tools,
                             time_filter=getattr(args, "time", None),
                             symbol=getattr(args, "symbol", None))
        elif args.command == "ibkr-executions":
            tf = None
            if getattr(args, "time", None):
                tf = args.time + " 00:00:00"
            cmd_ibkr_executions(tools,
                                time_filter=tf,
                                symbol=getattr(args, "symbol", None),
                                side=getattr(args, "side", None),
                                account=getattr(args, "account", None))
        elif args.command == "iron-condor":
            cmd_iron_condor(
                summary_only=args.summary or (not args.place_ibkr and not args.place_etrade
                                              and not getattr(args, "place_alpaca", False)
                                              and not getattr(args, "place_tradier", False)),
                place_ibkr=args.place_ibkr,
                place_etrade=args.place_etrade,
                place_alpaca=getattr(args, "place_alpaca", False),
                place_tradier=getattr(args, "place_tradier", False),
                account_id_key=getattr(args, "account", None),
                tools=tools,
                order_term=getattr(args, "order_term", "GOOD_FOR_DAY"),
                order_type=getattr(args, "order_type", "MKT"),
                data_source=getattr(args, "data_source", "etrade"),
            )
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

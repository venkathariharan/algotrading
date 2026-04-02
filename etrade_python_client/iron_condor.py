#!/usr/bin/env python
"""
SPX Iron Condor: Summarize, print, and place orders on IBKR (paper) and E*TRADE (live).

Legs: Put Sell 15d 1DTE, Put Buy 0d 2DTE, Call Sell 15d 1DTE, Call Buy 0d 2DTE
"""
import sys
import os
import logging
import configparser
from contextlib import redirect_stderr, redirect_stdout

# Suppress ib_insync verbose output (connection, API, ticker messages)
for _log in ("ib_insync", "ib_insync.ib", "ib_insync.wrapper", "ib_insync.client"):
    logging.getLogger(_log).setLevel(logging.CRITICAL)
    logging.getLogger(_log).disabled = True

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _etrade_option_symbol(symbol: str, expiry: str, right: str, strike: float) -> str:
    """E*TRADE option symbol: SYMBOL--YYMMDDCSSSSSSSS (21 chars)."""
    sym = symbol.strip().upper() + ("-" * (6 - len(symbol.strip())))
    # expiry: YYYYMMDD -> YYMMDD
    yy = str(expiry)[2:4]
    mm = str(expiry)[4:6]
    dd = str(expiry)[6:8]
    ed = yy + mm + dd
    sp = "%08d" % int(float(strike) * 1000)
    return sym + ed + right.upper()[0] + sp


def _occ_option_symbol(symbol: str, expiry: str, right: str, strike: float) -> str:
    """OCC option symbol for Alpaca/Tradier: ROOT(6) + YYMMDD + C/P + strike(8)."""
    root = symbol.strip().upper().ljust(6)[:6].replace(" ", "")
    yy = str(expiry)[2:4]
    mm = str(expiry)[4:6]
    dd = str(expiry)[6:8]
    strike_str = "%08d" % int(float(strike) * 1000)
    return f"{root}{yy}{mm}{dd}{right.upper()[0]}{strike_str}"


def _build_legs_from_etrade() -> Tuple[Optional[float], Optional[List[Dict]], Optional[str]]:
    """
    Use E*TRADE API for market data to build iron condor legs by delta.
    Returns (spx_price, legs, error_msg). No IBKR required.
    """
    try:
        from mcp_server.etrade_client import EtradeClient
    except ImportError:
        return None, None, "mcp_server.etrade_client not found"

    etrade = EtradeClient()
    symbol = "SPX"
    spx_price = None
    for try_sym in ("SPX", "$SPX", ".SPX"):
        quote = etrade.get_quote(try_sym)
        if not quote or "Error" in str(quote):
            continue
        qr = quote.get("QuoteResponse", quote) if isinstance(quote, dict) else {}
        qd = qr.get("QuoteData", [])
        if isinstance(qd, dict):
            qd = [qd]
        for item in qd:
            if not isinstance(item, dict):
                continue
            all_data = item.get("All", item)
            if isinstance(all_data, dict):
                v = all_data.get("lastTrade", all_data.get("LastTrade", all_data.get("lastPrice", all_data.get("LastPrice"))))
                if v is not None:
                    try:
                        p = float(v)
                        if p > 0:
                            spx_price = p
                            symbol = try_sym
                            break
                    except (TypeError, ValueError):
                        pass
            if spx_price:
                break
        if spx_price and spx_price > 0:
            break
    if not spx_price or spx_price <= 0:
        exp_resp = etrade.get_option_expire_dates("SPX", "ALL")
        if exp_resp:
            exp_dates_raw = exp_resp.get("OptionExpireDateResponse", {}).get("ExpirationDate", [])
            if isinstance(exp_dates_raw, dict):
                exp_dates_raw = [exp_dates_raw]
            if exp_dates_raw:
                e = exp_dates_raw[0]
                y, m, d = int(e.get("year", 2025)), int(e.get("month", 3)), int(e.get("day", 5))
                chain = etrade.get_option_chains("SPX", y, m, d, strike_price_near=6800, no_of_strikes=5)
                if chain:
                    resp = chain.get("OptionChainResponse", chain)
                    near = resp.get("nearPrice", resp.get("NearPrice"))
                    if near is not None:
                        spx_price = float(near)
                        symbol = "SPX"
    if not spx_price or spx_price <= 0:
        return None, None, (
            "Could not get SPX quote from E*TRADE. "
            "Re-authenticate: python etrade_python_client.py (token may be expired)"
        )

    exp_resp = etrade.get_option_expire_dates(symbol, "ALL")
    if not exp_resp:
        exp_resp = etrade.get_option_expire_dates("$SPX", "ALL")
        if exp_resp:
            symbol = "$SPX"
    if not exp_resp:
        return None, None, "E*TRADE option expire dates failed"
    exp_dates_raw = exp_resp.get("OptionExpireDateResponse", {}).get("ExpirationDate", [])
    if isinstance(exp_dates_raw, dict):
        exp_dates_raw = [exp_dates_raw]
    today = datetime.now().date()
    exp_dates = []
    for e in exp_dates_raw:
        try:
            y = int(e.get("year", 0))
            m = int(e.get("month", 0))
            d = int(e.get("day", 0))
            if y and m and d:
                dt = datetime(y, m, d).date()
                if (dt - today).days >= 1:
                    exp_dates.append((f"{y:04d}{m:02d}{d:02d}", dt, y, m, d))
        except (TypeError, ValueError):
            continue
    exp_dates.sort(key=lambda x: (x[1] - today).days)
    if len(exp_dates) < 2:
        return None, None, "Could not find 1 DTE and 2 DTE expiries from E*TRADE"
    exp_1dte = exp_dates[0]
    exp_2dte = exp_dates[1]

    def _get_chain(exp_tuple):
        exp_str, dt, y, m, d = exp_tuple
        chain = etrade.get_option_chains(
            symbol, y, m, d,
            strike_price_near=spx_price,
            no_of_strikes=35,
            include_weekly=True,
        )
        if not chain:
            return None, []
        resp = chain.get("OptionChainResponse", chain)
        pairs = resp.get("OptionPair", resp.get("optionPairs", resp.get("optionPair", [])))
        if isinstance(pairs, dict):
            pairs = [pairs]
        near = resp.get("nearPrice", resp.get("NearPrice", spx_price))
        return float(near) if near else spx_price, pairs

    _, pairs_1dte = _get_chain(exp_1dte)
    _, pairs_2dte = _get_chain(exp_2dte)
    if not pairs_1dte or not pairs_2dte:
        return None, None, "E*TRADE option chain empty for SPX"

    def _parse_option(pair, is_put):
        key = "Put" if is_put else "Call"
        alt_key = "optionPut" if is_put else "optioncall"
        o = pair.get(key, pair.get(alt_key, {}))
        if isinstance(o, list):
            o = o[0] if o else {}
        if not o:
            return None
        strike = float(o.get("strikePrice", o.get("StrikePrice", 0)))
        bid = float(o.get("bid", o.get("Bid", 0)) or 0)
        ask = float(o.get("ask", o.get("Ask", 0)) or 0)
        last = float(o.get("lastPrice", o.get("LastPrice", 0)) or 0)
        greeks = o.get("optionGreek", o.get("OptionGreeks", {}))
        if isinstance(greeks, list):
            greeks = greeks[0] if greeks else {}
        delta = greeks.get("delta", greeks.get("Delta"))
        delta = float(delta) if delta is not None else None
        sym = o.get("symbol", o.get("Symbol", ""))
        osi = o.get("osiKey", o.get("OsiKey", ""))
        price = (bid + ask) / 2 if (bid and ask) else (last or 0)
        return {"strike": strike, "price": price, "delta": delta, "symbol": sym or osi, "right": "P" if is_put else "C"}

    def _collect_options(pairs, exp_str, is_put):
        opts = []
        for p in pairs:
            o = _parse_option(p, is_put)
            if o:
                o["expiry"] = exp_str
                opts.append(o)
        return opts

    puts_1dte = _collect_options(pairs_1dte, exp_1dte[0], True)
    calls_1dte = _collect_options(pairs_1dte, exp_1dte[0], False)
    puts_2dte = _collect_options(pairs_2dte, exp_2dte[0], True)
    calls_2dte = _collect_options(pairs_2dte, exp_2dte[0], False)

    puts_1dte_otm = [x for x in puts_1dte if x["strike"] < spx_price and x["delta"] is not None]
    puts_2dte_otm = [x for x in puts_2dte if x["strike"] < spx_price]
    calls_1dte_otm = [x for x in calls_1dte if x["strike"] > spx_price and x["delta"] is not None]
    calls_2dte_otm = [x for x in calls_2dte if x["strike"] > spx_price]

    put_sell_15 = min(puts_1dte_otm or puts_1dte, key=lambda x: abs((x["delta"] or 0) - (-0.15)), default=None)
    put_buy_0 = min(puts_2dte_otm or puts_2dte, key=lambda x: abs(x.get("delta") or 0), default=None)
    if not put_buy_0 and puts_2dte_otm:
        put_buy_0 = min(puts_2dte_otm, key=lambda x: x["price"] or 999)
    if not put_buy_0 and puts_2dte:
        put_buy_0 = min(puts_2dte, key=lambda x: x["strike"])

    call_sell_15 = min(calls_1dte_otm or calls_1dte, key=lambda x: abs((x["delta"] or 0) - 0.15), default=None)
    call_buy_0 = min(calls_2dte_otm or calls_2dte, key=lambda x: abs(x.get("delta") or 0), default=None)
    if not call_buy_0 and calls_2dte_otm:
        call_buy_0 = min(calls_2dte_otm, key=lambda x: x["price"] or 999)
    if not call_buy_0 and calls_2dte:
        call_buy_0 = max(calls_2dte, key=lambda x: x["strike"])

    leg_data = [
        ("Put Sell 15d 1DTE", put_sell_15, "SELL", "P", exp_1dte[0]),
        ("Put Buy 0d 2DTE", put_buy_0, "BUY", "P", exp_2dte[0]),
        ("Call Sell 15d 1DTE", call_sell_15, "SELL", "C", exp_1dte[0]),
        ("Call Buy 0d 2DTE", call_buy_0, "BUY", "C", exp_2dte[0]),
    ]

    legs = []
    for label, data, action, right, exp in leg_data:
        if not data:
            return None, None, f"Leg not found: {label}"
        p = float(data.get("price", 0) or 0)
        if action == "BUY" and p == 0 and "0d" in label:
            p = 0.05
        used_placeholder = False
        if action == "SELL" and p == 0 and "15d" in label:
            p = 1.0
            used_placeholder = True
        etrade_sym = data.get("symbol", "")
        if not etrade_sym:
            etrade_sym = _etrade_option_symbol("SPX", exp, right, data["strike"])
        legs.append({
            "label": label,
            "symbol": "SPX",
            "expiry": exp,
            "strike": int(data["strike"]),
            "right": right,
            "action": action,
            "ratio": -1 if action == "SELL" else 1,
            "price": p,
            "delta": data.get("delta"),
            "trading_class": "SPXW",
            "_placeholder": used_placeholder,
            "_etrade_symbol": etrade_sym,
        })
    return spx_price, legs, None


def _build_legs_from_ibkr() -> Tuple[Optional[float], Optional[List[Dict]], Optional[str]]:
    """
    Use IBKR/ib_insync for market data to build iron condor legs by delta.
    Returns (spx_price, legs, error_msg).
    """
    try:
        from ib_insync import IB, Index, Option
    except ImportError:
        return None, None, "ib_insync not installed. Run: pip install ib_insync"

    config = configparser.ConfigParser()
    config.read(os.path.join(os.path.dirname(__file__), "ibkr_config.ini"))
    host = config.get("DEFAULT", "HOST", fallback="127.0.0.1")
    port = int(config.get("DEFAULT", "PORT", fallback="4002"))
    client_id = int(config.get("DEFAULT", "CLIENT_ID", fallback="1"))

    ib = IB()
    with open(os.devnull, "w") as devnull:
        with redirect_stdout(devnull), redirect_stderr(devnull):
            try:
                ib.connect(host, port, clientId=client_id, timeout=30)
            except Exception as e:
                return None, None, f"IBKR connection failed: {e}"

    try:
        with open(os.devnull, "w") as devnull:
            with redirect_stdout(devnull), redirect_stderr(devnull):
                ib.reqMarketDataType(4)
                spx = Index("SPX", "CBOE")
                ib.qualifyContracts(spx)
                [ticker] = ib.reqTickers(spx)
                spx_price = ticker.marketPrice()

                chains = ib.reqSecDefOptParams(spx.symbol, "", spx.secType, spx.conId)
                chain = next((c for c in chains if c.tradingClass == "SPXW"), None)
                if not chain:
                    chain = next((c for c in chains if c.tradingClass == "SPX"), None)
                if not chain:
                    return None, None, "No SPX/SPXW option chain found"

                today = datetime.now().date()
                exp_dates = []
                for e in sorted(chain.expirations):
                    try:
                        d = datetime.strptime(str(e), "%Y%m%d").date()
                        exp_dates.append((e, d))
                    except Exception:
                        continue

                dte1 = min((x for x in exp_dates if (x[1] - today).days >= 1),
                           key=lambda x: (x[1] - today).days, default=None)
                dte2 = min((x for x in exp_dates if (x[1] - today).days >= 2),
                           key=lambda x: (x[1] - today).days, default=None)
                if not dte1 or not dte2:
                    return None, None, "Could not find 1 DTE and 2 DTE expiries"

                exp_1dte, exp_2dte = str(dte1[0]), str(dte2[0])
                lo = int(spx_price * 0.80 / 25) * 25
                hi = int(spx_price * 1.25 / 25) * 25
                strikes = sorted(set(s for s in chain.strikes if lo <= s <= hi))
                if len(strikes) > 40:
                    strikes = strikes[:: max(1, len(strikes) // 30)]

                contracts_1dte = []
                contracts_2dte = []
                for strike in strikes:
                    contracts_1dte.append(Option("SPX", exp_1dte, strike, "P", "SMART", tradingClass=chain.tradingClass))
                    contracts_1dte.append(Option("SPX", exp_1dte, strike, "C", "SMART", tradingClass=chain.tradingClass))
                    contracts_2dte.append(Option("SPX", exp_2dte, strike, "P", "SMART", tradingClass=chain.tradingClass))
                    contracts_2dte.append(Option("SPX", exp_2dte, strike, "C", "SMART", tradingClass=chain.tradingClass))

                contracts_1dte = ib.qualifyContracts(*contracts_1dte)
                contracts_2dte = ib.qualifyContracts(*contracts_2dte)
                tickers_1dte = ib.reqTickers(*contracts_1dte)
                tickers_2dte = ib.reqTickers(*contracts_2dte)

                def get_delta(t):
                    g = t.modelGreeks or t.lastGreeks or t.bidGreeks or t.askGreeks
                    return getattr(g, "delta", None) if g else None

                def get_price(t):
                    """Get option price: prefer mid, else ask/bid when one is 0 (common for far OTM)."""
                    if t.marketPrice():
                        return t.marketPrice()
                    bid = getattr(t, "bid", None) or 0
                    ask = getattr(t, "ask", None) or 0
                    last = getattr(t, "last", None) or 0
                    if bid and ask:
                        return (float(bid) + float(ask)) / 2
                    # When bid/ask are 0 (far OTM, after hours), use ask or bid or last
                    return float(ask or bid or last or 0)

                def _is_put(c): return str(getattr(c, "right", "") or "").upper() in ("P", "PUT")
                def _is_call(c): return str(getattr(c, "right", "") or "").upper() in ("C", "CALL")
                puts_1dte = [(t, get_delta(t), get_price(t)) for t in tickers_1dte if _is_put(t.contract)]
                calls_1dte = [(t, get_delta(t), get_price(t)) for t in tickers_1dte if _is_call(t.contract)]
                if not calls_1dte and tickers_1dte:
                    calls_1dte = [(t, get_delta(t), get_price(t)) for t in tickers_1dte if not _is_put(t.contract)]
                puts_2dte = [(t, get_delta(t), get_price(t)) for t in tickers_2dte if _is_put(t.contract)]
                calls_2dte = [(t, get_delta(t), get_price(t)) for t in tickers_2dte if _is_call(t.contract)]
                if not calls_2dte and tickers_2dte:
                    calls_2dte = [(t, get_delta(t), get_price(t)) for t in tickers_2dte if not _is_put(t.contract)]

                puts_1dte_otm = [x for x in puts_1dte if x[1] is not None and getattr(x[0].contract, "strike", 0) < spx_price]
                puts_2dte_otm = [x for x in puts_2dte if x[1] is not None and getattr(x[0].contract, "strike", 0) < spx_price]
                calls_1dte_otm = [x for x in calls_1dte if x[1] is not None and getattr(x[0].contract, "strike", 0) > spx_price]
                calls_2dte_otm = [x for x in calls_2dte if x[1] is not None and getattr(x[0].contract, "strike", 0) > spx_price]

                # Use only items with valid delta (fallback lists may have None deltas from failed tickers)
                puts_1dte_valid = [x for x in puts_1dte if x[1] is not None]
                puts_2dte_valid = [x for x in puts_2dte if x[1] is not None]
                calls_1dte_valid = [x for x in calls_1dte if x[1] is not None]
                calls_2dte_valid = [x for x in calls_2dte if x[1] is not None]

                # Fallback when delta unavailable: use price (cheapest = furthest OTM for 0d legs)
                def _ok_price(p):
                    if p is None:
                        return False
                    try:
                        v = float(p)
                        return v >= 0 or (v != v)  # allow nan (no data)
                    except (TypeError, ValueError):
                        return False

                puts_2dte_otm_any = [x for x in puts_2dte if getattr(x[0].contract, "strike", 0) < spx_price and _ok_price(x[2])]
                calls_2dte_otm_any = [x for x in calls_2dte if getattr(x[0].contract, "strike", 0) > spx_price and _ok_price(x[2])]
                # Fallback when no price: use furthest OTM by strike (highest strike for calls)
                calls_2dte_otm_strike = [x for x in calls_2dte if getattr(x[0].contract, "strike", 0) > spx_price]
                puts_2dte_otm_strike = [x for x in puts_2dte if getattr(x[0].contract, "strike", 0) < spx_price]

                put_sell_15 = min(puts_1dte_otm or puts_1dte_valid, key=lambda x: abs(x[1] - (-0.15)), default=None)
                put_buy_0 = min(puts_2dte_otm or puts_2dte_valid, key=lambda x: abs(x[1]), default=None)
                if put_buy_0 is None and puts_2dte_otm_any:
                    put_buy_0 = min(puts_2dte_otm_any, key=lambda x: x[2] or 999999)  # cheapest OTM put
                if put_buy_0 is None and puts_2dte_otm_strike:
                    put_buy_0 = min(puts_2dte_otm_strike, key=lambda x: getattr(x[0].contract, "strike", 0))  # lowest strike = furthest OTM put

                call_sell_15 = min(calls_1dte_otm or calls_1dte_valid, key=lambda x: abs(x[1] - 0.15), default=None)
                call_buy_0 = min(calls_2dte_otm or calls_2dte_valid, key=lambda x: abs(x[1]), default=None)
                if call_buy_0 is None and calls_2dte_otm_any:
                    call_buy_0 = min(calls_2dte_otm_any, key=lambda x: x[2] or 999999)  # cheapest OTM call
                if call_buy_0 is None and calls_2dte_otm_strike:
                    call_buy_0 = max(calls_2dte_otm_strike, key=lambda x: getattr(x[0].contract, "strike", 0))  # highest strike = furthest OTM call
                if call_buy_0 is None and calls_2dte:
                    # Use any 2DTE call when no OTM (e.g. limited strike range)
                    call_buy_0 = max(calls_2dte, key=lambda x: getattr(x[0].contract, "strike", 0))
                if call_buy_0 is None and calls_2dte:
                    # Last resort: use any 2DTE call with highest strike (furthest OTM)
                    call_buy_0 = max(calls_2dte, key=lambda x: getattr(x[0].contract, "strike", 0))
                if call_buy_0 is None and calls_1dte:
                    # No 2DTE calls: fallback to 1DTE OTM call with smallest delta (furthest OTM)
                    call_buy_0 = min(
                        [x for x in calls_1dte if getattr(x[0].contract, "strike", 0) > spx_price] or calls_1dte,
                        key=lambda x: (abs(x[1]) if x[1] is not None else 999, -(getattr(x[0].contract, "strike", 0))),
                        default=None,
                    )
                    if call_buy_0 is not None:
                        exp_2dte = exp_1dte  # Use 1DTE expiry for this leg

                if call_buy_0 is None and contracts_2dte:
                    # Build leg from qualified contracts when no ticker data
                    call_contracts = [c for c in contracts_2dte if not _is_put(c)]
                    if call_contracts:
                        furthest = max(call_contracts, key=lambda c: getattr(c, "strike", 0))
                        class _FakeTicker:
                            def __init__(self, c): self.contract = c
                        call_buy_0 = (_FakeTicker(furthest), None, 0.05)

                if call_buy_0 is None and strikes:
                    # Use strikes we built contracts from (known to exist for our expiries)
                    otm_strikes = [s for s in strikes if s > spx_price]
                    max_strike = max(otm_strikes) if otm_strikes else max(strikes)
                    call_opt = Option("SPX", exp_2dte, max_strike, "C", "SMART", tradingClass=chain.tradingClass)
                    class _FakeTicker:
                        def __init__(self, c): self.contract = c
                    call_buy_0 = (_FakeTicker(call_opt), None, 0.05)
                if call_buy_0 is None and chain.strikes:
                    # Final fallback when strikes filtered list is empty
                    otm_strikes = [s for s in chain.strikes if s > spx_price]
                    max_strike = max(otm_strikes) if otm_strikes else max(chain.strikes)
                    call_opt = Option("SPX", exp_2dte, max_strike, "C", "SMART", tradingClass=chain.tradingClass)
                    class _FakeTicker:
                        def __init__(self, c): self.contract = c
                    call_buy_0 = (_FakeTicker(call_opt), None, 0.05)

                leg_data = [
                    ("Put Sell 15d 1DTE", put_sell_15, "SELL", "P", exp_1dte),
                    ("Put Buy 0d 2DTE", put_buy_0, "BUY", "P", exp_2dte),
                    ("Call Sell 15d 1DTE", call_sell_15, "SELL", "C", exp_1dte),
                    ("Call Buy 0d 2DTE", call_buy_0, "BUY", "C", exp_2dte),
                ]

                legs = []
                trading_class = getattr(chain, "tradingClass", "SPXW") or "SPXW"
                for label, data, action, right, exp in leg_data:
                    if not data:
                        diag = f" (tickers_2dte={len(tickers_2dte)}, calls_2dte={len(calls_2dte)}, calls_1dte={len(calls_1dte)}, contracts_2dte={len(contracts_2dte)})"
                        return None, None, f"Leg not found: {label}{diag}"
                    t, delta, price = data
                    c = t.contract
                    p = float(price) if price and str(price) != "nan" else 0
                    # Far OTM buy legs often show 0 when market closed/illiquid; use min 0.05 for display
                    if action == "BUY" and p == 0 and ("0d" in label or "0Δ" in label):
                        p = 0.05
                    # SELL legs (15d) showing 0 = no bid/ask (market closed). Use min 1.0 to avoid negative net.
                    used_placeholder = False
                    if action == "SELL" and p == 0 and ("15d" in label or "15Δ" in label):
                        p = 1.0  # placeholder when market data unavailable
                        used_placeholder = True
                    legs.append({
                        "label": label,
                        "symbol": "SPX",
                        "expiry": exp,
                        "strike": int(c.strike),
                        "right": right,
                        "action": action,
                        "ratio": -1 if action == "SELL" else 1,
                        "price": p,
                        "delta": delta,
                        "trading_class": trading_class,
                        "_placeholder": used_placeholder,
                    })

                return spx_price, legs, None
    finally:
        ib.disconnect()


def _format_summary_text(order_data: Dict[str, Any], show_etrade: bool = False) -> str:
    """Format order summary as plain text for console."""
    spx_price = order_data["spx_price"]
    legs = order_data["legs"]
    net_credit = order_data["net_credit"]
    warning = order_data.get("_data_warning", "")
    lines = [
        "",
        "=" * 72,
        "  SPX IRON CONDOR ORDER SUMMARY",
        "=" * 72,
        "",
        f"  SPX Price:        ${spx_price:,.2f}",
        f"  Est. Net Credit:  ${net_credit:,.2f}",
        "",
        "-" * 72,
        f"  {'#':<3} {'Leg':<22} {'Action':<6} {'Strike':>8} {'Type':<4} {'Expiry':<10} {'Delta':>8} {'Mid $':>8}",
        "-" * 72,
    ]
    for i, leg in enumerate(legs, 1):
        delta_str = f"{leg['delta']:.2%}" if leg.get("delta") is not None else "N/A"
        lines.append(f"  {i:<3} {leg['label']:<22} {leg['action']:<6} {leg['strike']:>8} {leg['right']:<4} {leg['expiry']:<10} {delta_str:>8} ${leg['price']:>6.2f}")
    if warning:
        lines.extend(["", f"  WARNING: {warning}", ""])
    if show_etrade and order_data.get("etrade_legs"):
        lines.extend([
            "",
            "-" * 72,
            "  E*TRADE FORMAT (4 separate option orders)",
            "-" * 72,
        ])
        for i, el in enumerate(order_data["etrade_legs"], 1):
            lines.append(f"  {i}. {el['action']:<10} 1x  {el['symbol']}  @ ${el['price']:.2f}")
        lines.append("")
    lines.extend(["", "=" * 72, ""])
    return "\n".join(lines)


def _format_summary_html(order_data: Dict[str, Any], show_etrade: bool = False,
                        data_src: str = "etrade", placement_results: Optional[List[Tuple[str, Any]]] = None) -> str:
    """Format order summary as HTML for email (neat table)."""
    spx_price = order_data["spx_price"]
    legs = order_data["legs"]
    net_credit = order_data["net_credit"]
    warning = order_data.get("_data_warning", "")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    rows = []
    for i, leg in enumerate(legs, 1):
        delta_str = f"{leg['delta']:.2%}" if leg.get("delta") is not None else "N/A"
        rows.append(
            f"    <tr><td>{i}</td><td>{leg['label']}</td><td>{leg['action']}</td>"
            f"<td>{leg['strike']}</td><td>{leg['right']}</td><td>{leg['expiry']}</td>"
            f"<td>{delta_str}</td><td>${leg['price']:.2f}</td></tr>"
        )
    legs_html = "\n".join(rows)
    data_src_label = "E*TRADE API" if data_src == "etrade" else "IBKR"
    placement_html = ""
    if placement_results:
        placement_html = "<h3>Placement Platform(s)</h3><table border='1' cellpadding='6' cellspacing='0' style='border-collapse:collapse'>"
        for platform, res in placement_results:
            placement_html += f"<tr><td><b>{platform}</b></td><td>"
            if isinstance(res, dict):
                if "error" in res:
                    placement_html += f"Error: {res['error']}"
                else:
                    placement_html += "<br>".join(f"{k}: {v}" for k, v in res.items())
            else:
                placement_html += str(res)
            placement_html += "</td></tr>"
        placement_html += "</table>"
    else:
        placement_html = "<p><b>Placement:</b> No placement requested (summary only)</p>"
    warn_html = f"<p style='color:#b8860b'><b>WARNING:</b> {warning}</p>" if warning else ""
    etrade_html = ""
    if show_etrade and order_data.get("etrade_legs"):
        etrade_rows = "".join(
            f"<tr><td>{i}</td><td>{el['action']}</td><td>{el['symbol']}</td><td>${el['price']:.2f}</td></tr>"
            for i, el in enumerate(order_data["etrade_legs"], 1)
        )
        etrade_html = (
            "<h3>E*TRADE Format (4 separate option orders)</h3>"
            "<table border='1' cellpadding='6' cellspacing='0' style='border-collapse:collapse'>"
            "<tr><th>#</th><th>Action</th><th>Symbol</th><th>Price</th></tr>"
            f"{etrade_rows}</table>"
        )
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>SPX Iron Condor</title></head>
<body style="font-family:Segoe UI,Arial,sans-serif;font-size:14px">
<h2>SPX Iron Condor Order Summary</h2>
<p><b>Generated:</b> {ts}</p>
<table border="1" cellpadding="8" cellspacing="0" style="border-collapse:collapse;margin-bottom:16px">
<tr><th>SPX Price</th><td>${spx_price:,.2f}</td></tr>
<tr><th>Est. Net Credit</th><td>${net_credit:,.2f}</td></tr>
</table>
<h3>Legs</h3>
<table border="1" cellpadding="8" cellspacing="0" style="border-collapse:collapse;width:100%">
<tr style="background:#e8e8e8"><th>#</th><th>Leg</th><th>Action</th><th>Strike</th><th>Type</th><th>Expiry</th><th>Delta</th><th>Mid $</th></tr>
{legs_html}
</table>
{warn_html}
<h3>Data Source</h3>
<p>Market data: <b>{data_src_label}</b></p>
{placement_html}
{etrade_html}
</body>
</html>"""


def _format_summary_markdown(order_data: Dict[str, Any]) -> str:
    """Format order summary as Markdown for export."""
    spx_price = order_data["spx_price"]
    legs = order_data["legs"]
    net_credit = order_data["net_credit"]
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# SPX Iron Condor Order Summary",
        "",
        f"**Generated:** {ts}",
        "",
        "## Overview",
        "",
        "| Field | Value |",
        "|-------|-------|",
        f"| SPX Price | ${spx_price:,.2f} |",
        f"| Est. Net Credit | ${net_credit:,.2f} |",
        "",
        "## Legs",
        "",
        "| # | Leg | Action | Strike | Type | Expiry | Delta | Mid Price |",
        "|---|-----|--------|--------|------|--------|-------|-----------|",
    ]
    for i, leg in enumerate(legs, 1):
        delta_str = f"{leg['delta']:.2%}" if leg.get("delta") is not None else "N/A"
        lines.append(f"| {i} | {leg['label']} | {leg['action']} | {leg['strike']} | {leg['right']} | {leg['expiry']} | {delta_str} | ${leg['price']:.2f} |")
    lines.extend([
        "",
        "## Order Details",
        "",
        "### IBKR (Paper)",
        "",
        f"- Symbol: SPX | Quantity: 1 | Limit: -${net_credit:.2f} (credit = negative)",
        "- Legs: 4-leg combo (BAG)",
        "",
        "### E*TRADE (Live)",
        "",
        "- 4 separate option orders (SELL_OPEN / BUY_OPEN)",
        "",
    ])
    return "\n".join(lines)


def summarize_and_print(export_path: Optional[str] = None, show_etrade: bool = False,
                        data_source: str = "ibkr") -> Optional[Dict[str, Any]]:
    """
    Build iron condor legs, print summary, and return order data for placement.
    Returns dict with spx_price, legs, net_credit, ibkr_order, etrade_legs; or None on error.
    If export_path is set, also writes a Markdown file.
    If show_etrade is True, includes E*TRADE option symbols in the output.
    data_source: "etrade" to use E*TRADE API (no IBKR), "ibkr" for IBKR (default).
    """
    if (data_source or "").lower() == "etrade":
        spx_price, legs, err = _build_legs_from_etrade()
    else:
        spx_price, legs, err = _build_legs_from_ibkr()
    if err:
        print(f"Error: {err}")
        return None

    # SELL = receive premium (+), BUY = pay premium (-)
    net_credit = sum(leg["price"] * (1 if leg["action"] == "SELL" else -1) for leg in legs)
    net_credit = round(net_credit, 2)

    order_data = {
        "spx_price": spx_price,
        "legs": legs,
        "net_credit": net_credit,
    }

    # Warn if net credit negative or placeholder prices used (market closed)
    placeholder_used = any(leg.get("_placeholder") for leg in legs)
    if net_credit < 0:
        order_data["_data_warning"] = (
            "Negative net credit — short legs had $0 (no bid/ask). "
            "Run during US market hours (9:30 AM–4:00 PM ET) for accurate prices."
        )
    elif placeholder_used:
        order_data["_data_warning"] = (
            "Some short legs had $0 (market closed) — used $1.00 placeholder. "
            "Run during US market hours for accurate prices."
        )

    # Print to console
    text = _format_summary_text(order_data, show_etrade=show_etrade)
    print(text)

    # Export to Markdown if requested
    if export_path:
        md = _format_summary_markdown(order_data)
        with open(export_path, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"Exported to: {export_path}")

    # IBKR combo: credit spreads require NEGATIVE limit price (we receive cash)
    # order_type default MKT; LMT requires limit_price
    ibkr_order = {
        "symbol": "SPX",
        "action": "BUY",
        "quantity": 1,
        "order_type": "MKT",
        "limit_price": -net_credit,
        "order_term": "GOOD_FOR_DAY",
        "legs": [
            {
                "symbol": "SPX",
                "sec_type": "OPT",
                "expiry": leg["expiry"],
                "strike": leg["strike"],
                "right": leg["right"],
                "action": leg["action"],
                "ratio": leg["ratio"],
                "trading_class": leg.get("trading_class", "SPXW"),
            }
            for leg in legs
        ],
    }

    etrade_legs = [
        {
            "symbol": leg.get("_etrade_symbol") or _etrade_option_symbol("SPX", leg["expiry"], leg["right"], leg["strike"]),
            "action": "SELL_OPEN" if leg["action"] == "SELL" else "BUY_OPEN",
            "quantity": 1,
            "price": leg["price"],
        }
        for leg in legs
    ]

    # OCC format for Alpaca/Tradier (Alpaca does not support SPX; Tradier does)
    occ_legs = [
        {
            "occ_symbol": _occ_option_symbol("SPX", leg["expiry"], leg["right"], leg["strike"]),
            "action": leg["action"],
            "ratio_qty": 1,
            "quantity": 1,
        }
        for leg in legs
    ]

    return {
        "spx_price": spx_price,
        "legs": legs,
        "net_credit": net_credit,
        "ibkr_order": ibkr_order,
        "etrade_legs": etrade_legs,
        "occ_legs": occ_legs,
    }


def place_ibkr(order_data: Dict[str, Any], order_type: str = "MKT",
               order_term: str = "GOOD_FOR_DAY") -> Dict[str, Any]:
    """Place iron condor on IBKR (paper). order_type: MKT or LMT. order_term: GOOD_FOR_DAY or GOOD_UNTIL_CANCEL."""
    from mcp_server.ibkr_client import IbkrClient
    ibkr = IbkrClient()
    od = dict(order_data["ibkr_order"])
    od["order_type"] = order_type.upper()
    od["order_term"] = order_term
    if order_type.upper() == "MKT":
        od.pop("limit_price", None)
    return ibkr.place_order(od)


def place_etrade(order_data: Dict[str, Any], account_id_key: str,
                 order_term: str = "GOOD_FOR_DAY") -> Dict[str, Any]:
    """
    Place iron condor on E*TRADE (live) as 4 separate option orders.
    E*TRADE does not support multi-leg combo; legs are placed sequentially.
    """
    from mcp_server.etrade_client import EtradeClient
    etrade = EtradeClient()
    consumer_key = etrade._get_consumer_key()
    if not consumer_key:
        return {"error": "CONSUMER_KEY not found. Check config.ini or oauth_tokens.json."}

    accounts = etrade.get_accounts()
    account = next((a for a in accounts if a.get("accountIdKey") == account_id_key), None)
    if not account:
        return {"error": f"Account {account_id_key} not found"}

    results = []
    for leg in order_data["etrade_legs"]:
        order_details = {
            "symbol": leg["symbol"],
            "order_action": leg["action"],  # SELL_OPEN or BUY_OPEN for options
            "quantity": 1,
            "price_type": "LIMIT",
            "limit_price": str(round(leg["price"], 2)),
            "order_term": order_term,
            "security_type": "OPTN",
        }
        r = etrade._place_option_order(account, order_details)
        results.append(r)
        if "error" in r:
            return {"error": r["error"], "leg_results": results}
    return {"success": True, "order_ids": [r.get("order_id") for r in results], "leg_results": results}


def place_alpaca(order_data: Dict[str, Any], order_type: str = "MKT",
                 order_term: str = "GOOD_FOR_DAY") -> Dict[str, Any]:
    """
    Place iron condor on Alpaca (paper). Alpaca does NOT support SPX index options.
    Returns error; use SPY iron condor or Tradier/IBKR for SPX.
    """
    return {
        "error": "Alpaca does not support SPX index options. Use --place-tradier or --place-ibkr for SPX. "
                 "Alpaca supports equity/ETF options (e.g. SPY) only."
    }


def place_tradier(order_data: Dict[str, Any], order_type: str = "MKT",
                  order_term: str = "GOOD_FOR_DAY") -> Dict[str, Any]:
    """Place iron condor on Tradier (sandbox or live). Tradier supports SPX."""
    from mcp_server.tradier_client import TradierClient
    import configparser
    import os
    config = configparser.ConfigParser()
    config.read(os.path.join(os.path.dirname(__file__), "config.ini"))
    sandbox = config.get("TRADIER", "SANDBOX", fallback="true").lower() == "true"
    client = TradierClient(sandbox=sandbox)
    legs = order_data.get("occ_legs", [])
    net_credit = order_data.get("net_credit", 0)
    limit_price = -net_credit if order_type.upper() == "LMT" else None
    return client.place_multileg_order(
        underlying="SPX",
        legs=legs,
        quantity=1,
        order_type="market" if order_type.upper() == "MKT" else "limit",
        limit_price=limit_price,
        duration="gtc" if order_term == "GOOD_UNTIL_CANCEL" else "day",
    )


def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="SPX Iron Condor: summarize and place on IBKR, E*TRADE, or Tradier"
    )
    parser.add_argument("--summary", action="store_true", help="Print summary only (no placement)")
    parser.add_argument("--place-ibkr", action="store_true", help="Place on IBKR paper")
    parser.add_argument("--place-etrade", action="store_true", help="Place on E*TRADE live")
    parser.add_argument("--place-alpaca", action="store_true",
                        help="Place on Alpaca (note: Alpaca does not support SPX; will error)")
    parser.add_argument("--place-tradier", action="store_true", help="Place on Tradier (sandbox or live)")
    parser.add_argument("--account", type=str, help="E*TRADE account ID key (required for --place-etrade)")
    parser.add_argument("--show-etrade", action="store_true", help="Include E*TRADE option symbols in summary")
    parser.add_argument("--data-source", choices=["etrade", "ibkr"], default="etrade",
                        help="Market data source: etrade (no IBKR) or ibkr (default: etrade)")
    parser.add_argument("--export", "-o", type=str, metavar="FILE", help="Export summary to Markdown file")
    parser.add_argument("--order-type", choices=["MKT", "LMT"], default="MKT",
                        help="IBKR order type: MKT (market, default) or LMT (limit)")
    parser.add_argument("--order-term", choices=["GOOD_FOR_DAY", "GOOD_UNTIL_CANCEL"], default="GOOD_FOR_DAY",
                        help="Time in force: GOOD_FOR_DAY (default) or GOOD_UNTIL_CANCEL (GTC)")
    parser.add_argument("--email", "-e", type=str, metavar="ADDR",
                        help="Send order summary to this email after placement")
    args = parser.parse_args()

    order_data = summarize_and_print(
        export_path=getattr(args, "export", None),
        show_etrade=getattr(args, "show_etrade", False),
        data_source=getattr(args, "data_source", "etrade"),
    )
    if not order_data:
        sys.exit(1)

    placement_results = []

    order_term = getattr(args, "order_term", "GOOD_FOR_DAY") or "GOOD_FOR_DAY"
    order_type = getattr(args, "order_type", "MKT") or "MKT"
    place_any = args.place_ibkr or args.place_etrade or args.place_alpaca or args.place_tradier
    if not (args.summary or not place_any):
        if args.place_ibkr:
            print(f"\nPlacing on IBKR (paper) - {order_type} order, {order_term}...")
            result = place_ibkr(order_data, order_type=order_type, order_term=order_term)
            print("Result:", result)
            placement_results.append(("IBKR (paper)", result))

        if args.place_etrade:
            if not args.account:
                print("Error: --account required for --place-etrade")
                sys.exit(1)
            print(f"\nPlacing on E*TRADE (live) - {order_term}...")
            result = place_etrade(order_data, args.account, order_term=order_term)
            print("Result:", result)
            placement_results.append(("E*TRADE (live)", result))

        if args.place_alpaca:
            print(f"\nPlacing on Alpaca - {order_type} order, {order_term}...")
            result = place_alpaca(order_data, order_type=order_type, order_term=order_term)
            print("Result:", result)
            placement_results.append(("Alpaca", result))

        if args.place_tradier:
            print(f"\nPlacing on Tradier - {order_type} order, {order_term}...")
            result = place_tradier(order_data, order_type=order_type, order_term=order_term)
            print("Result:", result)
            placement_results.append(("Tradier", result))

    # Send email if requested (summary is always printed above)
    email_to = getattr(args, "email", None)
    if not email_to:
        try:
            from email_utils import get_notify_email
            email_to = get_notify_email()
        except Exception:
            pass
    if email_to and order_data:
        data_src = getattr(args, "data_source", "etrade")
        show_etrade = getattr(args, "show_etrade", False)
        body = _format_summary_text(order_data, show_etrade=show_etrade)
        body += "\n\n--- DATA SOURCE ---\n"
        body += f"  Market data: {data_src.upper()} ({'E*TRADE API' if data_src == 'etrade' else 'IBKR'})\n"
        if placement_results:
            body += "\n--- PLACEMENT PLATFORM(S) ---\n"
            for platform, res in placement_results:
                body += f"\n  Platform: {platform}\n"
                if isinstance(res, dict):
                    if "error" in res:
                        body += f"    Error: {res['error']}\n"
                    else:
                        for k, v in res.items():
                            body += f"    {k}: {v}\n"
                else:
                    body += f"    {res}\n"
        else:
            body += "\n--- PLACEMENT ---\n"
            body += "  No placement requested (summary only)\n"
        subject = f"SPX Iron Condor Order - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        html_body = _format_summary_html(
            order_data, show_etrade=show_etrade, data_src=data_src, placement_results=placement_results
        )
        from email_utils import send_email
        err = send_email(email_to, subject, body, html_body=html_body)
        if err:
            print(f"\nEmail failed: {err}")
        else:
            print(f"\nSummary sent to {email_to}")


if __name__ == "__main__":
    main()

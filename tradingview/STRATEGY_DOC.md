# SPX Iron Condor — Strategy Document

Single reference for the systematic iron condor strategy used with this repo and TradingView workflow.

---

## 1. Underlying and structure

| Item | Specification |
|------|----------------|
| **Underlying** | SPX (index options; typically SPXW weeklies in practice) |
| **Structure** | Short iron condor: two credit spreads (put spread + call spread) with **different expiries** on long vs short legs |

### Option legs (delta / DTE targets)

Aligned with `etrade_python_client/iron_condor.py`:

| # | Leg | Side | Delta target | Expiry |
|---|-----|------|--------------|--------|
| 1 | Put | **Sell** (short) | ~**15Δ** | **1 DTE** |
| 2 | Put | **Buy** (long) | ~**0Δ** (far OTM) | **2 DTE** |
| 3 | Call | **Sell** (short) | ~**15Δ** | **1 DTE** |
| 4 | Call | **Buy** (long) | ~**0Δ** (far OTM) | **2 DTE** |

**Note:** Strikes are chosen from the live chain (E*TRADE / IBKR) to match these deltas and DTEs. “Exact DTE” means the **nearest listed expiries** that satisfy 1 DTE and 2 DTE from the entry date, per your calendar rules.

---

## 2. Capital and sizing

| Parameter | Value |
|-----------|--------|
| **Starting capital** | **$25,000** (baseline account / portfolio for planning and sizing) |
| **Allocation per trade** | **10%** of portfolio |

**Clarify in operations:** whether “10%” applies to **net liquidation value**, **equity**, or **options-approved risk budget**, and whether it is evaluated **at entry only** or **marked to market** before each new Tuesday entry.

---

## 3. Entry rules

All of the following apply to **opening** a new iron condor:

| # | Rule |
|---|------|
| 1 | **Schedule:** Open trades at **9:32 AM** on **Tuesday** each week (use **US/Eastern** unless you document another timezone). |
| 2 | **DTE:** Use **exact** DTE per section 1 (1 DTE for short legs, 2 DTE for long legs), using the exchange calendar (holidays / early closes). |
| 3 | **Strikes:** Use **exact** strike selection per your playbook (delta-based from chain per `iron_condor.py`, or fixed offsets if you define them separately). |
| 4 | **Sizing:** Allocate **10% of portfolio** to the new position per section 2. |

**No new entry** while a prior week’s position is still open unless your playbook explicitly allows overlapping trades.

---

## 4. Exit rules

Exits are evaluated in **time order** each session; use **whichever occurs first** unless you specify otherwise.

| # | Rule | Detail |
|---|------|--------|
| 1 | **Profit target — 90%** | **Intended meaning:** take profit when roughly **90% of maximum profit** on the iron condor is captured. Common implementation: **close when the cost to exit the full position is about 10% of the initial net credit** (i.e. you retain ~90% of the premium collected). **Confirm** with your broker/automation: 90% of **opening credit**, 90% of **max theoretical profit**, or another metric. |
| 2 | **Time exit** | **Wednesday 2:00 PM** US/Eastern (or your stated session timezone): **close the position** if still open, regardless of profit target. |

**Suggested logic:** If the **90% profit** condition is met **before** Wednesday 2:00 PM → exit on that rule. Otherwise → exit at **Wednesday 2:00 PM**.

---

## 5. Risk and operations notes

- **Assignment / exercise:** SPX options are **cash-settled**; understand settlement for expired or ITM legs.
- **`iron_condor.py`:** Builds legs and can place orders; it does **not** by itself schedule **Tuesday 9:32** / **Wednesday 2 PM** or enforce **90%** / **10%** — those require a **scheduler**, **position monitoring**, and **sizing** logic (or manual discipline).
- **TradingView / Pine:** Useful for **alerts or visualization**; true **exact DTE**, **live combo marks** for 90% profit, and **multi-leg** automation usually need **broker API** or **platform** support.
- **Documentation drift:** If you change DTE, strikes, times, or percentages, update **this file** and any automation config together.

---

## 6. One-page checklist

- [ ] Tuesday **9:32 AM ET** — open IC per DTE/strike rules  
- [ ] Size ≈ **10%** of portfolio (**$25k** baseline documented)  
- [ ] Legs: **15Δ / 0Δ**, **1 DTE** shorts, **2 DTE** longs  
- [ ] Exit when **~90% of max profit** achieved (define metric in broker) **or**  
- [ ] Exit **Wednesday 2:00 PM ET** if still open  

---

## 7. TradingView Pine backtest (`iron_condor_backtest.pine`)

A **modeled** weekly backtest (not live option marks) lives next to this doc.

| Item | Detail |
|------|--------|
| **File** | `tradingview/iron_condor_backtest.pine` |
| **Chart** | **SPX** (e.g. `CBOE:SPX`), timeframe **1D** |
| **History** | Drag the chart to cover **~5 years** (or your plan’s bar limit). CAGR and years-in-test use **first trade date → last visible bar**. |
| **Logic** | **Tuesday** open → anchor strikes from **% offsets** and **net credit** input; **Wednesday** close → exit with **intrinsic** if **short put/call** touched Tue/Wed range; else **90% of credit** × contracts. **10%** of modeled equity sizes contracts vs estimated max loss per IC. |
| **Output** | Table: P/L, CAGR, max DD ($ and %), MAR, win %, ending capital, avg/trade, avg winner, max winner, max loser, # trades, # winners, years in test; lower pane: modeled equity. |

**Limits:** No historical option chains; Tue 9:32 / Wed 2 PM are **daily-bar proxies**; weeks with a **missing Wednesday** session are distorted. Tune **strike %** and **net credit** to match your live fills.

---

*Revise this file when the live playbook changes.*

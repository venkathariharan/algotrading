# TradingView — SPX iron condor backtest

This folder holds the **strategy specification** and a **Pine Script** that models a weekly SPX iron condor for chart-based research. It complements `etrade_python_client/iron_condor.py` (live chains and orders).

| File | Purpose |
|------|---------|
| `STRATEGY_DOC.md` | Full playbook: legs, capital, entry/exit rules, checklist |
| `iron_condor_backtest.pine` | Pine v5 **indicator** — modeled backtest + performance table |
| `README.md` | This guide |

---

## What the Pine script does

`iron_condor_backtest.pine` is **not** connected to your broker and does **not** use historical option prices. It is a **simplified simulation** on the **SPX index** chart so you can see rough P&amp;L and risk stats over a long window.

### Strategy logic (matches `STRATEGY_DOC.md`)

1. **Weekly rhythm**  
   - **Tuesday:** Open a modeled iron condor. Strikes are placed using **percent offsets from Tuesday’s open** (stand-in for ~15Δ short / wider long legs).  
   - **Wednesday:** Close the position (daily bar ≈ **Wednesday close**, proxy for **2:00 PM ET** exit in the doc).

2. **Exit math on Wednesday**  
   - If price **touched** the **short put** (Tuesday or Wednesday low ≤ short put strike) or **short call** (high ≥ short call strike), P&amp;L is computed from **intrinsic value** at settlement (Tuesday close if the breach was Tuesday, else Wednesday close), plus the modeled **net credit**, scaled by **number of contracts**.  
   - If **no** such touch: assume you hit the **profit target** — P&amp;L = **90% × net credit × contracts** (doc: keep ~90% of premium), minus fees.

3. **Sizing**  
   - **Starting capital** (default **$25,000**) and **10% allocation** of **current modeled equity** set a **risk budget** per entry.  
   - **Contracts** = `floor(risk budget ÷ estimated max loss per one iron condor)`, minimum **1**. Max loss is approximated from **strike widths** × **$100 per SPX point** minus **net credit** per IC.

4. **Outputs**  
   - **Table** (bottom-right on the **last bar**): P/L, CAGR, max drawdown, MAR, win rate, ending capital, averages, max winner/loser, trade counts, years in test.  
   - **Lower pane:** Modeled **equity** curve.

### What it does *not* do

- No **real** option chain, **Greeks**, or **exact** 1 DTE vs 2 DTE legs (Pine cannot replay that historically).  
- **Tuesday 9:32 AM** is approximated by using the **daily** bar (open/close logic as coded).  
- Results are **sensitive** to inputs (**strike %**, **net credit**, **fees**).

---

## Prerequisites

- [TradingView](https://www.tradingview.com/) account (enough **historical daily bars** for your desired window — e.g. ~5 years; higher tiers allow more history).  
- Symbol that represents **S&P 500 index** on your plan (commonly **`CBOE:SPX`** or the ticker your region lists for SPX).

---

## Step-by-step: run the backtest

### 1. Open a chart

1. Go to [TradingView](https://www.tradingview.com/) and open **Charts**.  
2. In the symbol search, select **SPX** (e.g. `CBOE:SPX`).  
3. Set the timeframe to **1D** (daily).

### 2. Open the Pine Editor

1. Click **Pine Editor** at the bottom of the chart (or use the layout menu to show it).  
2. Click **Open** → **Create new**, or clear the default script.

### 3. Paste the script

1. On your computer, open `iron_condor_backtest.pine` from this repo.  
2. Select all → copy.  
3. Paste into the Pine Editor.  
4. Click **Save** (name it e.g. `SPX IC backtest`).  
5. Click **Add to chart**.

### 4. Set the historical range (~5 years)

1. Click and drag the chart horizontally, or use the **date range** / **Go to** controls so the visible history is about **five years** (or whatever you want to analyze).  
2. **CAGR** and **years in test** use the time from the **first modeled trade** through the **last visible bar**, so the window you show matters.

### 5. Read the results

1. Scroll to the **last bar** on the right (most recent date).  
2. Find the **table** at **bottom-right** — all metrics update for that bar.  
3. Open the **lower pane** (or separate scale) for **Modeled equity ($)**.

### 6. Tune inputs (optional)

1. Click the **gear icon** next to the indicator name on the chart.  
2. Adjust groups:  
   - **Capital & sizing** — starting capital, allocation %, profit target (0.9 = 90%), round-trip fees.  
   - **Strike proxy** — % from Tuesday open (tighter ≈ closer to spot).  
   - **Premium model** — net credit per one IC, $ per point (usually **100** for SPX).  
   - **Misc** — warmup bars before the first trade.  
3. Click **OK** and re-check the table on the **last bar**.

### 7. Keep the doc and script in sync

When you change **live** rules, update **`STRATEGY_DOC.md`** and adjust Pine **defaults** or your **saved settings** so the backtest still reflects your playbook.

---

## Metrics in the table (quick reference)

| Row | Meaning |
|-----|--------|
| P/L ($) / P/L (%) | Total profit vs starting capital |
| CAGR | Compound annual growth from first trade to last bar |
| Max drawdown ($ / %) | Largest peak-to-trough drop in modeled equity |
| MAR ratio | CAGR ÷ max drawdown (as fraction of peak) |
| Win % | Winning trades ÷ all trades |
| Ending capital | Starting capital + cumulative modeled P/L |
| Avg / trade | Mean P/L per trade |
| Avg winner | Mean P/L on winning trades only |
| Max winner / Max loser | Best and worst single-trade P/L |
| # trades / # winners | Counts |
| Years in test | Elapsed years used for CAGR |

---

## Related repository code

- **`etrade_python_client/iron_condor.py`** — Live **E*TRADE / IBKR** chains, leg selection by delta/DTE, summary, optional order placement.  
- **`STRATEGY_DOC.md`** — Source of truth for **Tuesday / Wednesday** schedule, **90%** profit rule, **10%** allocation, **$25k** baseline.

---

## Disclaimer

This script is for **education and research** only. Modeled results are not a forecast of live options P&amp;L. Options involve risk; verify any automation with your broker and compliance requirements.

<p align="center">
  <img src="assets/logo.png" width="320" alt="DevAntsa Lab">
</p>

<h3 align="center">A systematic crypto trading system, built and run by one person.<br>Live since April 2026 on two prop evaluation accounts ($300K notional).</h3>

<p align="center">
  <img src="https://img.shields.io/badge/status-LIVE-3fb950" alt="Live">
  <img src="https://img.shields.io/badge/accounts-2_(parallel)-58a6ff" alt="2 accounts">
  <img src="https://img.shields.io/badge/exchange-Bybit_V5-F7931A?logo=bitcoin&logoColor=white" alt="Bybit V5">
  <img src="https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white" alt="Python 3.11">
  <img src="https://img.shields.io/badge/code-810_Python_files-58a6ff" alt="810 Python files">
  <img src="https://img.shields.io/badge/research_batches-150+-58a6ff" alt="150+ research batches">
</p>

---

## What this is

DevAntsa Lab trades BTC, ETH and SOL perpetual futures on a 4-hour clock. It runs 24/7 on a Linux VPS under systemd, with one process per account.

The repo holds the whole thing:

| Part | Where | What it does |
|---|---|---|
| Live engine | `DevAntsa_Lab/live_trading/engine` | Main loop, regime gate, signal engine, conflict resolver, position manager |
| Risk layer | `DevAntsa_Lab/live_trading/risk` | Position sizing, drawdown controller, kill switch, per-slot tripwires, multi-account jitter |
| Execution | `DevAntsa_Lab/live_trading/execution` | Bybit V5 and Binance executors, exchange-side stops, state reconciliation |
| Strategies | `strategies`, `strategies_v11`, `strategies_v15`, `strategies_smc` | Bull, sideways and bear books, plus the later expansion slots |
| Data feeds | `DevAntsa_Lab/live_trading/data_feeds` | Deribit DVOL, on-chain metrics, Fear and Greed |
| Backtest harness | `DevAntsa_Lab/live_trading/portfolio_backtest_v12*.py` | Integrated portfolio simulator that replays the live sizing and veto rules |
| Liquidation collector | `DevAntsa_Lab/liquidation_collector` | Websocket collector for Binance, Bybit and OKX liquidations, with a watchdog |
| Research pipeline | `DevAntsa_Lab/RBI_Agents` | Research, backtest, implement loop. 150+ pre-registered batches with results |
| Current research | `research/algo2` | The active research plan, pre-registrations and results |

## Backtest

<p align="center">
  <img src="assets/equity_curve.png" alt="10-core integrated backtest equity curve">
</p>

This is the 10-strategy core book run through the integrated harness. It is a backtest, not live results.

| Metric | Value |
|---|---|
| Period | 2021-02 to 2026-09 |
| Trades | 1,158 |
| Total return | +752% |
| Sharpe | 1.94 |
| Max drawdown | −22.9% (in 2026) |
| Sizing | 0.85 risk scale, drawdown controller off |

<p align="center">
  <img src="assets/yearly_returns.png" alt="Calendar-year returns">
</p>

The equity file and the full trade list are in `research/core_backtest/`. Run `python generate_readme_visuals.py` to rebuild both charts from them.

## Live status

The system went live in April 2026 (account 1) and May 2026 (account 2). 2026 is the worst stretch in the whole backtest, and the live accounts launched straight into it.

- Both accounts are in a drawdown of about 9%.
- The internal kill switch sits at −10% per account and has never tripped.
- The risk layer cut size on the way down. Risk scale went from 0.85 to 0.43 to 0.22, and was later set to 0.40.
- Five slots have been paused on live evidence: CB_S6 on three assets, EhlersInstantTrend and VolumeWeightedTSMOM.

I publish this because the backtest alone would give the wrong picture.

## Architecture

```mermaid
flowchart LR
    C[4h candle close] --> R[Regime gate<br/>bull / sideways / bear]
    R --> S[Signal engine<br/>20 strategy slots]
    S --> X[Conflict resolver<br/>asset caps, one-way veto]
    X --> K[Risk manager<br/>risk x scale x DD-Mod]
    K --> E[Executor<br/>entry + exchange-side stop]
    E --> P[Position manager<br/>trailing, partials, exits]
    P --> ST[(state.json<br/>trades.csv)]
    K -.-> T[Telegram alerts]
    F[Data feeds<br/>DVOL, on-chain, FNG] --> S
    L[Liquidation collector<br/>3 exchanges] --> D[(tape archive)]
```

Each account runs as its own systemd service with its own keys, state file and trade log. A watchdog timer restarts the liquidation collector if it goes quiet.

## Risk design

| Layer | Mechanism |
|---|---|
| Position | Per-strategy risk %, ATR-based stop placed on the exchange |
| Asset | Per-asset exposure cap |
| Book | Aggregate open exposure cap |
| Account | Drawdown controller, daily loss halt, total loss kill switch |
| Multi-account | Order jitter between accounts so fills do not mirror each other |

The drawdown controller scales risk down as losses grow:

```
risk_scale = max(0.10, 1 − (drawdown / limit)²)
```

## Research method

Every idea goes through the same gates before it can touch the live book:

1. Pre-register the hypothesis and the pass criteria before running anything.
2. Every calendar year profitable, Sharpe at least 2, Calmar at least 10.
3. Validate inside the integrated portfolio harness, never by adding a trade list on top.
4. Per-year Pareto check against the current live book.
5. Write the result down with numbers, pass or fail.

Most ideas fail. The failures are kept in the repo with their numbers so they are never re-run.

### Things the research found

- **Additive validation lies.** The 12-slot expansion looked like Sharpe 3.03 when its trades were added on top of the core. Run inside the integrated harness, the full 25-slot book made +517% at Sharpe 1.73, against +752% at 1.94 for the 10-core alone. The cause was the opposite-direction veto in one-way position mode, where new slots blocked better core trades.
- **A live replica model.** The harness plus the live sizing schedule reproduces the live core drawdown (−5.6% modelled against −5.4% live). That showed the live drawdown came from the sizing path, and entry decay was not the cause.
- **A dead slot.** An off-by-one in `strategies_smc/smc_pullback_strategy.py` makes `evaluate()` return `None` on every call. Zero signals in 9,000 rolling windows. The three SMC slots have been inert since deployment and are left unfixed until the corrected code is re-validated.
- **A public trend book, reproduced.** A published cross-sectional trend system was rebuilt on my own data (Sharpe 0.97 against 1.07 published, correlation 0.992), extended out of sample, then rejected as a slot because the top-N cut that fits the account fails.

`research/algo2/PLAN.md` has the current tracks, the parked ideas and the killed ideas with their numbers.

## Running it

```bash
pip install -r requirements.txt
cp .env_example .env        # add exchange and Telegram keys

# live loop (one process per account)
python -m DevAntsa_Lab.live_trading.engine.main_loop

# tests
python -m pytest DevAntsa_Lab/live_trading/tests

# health audit
python scripts/health_audit_deep.py --verbose
```

`scripts/devantsa-loop-acct2.service.template` shows how the second account runs as its own systemd service with its own keys, state file and trade log.

## Stack

Python 3.11 · pandas · numpy · backtesting.py · Bybit V5 REST and websocket · Deribit API · systemd · Telegram Bot API · Streamlit and Plotly for the dashboard

## Notes

- Keys and live state files are never committed. They live in `.env` and on the server.
- Nothing here is financial advice. The strategies are published as engineering work, and the live record above shows they can lose money.

<p align="center">
  <sub>DevAntsa Lab · 2026-04-04 to present</sub>
</p>

"""
CB77 - Fee / Slippage Stress-Test
===================================
Re-run v12 baseline trade log at progressively higher commission levels.
Find the fee level where v12's edge collapses.

Bybit V5 taker: 0.06% per side = 0.12% round-trip
Production v12 simulator: 0.1% per fill x ~2.5 fills = 0.25% effective
Higher-fee venues (BrightFunded MT5 brokers): 0.10-0.20% per side likely

Method:
  - Use v12 trade log (1030 trades)
  - For each fee level, recompute net P&L: original_pnl - delta_fee * notional * 2
    (where delta_fee = simulated_fee - assumed_baseline_fee_per_side)
  - Compute Sharpe / Return / DD vs the v12 baseline (0.10% per fill, ~0.25% RT)
  - Identify break-even fee level (return = 0)
  - Identify edge-collapse fee level (Sharpe < 0.5)

Outputs: CB77_fee_sweep.csv
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000

# Per-side fees to test
FEE_LEVELS = [0.0003, 0.0006, 0.0010, 0.0015, 0.0020, 0.0025, 0.0030]
# Production simulator uses 0.1% per fill, ~2.5 fills/trade -> 0.25% effective per trade
# Actual Bybit taker = 0.06% per side, 2 fills = 0.12% effective per trade
# Difference between sim and reality = +0.13% per trade overcharge

# Assume 2 fills per trade for simplicity (entry + exit)
SIM_FEE_PER_SIDE = 0.001    # 0.1% (the production simulator value, but per FILL not per side)
N_FILLS = 2.5               # avg fills per trade including partials
SIM_FEE_PER_TRADE = SIM_FEE_PER_SIDE * N_FILLS   # ~0.25%


def estimate_notional(t):
    """Estimate trade notional from pnl + price move."""
    if t['direction'] == 'LONG':
        ret = (t['exit_price'] - t['entry_price']) / t['entry_price']
    else:
        ret = (t['entry_price'] - t['exit_price']) / t['entry_price']
    if abs(ret) < 1e-9:
        return None
    return abs(t['pnl'] / ret)


if __name__ == "__main__":
    print("=" * 100)
    print("  CB77 - Fee / Slippage Stress-Test")
    print(f"  Production simulator fee: {SIM_FEE_PER_SIDE*100:.2f}% per fill x {N_FILLS} fills "
          f"= {SIM_FEE_PER_TRADE*100:.2f}% per trade")
    print(f"  Sweeping per-side fees: {[f'{f*100:.2f}%' for f in FEE_LEVELS]}")
    print("=" * 100)

    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    trades['notional'] = trades.apply(estimate_notional, axis=1)
    valid = trades.dropna(subset=['notional']).copy()
    print(f"\n  {len(valid)} trades with valid notionals")

    baseline_pnl = valid['pnl'].sum()
    baseline_rets = valid['pnl'] / CAPITAL
    baseline_sharpe = baseline_rets.mean() / baseline_rets.std() * np.sqrt(206) if baseline_rets.std() > 0 else 0
    eq_b = valid.sort_values('exit_time')['pnl'].cumsum()
    baseline_dd = (eq_b.expanding().max() - eq_b).max()

    print(f"\n=== v12 baseline (production sim @ ~0.25% per trade) ===")
    print(f"  Total P&L:    ${baseline_pnl:>12,.0f}")
    print(f"  Sharpe:       {baseline_sharpe:>12.3f}")
    print(f"  Approx DD:    ${baseline_dd:>12,.0f} ({baseline_dd/CAPITAL*100:.2f}% of capital)")

    print(f"\n=== Fee stress-test sweep ===")
    rows = []
    for fee_per_side in FEE_LEVELS:
        # Cost per trade = fee_per_side * notional * 2 sides (entry + exit)
        # But sim already charged 0.001 * 2.5 fills per trade. Difference per trade:
        # delta = (fee_per_side * 2) - (SIM_FEE_PER_SIDE * N_FILLS)
        delta_per_trade_pct = (fee_per_side * 2) - SIM_FEE_PER_TRADE
        # Apply: scaled_pnl = pnl - delta * notional
        scaled = valid['pnl'] - delta_per_trade_pct * valid['notional']
        total = scaled.sum()
        rets = scaled / CAPITAL
        sh = rets.mean() / rets.std() * np.sqrt(206) if rets.std() > 0 else 0
        eq = scaled.cumsum()
        dd = (eq.expanding().max() - eq).max()
        wr = (scaled > 0).mean() * 100

        ret_pct = total / CAPITAL * 100
        delta_vs_baseline = total - baseline_pnl
        rows.append({
            'fee_per_side_pct': round(fee_per_side * 100, 4),
            'fee_round_trip_pct': round(fee_per_side * 200, 3),
            'total_pnl_$': round(total, 0),
            'return_pct': round(ret_pct, 1),
            'sharpe': round(sh, 3),
            'win_rate_pct': round(wr, 1),
            'approx_dd_$': round(dd, 0),
            'approx_dd_pct': round(dd / CAPITAL * 100, 2),
            'delta_vs_baseline_$': round(delta_vs_baseline, 0),
            'delta_vs_baseline_pp': round(delta_vs_baseline / CAPITAL * 100, 1),
        })

    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / 'CB77_fee_sweep.csv', index=False)
    print(df.to_string(index=False))

    # Find break-even fee level (return = 0)
    print(f"\n=== Break-even analysis ===")
    if df['return_pct'].min() < 0 and df['return_pct'].max() > 0:
        # Linear interpolate
        for i in range(len(df) - 1):
            if df.iloc[i]['return_pct'] > 0 and df.iloc[i+1]['return_pct'] < 0:
                f1, f2 = df.iloc[i]['fee_per_side_pct'], df.iloc[i+1]['fee_per_side_pct']
                r1, r2 = df.iloc[i]['return_pct'], df.iloc[i+1]['return_pct']
                breakeven = f1 + (f2 - f1) * r1 / (r1 - r2)
                print(f"  Break-even (Return = 0%): ~{breakeven:.4f}% per side ({breakeven*2:.3f}% RT)")
                break
        else:
            print("  All fees produce positive return — break-even is beyond 0.30% per side.")
    else:
        if df['return_pct'].min() > 0:
            print(f"  All tested fees produce positive return. v12 edge robust beyond 0.30% per side.")
        else:
            print(f"  All tested fees produce negative return.")

    # Find Sharpe-collapse level
    sharpe_collapsed = df[df['sharpe'] < 0.5]
    if len(sharpe_collapsed) > 0:
        first_collapse = sharpe_collapsed.iloc[0]
        print(f"  Sharpe-collapse threshold (S<0.5): per-side fee >= {first_collapse['fee_per_side_pct']:.3f}%")
    else:
        print(f"  Sharpe stays above 0.5 across all tested fees. v12 Sharpe-edge robust.")

    # Multi-firm scaling implication
    print(f"\n=== Multi-firm scaling implication ===")
    print(f"  Bybit V5 taker (~0.06% per side):     reference at fee_per_side = 0.06%")
    bybit = df[df['fee_per_side_pct'] == 0.06].iloc[0] if 0.06 in df['fee_per_side_pct'].values else None
    if bybit is not None:
        print(f"    Return: {bybit['return_pct']:+.1f}%, Sharpe: {bybit['sharpe']:.3f}")
    higher = df[df['fee_per_side_pct'] >= 0.15]
    if len(higher) > 0:
        h = higher.iloc[0]
        print(f"  BrightFunded MT5 (~0.15% per side):   higher-fee venue scenario")
        print(f"    Return: {h['return_pct']:+.1f}%, Sharpe: {h['sharpe']:.3f}")
        baseline_row = df[df['fee_per_side_pct'] == 0.10].iloc[0] if 0.10 in df['fee_per_side_pct'].values else df.iloc[len(df)//2]
        haircut = (baseline_row['return_pct'] - h['return_pct']) / baseline_row['return_pct'] * 100
        print(f"    Alpha haircut vs 0.10%: {haircut:.1f}% relative reduction in returns")

    print("\nFiles:")
    print(f"  {OUT_DIR / 'CB77_fee_sweep.csv'}")

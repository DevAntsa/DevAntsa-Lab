"""
BB36_S3_PortfolioPostBECombined (Cat A compound verification)
Run ALL 3 post-BE-tightened bull strategies together on their respective assets
and compare portfolio-level metrics (baseline POST_BE_MULT=3.0 vs tightened 2.0).

Validates the user's hypothesis: if post-BE 2.0 tightening lifts each strategy's
individual Sharpe by 0.1-0.2 and cuts DD, the portfolio-level effect should
compound (lower DD-correlation if stop-timing shifts help diversify bleeds).

Uses equal-weight combination of per-strategy equity curves (approximation of
a 3-strategy live portfolio at equal capital allocation).
"""
import pandas as pd
import numpy as np
import os
import importlib.util
from backtesting import Backtest

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'


def load_module(filename):
    path = os.path.join(HERE, filename)
    spec = importlib.util.spec_from_file_location(filename.replace('.py', ''), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_asset(fname):
    fpath = os.path.join(DATA_DIR, fname)
    df = pd.read_csv(fpath).rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    return df.set_index('Date')


def run_strategy(strategy_cls, asset_file, post_be_mult):
    strategy_cls.POST_BE_MULT = post_be_mult
    df = load_asset(asset_file)
    bt = Backtest(df, strategy_cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run()
    eq = stats['_equity_curve']['Equity'].copy()
    return stats, eq


def portfolio_metrics(equity_series, label=""):
    """Compute annualized Sharpe + Max DD from a combined equity curve."""
    returns = equity_series.pct_change().dropna()
    if len(returns) < 2 or returns.std() == 0:
        return {'sharpe': 0, 'return_pct': 0, 'dd_pct': 0}
    # 4h bars * 6/day * 365 = 2190 bars/year
    annualization = np.sqrt(2190)
    sharpe = returns.mean() / returns.std() * annualization
    total_return = (equity_series.iloc[-1] / equity_series.iloc[0] - 1) * 100
    peak = equity_series.cummax()
    dd = ((equity_series - peak) / peak).min() * 100
    return {'sharpe': sharpe, 'return_pct': total_return, 'dd_pct': dd, 'label': label}


def combine_equity(curves):
    """Align and sum 3 equity curves (equal-weight). Normalize each to start at 1M."""
    aligned = pd.concat(curves, axis=1, join='outer').ffill().fillna(1_000_000)
    aligned.columns = [f'eq_{i}' for i in range(len(curves))]
    combined = aligned.sum(axis=1)
    return combined, aligned


if __name__ == "__main__":
    print("=" * 75)
    print("  BB36_S3 PORTFOLIO POST-BE COMBINED BACKTEST")
    print("  3 bull strategies, baseline (3.0x) vs tightened (2.0x)")
    print("=" * 75)

    # Load strategies
    print("\nLoading strategies...")
    s1_mod = load_module('BB36_S1_DonchianModernPostBE.py')
    s2_mod = load_module('BB36_S2_VWTSMOMPostBE.py')
    s3_mod = load_module('BB35_S3_EhlersBESweep_QUAL_277pct.py')

    Donchian = s1_mod.DonchianModernPostBE
    VWTSMOM = s2_mod.VWTSMOMPostBE
    Ehlers = s3_mod.EhlersBETightened

    configs = {
        'BASELINE (3.0x)': 3.0,
        'TIGHTENED (2.0x)': 2.0,
    }

    summary = []
    for label, mult in configs.items():
        print(f"\n{'='*75}\n  CONFIG: {label}\n{'='*75}")

        donchian_stats, donchian_eq = run_strategy(Donchian, 'BTC-USD-4h.csv', mult)
        tsmom_stats, tsmom_eq = run_strategy(VWTSMOM, 'SOL-USD-4h.csv', mult)
        ehlers_stats, ehlers_eq = run_strategy(Ehlers, 'SOL-USD-4h.csv', mult)

        print(f"\n  Individual strategies:")
        for name, s in [('DonchianModern BTC', donchian_stats),
                        ('VWTSMOM SOL', tsmom_stats),
                        ('Ehlers SOL', ehlers_stats)]:
            sh = s['Sharpe Ratio'] if pd.notna(s['Sharpe Ratio']) else 0
            print(f"    {name:<22}: S={sh:.3f}, Ret={s['Return [%]']:+.1f}%, "
                  f"DD={s['Max. Drawdown [%]']:.2f}%, T={s['# Trades']}")

        # Portfolio combine
        combined, per_strat = combine_equity([donchian_eq, tsmom_eq, ehlers_eq])
        port = portfolio_metrics(combined, label)

        print(f"\n  PORTFOLIO (3x $1M equal weight):")
        print(f"    Sharpe:    {port['sharpe']:.3f}")
        print(f"    Return:    {port['return_pct']:+.1f}%")
        print(f"    Max DD:    {port['dd_pct']:.2f}%")

        summary.append({
            'config': label,
            'donchian_s': donchian_stats['Sharpe Ratio'],
            'donchian_ret': donchian_stats['Return [%]'],
            'donchian_dd': donchian_stats['Max. Drawdown [%]'],
            'tsmom_s': tsmom_stats['Sharpe Ratio'],
            'tsmom_ret': tsmom_stats['Return [%]'],
            'tsmom_dd': tsmom_stats['Max. Drawdown [%]'],
            'ehlers_s': ehlers_stats['Sharpe Ratio'],
            'ehlers_ret': ehlers_stats['Return [%]'],
            'ehlers_dd': ehlers_stats['Max. Drawdown [%]'],
            'port_sharpe': port['sharpe'],
            'port_ret': port['return_pct'],
            'port_dd': port['dd_pct'],
        })

    # Final delta table
    print(f"\n\n{'='*75}")
    print(f"  DELTA TABLE (TIGHTENED vs BASELINE)")
    print(f"{'='*75}")
    if len(summary) == 2:
        base, tight = summary
        print(f"\n  Strategy              Baseline S    Tight S    Delta S    Baseline DD   Tight DD   Delta DD")
        for key, name in [('donchian', 'DonchianModern BTC'),
                          ('tsmom', 'VWTSMOM SOL'),
                          ('ehlers', 'Ehlers SOL')]:
            ds = tight[f'{key}_s'] - base[f'{key}_s']
            dd_delta = tight[f'{key}_dd'] - base[f'{key}_dd']
            print(f"  {name:<22}  {base[f'{key}_s']:.3f}        {tight[f'{key}_s']:.3f}      {ds:+.3f}"
                  f"     {base[f'{key}_dd']:.2f}%       {tight[f'{key}_dd']:.2f}%    {dd_delta:+.2f}pp")

        print(f"\n  PORTFOLIO            {base['port_sharpe']:.3f}        {tight['port_sharpe']:.3f}      "
              f"{tight['port_sharpe']-base['port_sharpe']:+.3f}"
              f"     {base['port_dd']:.2f}%       {tight['port_dd']:.2f}%    "
              f"{tight['port_dd']-base['port_dd']:+.2f}pp")

        print(f"\n  Portfolio return: baseline {base['port_ret']:+.1f}%  ->  tightened {tight['port_ret']:+.1f}%  "
              f"({tight['port_ret']-base['port_ret']:+.1f}%)")

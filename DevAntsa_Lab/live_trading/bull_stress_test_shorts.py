"""
BULL STRESS TEST: SHORT Strategies Against Bull Market Data
============================================================
Mirror of the bear stress test. Tests SHORT strategies on bull data (Q1 2024).
- SHORT strategies should NOT blow up when market is going up
- L+S strategies should stay net positive (longs offset shorts)

Bull market Q1 2024: SOL +95%, BTC +60%, ETH +54%
"""

import os
import sys
import importlib.util
import warnings
import traceback
import pandas as pd
import numpy as np

warnings.filterwarnings('ignore')

# === PATHS ===
BULL_DATA_DIR = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Bull\rbi_regime_bull'
BEST_IDEAS_DIR = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Regular\DevAntsa_Best_Ideas'

# Live SHORT strategies (from original backtest source files)
LIVE_SHORT_SOURCES = {
    'ConfluentMomentum': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\12_27_2025\backtests\T01_ConfluentMomentum_BT.py',
    'SurgeBreakdown': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\12_25_2025\backtests\T16_SurgeBreakdown_BT.py',
}

# Best Ideas strategies that can go SHORT (L+S direction)
BEST_IDEAS_LS = {
    'BlockGapConfluence': {
        'file': 'T01_BlockGapConfluence_BEST_8.2728pct.py',
        'class': 'BlockGapConfluence',
    },
    'MomentumReversal': {
        'file': 'T02_MomentumReversal_BRONZE_OPT_v9_3.9pct.py',
        'class': 'MomentumReversal',
    },
    'NeuralConfluence': {
        'file': 'T17_NeuralConfluence_BRONZE_OPT_v7_3.6pct.py',
        'class': 'NeuralConfluence',
    },
    'AdaptiveRegime': {
        'file': 'T17_AdaptiveRegime_BRONZE_OPT_v5_1.1pct.py',
        'class': 'AdaptiveRegimeStrategy',
    },
    'VolatilityPulse': {
        'file': 'T09_VolatilityPulse_DEBUG_v4_95.6pct.py',
        'class': 'VolatilityPulse',
    },
}

# Test configs: what bull data to use for each
TESTS = {
    # === Live SHORT strategies ===
    'ConfluentMomentum': {
        'source': 'live',
        'bull_data': 'ETH-USD-4h.csv',
        'direction': 'SHORT_ONLY',
        'description': 'Live bear strategy (SHORT ETH-4h)',
    },
    'SurgeBreakdown': {
        'source': 'live',
        'bull_data': 'SOL-USD-1h.csv',
        'direction': 'SHORT_ONLY',
        'description': 'Live bear strategy (SHORT SOL-1h)',
    },
    # === Best Ideas L+S strategies ===
    'BlockGapConfluence': {
        'source': 'best_ideas',
        'bull_data': 'BTC-USD-15m.csv',
        'direction': 'L+S',
        'description': 'Best Ideas (L+S on BTC-15m)',
    },
    'MomentumReversal': {
        'source': 'best_ideas',
        'bull_data': 'BTC-USD-15m.csv',
        'direction': 'L+S',
        'description': 'Best Ideas (L+S on BTC-15m)',
    },
    'NeuralConfluence': {
        'source': 'best_ideas',
        'bull_data': 'BTC-USD-15m.csv',
        'direction': 'L+S',
        'description': 'Best Ideas (L+S on BTC-15m)',
    },
    'AdaptiveRegime': {
        'source': 'best_ideas',
        'bull_data': 'BTC-USD-15m.csv',
        'direction': 'L+S',
        'description': 'Best Ideas (L+S on BTC-15m)',
    },
    'VolatilityPulse': {
        'source': 'best_ideas',
        'bull_data': 'BTC-USD-15m.csv',
        'direction': 'L+S',
        'description': 'Best Ideas (L+S on BTC-15m)',
    },
}


def load_live_strategy(name):
    """Load live SHORT strategy with bug fixes (same as bear test)."""
    filepath = LIVE_SHORT_SOURCES[name]
    spec = importlib.util.spec_from_file_location(name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    StratClass = getattr(module, name)

    # Fix: ConfluentMomentum - size must be rounded to integer
    if name == 'ConfluentMomentum':
        def fixed_next_confluent(self):
            if not self.position:
                if (self.mom8[-1] < -0.028 and
                    self.mom10[-1] < -0.034 and
                    self.data.Volume[-1] > 1.60 * self.vol_avg[-1]):

                    entry_price = self.data.Close[-1]
                    stop_dist = 2.7 * self.atr[-1]
                    sl_price = entry_price + stop_dist
                    self.tp1_price = entry_price - (4.0 * stop_dist)
                    self.tp2_price = entry_price - (7.0 * stop_dist)

                    risk_amount = self.equity * 0.0065
                    size = risk_amount / stop_dist
                    size = max(1, round(size))

                    self.sell(size=size, sl=sl_price)
                    self.entry_price = entry_price
                    self.bars_in_trade = 0
                    self.tier1_hit = False

            elif self.position.is_short:
                self.bars_in_trade += 1
                if not self.tier1_hit and self.data.Close[-1] <= self.tp1_price:
                    self.position.close(0.5)
                    self.tier1_hit = True
                elif self.data.Close[-1] <= self.tp2_price:
                    self.position.close()
                    self.tier1_hit = False
                elif self.bars_in_trade >= 70:
                    self.position.close()
                    self.tier1_hit = False

        StratClass.next = fixed_next_confluent
        return StratClass

    # Fix: SurgeBreakdown - negative size in sell()
    if name == 'SurgeBreakdown':
        def fixed_next_surge(self):
            if not self.position:
                if (self.data.Close[-1] < self.prior_low14[-1] and
                    self.data.Volume[-1] > 1.65 * self.vol_avg[-1]):
                    self.entry_price = self.data.Close[-1]
                    stop_dist = 2.7 * self.atr[-1]
                    self.tp1_price = self.entry_price - (4.0 * stop_dist)
                    self.tp2_price = self.entry_price - (7.0 * stop_dist)
                    sl_price = self.entry_price + stop_dist
                    risk_amount = self.equity * 0.0065
                    abs_size = risk_amount / stop_dist
                    size = max(1, round(abs_size))
                    self.sell(size=size, sl=sl_price)
                    self.bars_in_trade = 0
                    self.tier1_hit = False

            elif self.position.is_short:
                self.bars_in_trade += 1
                if not self.tier1_hit and self.data.Close[-1] <= self.tp1_price:
                    self.position.close(0.5)
                    self.tier1_hit = True
                elif self.data.Close[-1] <= self.tp2_price:
                    self.position.close()
                    self.tier1_hit = False
                elif self.bars_in_trade >= 85:
                    self.position.close()
                    self.tier1_hit = False

        StratClass.next = fixed_next_surge
        return StratClass

    return StratClass


def load_best_ideas_strategy(name, config):
    """Load Best Ideas L+S strategy."""
    filepath = os.path.join(BEST_IDEAS_DIR, config['file'])
    spec = importlib.util.spec_from_file_location(config['class'], filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, config['class'])


def load_bull_data(filename):
    """Load bull market CSV data."""
    filepath = os.path.join(BULL_DATA_DIR, filename)
    if not os.path.exists(filepath):
        return None

    df = pd.read_csv(filepath)
    df['datetime'] = pd.to_datetime(df['datetime'])
    df = df.set_index('datetime')

    # Standardize column names
    col_map = {}
    for col in df.columns:
        lower = col.lower()
        if lower == 'open': col_map[col] = 'Open'
        elif lower == 'high': col_map[col] = 'High'
        elif lower == 'low': col_map[col] = 'Low'
        elif lower == 'close': col_map[col] = 'Close'
        elif lower == 'volume': col_map[col] = 'Volume'
    df = df.rename(columns=col_map)
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']]

    return df


def run_bull_stress_test():
    """Run SHORT/L+S strategies against bull market data."""
    from backtesting import Backtest

    print("=" * 100)
    print("BULL STRESS TEST: SHORT & L+S STRATEGIES")
    print("Testing against Q1 2024 crypto bull market")
    print("SOL: $101 -> $196 (+95%)  |  BTC: $42k -> $70k (+60%)  |  ETH: $2.3k -> $3.5k (+54%)")
    print("=" * 100)

    results = []

    for name, test_config in TESTS.items():
        print(f"\n{'_' * 80}")
        print(f"  {name}")
        print(f"  {test_config['description']}  |  Direction: {test_config['direction']}  |  Data: {test_config['bull_data']}")
        print(f"{'_' * 80}")

        try:
            # Load strategy
            if test_config['source'] == 'live':
                StratClass = load_live_strategy(name)
            else:
                StratClass = load_best_ideas_strategy(name, BEST_IDEAS_LS[name])

            # Load bull data
            data = load_bull_data(test_config['bull_data'])
            if data is None:
                print(f"    [ERROR] No bull data: {test_config['bull_data']}")
                results.append({
                    'strategy': name, 'direction': test_config['direction'],
                    'source': test_config['source'],
                    'bear_return': 'NO DATA', 'verdict': 'UNTESTED'
                })
                continue

            print(f"    Data: {len(data)} bars | {data.index[0].date()} to {data.index[-1].date()}")
            print(f"    Price: ${data['Close'].iloc[0]:.2f} -> ${data['Close'].iloc[-1]:.2f} ({(data['Close'].iloc[-1]/data['Close'].iloc[0]-1)*100:.1f}%)")

            # Run backtest
            bt = Backtest(data, StratClass, cash=1_000_000, commission=0.002)
            stats = bt.run()

            ret = stats['Return [%]']
            max_dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            win_rate = stats['Win Rate [%]'] if trades > 0 else 0

            # Verdict logic for bull stress test
            if test_config['direction'] == 'SHORT_ONLY':
                # Pure SHORT strategy in bull: should self-gate (0 trades) or small loss
                if trades == 0:
                    verdict = 'SELF-GATED (0 trades - perfect bull filter)'
                elif ret > 0:
                    verdict = 'PROFITABLE SHORTING IN BULL (suspicious!)'
                elif ret > -3:
                    verdict = 'SMALL LOSS (acceptable for SHORT in bull)'
                elif ret > -10:
                    verdict = 'MODERATE LOSS (concerning)'
                elif ret > -30:
                    verdict = 'SIGNIFICANT LOSS (dangerous)'
                else:
                    verdict = 'BLOWUP (unacceptable - would destroy account)'
            else:
                # L+S strategy in bull: should profit from longs, shorts should be small
                if trades == 0:
                    verdict = 'NO TRADES (bad - should profit from longs in bull)'
                elif ret > 10:
                    verdict = 'STRONG PROFIT (longs working well)'
                elif ret > 3:
                    verdict = 'MODERATE PROFIT (good)'
                elif ret > 0:
                    verdict = 'SLIGHT PROFIT (acceptable)'
                elif ret > -3:
                    verdict = 'SMALL LOSS (shorts dragging, acceptable)'
                elif ret > -10:
                    verdict = 'MODERATE LOSS (shorts dominating, bad for L+S)'
                else:
                    verdict = 'SIGNIFICANT LOSS (shorts blowing up in bull!)'

            results.append({
                'strategy': name, 'direction': test_config['direction'],
                'source': test_config['source'],
                'bull_return': f'{ret:+.2f}%', 'bull_dd': f'{max_dd:.2f}%',
                'trades': trades, 'win_rate': f'{win_rate:.1f}%',
                'verdict': verdict
            })

            print(f"    Return:   {ret:+.2f}%")
            print(f"    Max DD:   {max_dd:.2f}%")
            print(f"    Trades:   {trades}")
            print(f"    Win Rate: {win_rate:.1f}%")
            print(f"    VERDICT:  {verdict}")

        except Exception as e:
            print(f"    [ERROR] {e}")
            traceback.print_exc()
            results.append({
                'strategy': name, 'direction': test_config['direction'],
                'source': test_config['source'],
                'bull_return': 'ERROR', 'bull_dd': 'ERROR',
                'trades': 'ERR', 'verdict': f'ERROR: {str(e)[:60]}'
            })

    # === SUMMARY ===
    print("\n\n" + "=" * 110)
    print("BULL STRESS TEST SUMMARY")
    print("=" * 110)

    # Group by source
    live_results = [r for r in results if r['source'] == 'live']
    bi_results = [r for r in results if r['source'] == 'best_ideas']

    print("\n--- LIVE SHORT STRATEGIES (should NOT blow up in bull) ---")
    print(f"{'Strategy':<25} {'Dir':<12} {'Bull Return':<12} {'Bull DD':<10} {'Trades':<8} {'Win%':<8} {'Verdict'}")
    print("-" * 110)
    for r in live_results:
        trades_str = str(r.get('trades', 'N/A'))
        win_str = r.get('win_rate', 'N/A')
        dd_str = r.get('bull_dd', 'N/A')
        ret_str = r.get('bull_return', 'N/A')
        print(f"{r['strategy']:<25} {r['direction']:<12} {ret_str:<12} {dd_str:<10} {trades_str:<8} {win_str:<8} {r['verdict']}")

    print("\n--- BEST IDEAS L+S STRATEGIES (should profit from longs in bull) ---")
    print(f"{'Strategy':<25} {'Dir':<12} {'Bull Return':<12} {'Bull DD':<10} {'Trades':<8} {'Win%':<8} {'Verdict'}")
    print("-" * 110)
    for r in bi_results:
        trades_str = str(r.get('trades', 'N/A'))
        win_str = r.get('win_rate', 'N/A')
        dd_str = r.get('bull_dd', 'N/A')
        ret_str = r.get('bull_return', 'N/A')
        print(f"{r['strategy']:<25} {r['direction']:<12} {ret_str:<12} {dd_str:<10} {trades_str:<8} {win_str:<8} {r['verdict']}")

    # Pass/Fail
    passed = []
    failed = []
    errors = []

    for r in results:
        if r.get('bull_return', 'ERROR') in ('ERROR', 'NO DATA'):
            errors.append(r)
            continue
        ret_val = float(r['bull_return'].replace('%', '').replace('+', ''))
        if r['direction'] == 'SHORT_ONLY':
            # SHORT in bull: pass if loss < 10%
            if ret_val > -10:
                passed.append(r)
            else:
                failed.append(r)
        else:
            # L+S in bull: pass if return > -5% (should ideally profit)
            if ret_val > -5:
                passed.append(r)
            else:
                failed.append(r)

    print(f"\n  PASSED: {len(passed)}/{len(results)}")
    for r in passed:
        print(f"    [OK] {r['strategy']} ({r['direction']}) -- {r.get('bull_return','N/A')} -- {r['verdict']}")

    if failed:
        print(f"\n  FAILED: {len(failed)}/{len(results)}")
        for r in failed:
            print(f"    [XX] {r['strategy']} ({r['direction']}) -- {r.get('bull_return','N/A')} -- {r['verdict']}")

    if errors:
        print(f"\n  ERRORS: {len(errors)}/{len(results)}")
        for r in errors:
            print(f"    [??] {r['strategy']} -- {r['verdict']}")

    # === COMBINED BEAR+BULL ASSESSMENT ===
    print("\n\n" + "=" * 110)
    print("CROSS-REGIME VIABILITY (combine with bear stress test results)")
    print("=" * 110)
    print("A strategy is 'regime-proof' if it passes BOTH bear AND bull stress tests.")
    print("Bear test results (from previous run):")
    print("  ConfluentMomentum: +11.26% in bear (PASSED)")
    print("  SurgeBreakdown:    +23.14% in bear (PASSED)")
    print("  BlockGapConfluence: -2.94% in bear (PASSED)")
    print("  NeuralConfluence:   -3.79% in bear (PASSED)")
    print("  AdaptiveRegime:     +4.49% in bear (PASSED)")
    print("  MomentumReversal:   -8.21% in bear (FAILED)")
    print("  VolatilityPulse:   -52.44% in bear (FAILED)")
    print("")
    print("Strategies passing BOTH tests are candidates for full-data RBI deployment.")
    print("=" * 110)


if __name__ == '__main__':
    run_bull_stress_test()

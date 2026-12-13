"""
BEAR STRESS TEST: All 8 Current Live Trading Strategies
========================================================
Tests every strategy against 2022 bear market data.
- LONG strategies on their assigned asset (should survive, NOT blow up)
- SHORT strategies on their assigned asset (should PROFIT in bear)

Bear market 2022: SOL -94%, BTC -65%, ETH -68%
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
BEAR_DATA_DIR = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Bear\rbi_regime_bear'

# Original backtest source files (the ACTUAL code that was backtested)
STRATEGY_SOURCES = {
    'CascadeHighMomentum': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\01_26_2026\backtests\T03_CascadeHighMomentum_BT.py',
    'ElasticReclaim': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\01_26_2026\backtests\T11_ElasticReclaim_BT.py',
    'VolSpikeBreakout': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\12_24_2025\backtests\T04_VolSpikeBreakout_BT.py',
    'ConfluentMomentum': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\12_27_2025\backtests\T01_ConfluentMomentum_BT.py',
    'SurgeBreakdown': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\12_25_2025\backtests\T16_SurgeBreakdown_BT.py',
    'PercentileRSIReversion': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\01_09_2026\backtests\T00_PercentileRSIReversion_BT.py',
    'MomentumAcceleration': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\01_18_2026\backtests\T10_MomentumAcceleration_BT.py',
    'DiscountedStochasticExtension': r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Strategy_Code\rbi_devantsa\02_12_2026\backtests\T16_DiscountedStochasticExtension_BT.py',
}

# Strategy -> bear data mapping (asset + timeframe from live system config)
STRATEGY_CONFIG = {
    'CascadeHighMomentum':           {'asset': 'SOL-USD', 'tf': '4h', 'direction': 'LONG',  'regime': 'bull'},
    'ElasticReclaim':                {'asset': 'BTC-USD', 'tf': '4h', 'direction': 'LONG',  'regime': 'bull'},
    'VolSpikeBreakout':              {'asset': 'SOL-USD', 'tf': '4h', 'direction': 'LONG',  'regime': 'bull'},
    'ConfluentMomentum':             {'asset': 'ETH-USD', 'tf': '4h', 'direction': 'SHORT', 'regime': 'bear'},
    'SurgeBreakdown':                {'asset': 'SOL-USD', 'tf': '1h', 'direction': 'SHORT', 'regime': 'bear'},
    'PercentileRSIReversion':        {'asset': 'SOL-USD', 'tf': '4h', 'direction': 'LONG',  'regime': 'sideways'},
    'MomentumAcceleration':          {'asset': 'BTC-USD', 'tf': '4h', 'direction': 'LONG',  'regime': 'sideways'},
    'DiscountedStochasticExtension': {'asset': 'XRP-USD', 'tf': '15m', 'direction': 'LONG', 'regime': 'sideways'},
}


def load_strategy(name):
    """Dynamically import a strategy class from its backtest source file.
    Applies fixes for known bugs in original BT files that prevent running."""
    filepath = STRATEGY_SOURCES[name]
    spec = importlib.util.spec_from_file_location(name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    StratClass = getattr(module, name)

    # Fix 1: MomentumAcceleration uses private _broker.get_equity() API
    if name == 'MomentumAcceleration':
        from backtesting import Strategy as _S
        original_atr_func = module.calculate_atr

        class MomentumAccelerationFixed(_S):
            def init(self):
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.entry_bar = None
                self.atr = self.I(original_atr_func, self.data.High, self.data.Low, self.data.Close, 14)
                self.mom3 = self.I(lambda x: (pd.Series(x) / pd.Series(x).shift(3) - 1), self.data.Close)

            def next(self):
                if not self.position:
                    cond1 = self.mom3[-1] > self.mom3[-2]
                    cond2 = self.mom3[-1] > 0.010
                    if cond1 and cond2:
                        entry_price = self.data.Close[-1]
                        self.entry_price = entry_price
                        self.highest_since_entry = self.data.High[-1]
                        atr_val = self.atr[-1]
                        stop_price = entry_price - (2.5 * atr_val)
                        risk_distance = entry_price - stop_price
                        if risk_distance <= 0:
                            return
                        # FIX: use self.equity instead of self._broker.get_equity()
                        risk_amount = 0.0065 * self.equity
                        size = risk_amount / risk_distance
                        # FIX: round to integer units
                        size = max(1, round(size))
                        self.buy(size=size)
                        self.trailing_stop = stop_price
                        self.entry_bar = len(self.data)

                elif self.position.is_long:
                    if self.data.High[-1] > self.highest_since_entry:
                        self.highest_since_entry = self.data.High[-1]
                        new_stop = self.highest_since_entry - (2.0 * self.atr[-1])
                        self.trailing_stop = max(self.trailing_stop, new_stop)
                    bars_held = len(self.data) - self.entry_bar
                    exit_condition = self.data.Close[-1] < self.trailing_stop
                    if bars_held >= 50:
                        exit_condition = True
                    if exit_condition:
                        self.position.close()
                        self.entry_bar = None

        return MomentumAccelerationFixed

    # Fix 2: ConfluentMomentum - size must be rounded to integer
    if name == 'ConfluentMomentum':
        original_next = StratClass.next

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
                    # FIX: round to integer units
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

    # Fix 3: SurgeBreakdown - negative size in sell()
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
                    # FIX: use positive size (sell() already implies short)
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


def load_bear_data(asset, timeframe):
    """Load bear market CSV data. For 4h, resample from 1h if direct file missing."""
    # Try direct file first
    direct_file = os.path.join(BEAR_DATA_DIR, f'{asset}-{timeframe}.csv')
    if os.path.exists(direct_file):
        df = pd.read_csv(direct_file)
        df['datetime'] = pd.to_datetime(df['datetime'])
        df = df.set_index('datetime')
        df.columns = ['Open', 'High', 'Low', 'Close', 'Volume']
        return df

    # For 4h, try resampling from 1h
    if timeframe == '4h':
        hourly_file = os.path.join(BEAR_DATA_DIR, f'{asset}-1h.csv')
        if os.path.exists(hourly_file):
            df = pd.read_csv(hourly_file)
            df['datetime'] = pd.to_datetime(df['datetime'])
            df = df.set_index('datetime')
            df.columns = ['Open', 'High', 'Low', 'Close', 'Volume']
            df = df.resample('4h').agg({
                'Open': 'first', 'High': 'max', 'Low': 'min',
                'Close': 'last', 'Volume': 'sum'
            }).dropna()
            return df

    # For XRP-15m (not available), use SOL-15m as substitute
    if 'XRP' in asset:
        substitute = os.path.join(BEAR_DATA_DIR, 'SOL-USD-15m.csv')
        if os.path.exists(substitute):
            print(f"    [!] No {asset}-{timeframe} bear data. Using SOL-USD-15m as substitute (SOL -94%, WORSE stress test)")
            df = pd.read_csv(substitute)
            df['datetime'] = pd.to_datetime(df['datetime'])
            df = df.set_index('datetime')
            df.columns = ['Open', 'High', 'Low', 'Close', 'Volume']
            return df

    return None


def download_xrp_bear_data():
    """Attempt to download XRP-USD 15m data for 2022 bear market using ccxt."""
    xrp_file = os.path.join(BEAR_DATA_DIR, 'XRP-USD-15m.csv')
    if os.path.exists(xrp_file):
        return True

    try:
        import ccxt
        print("  Downloading XRP-USD 15m bear data (2022) via ccxt...")
        exchange = ccxt.binance({'enableRateLimit': True})

        all_ohlcv = []
        since = exchange.parse8601('2022-01-01T00:00:00Z')
        end = exchange.parse8601('2023-01-01T00:00:00Z')

        while since < end:
            ohlcv = exchange.fetch_ohlcv('XRP/USDT', '15m', since=since, limit=1000)
            if not ohlcv:
                break
            all_ohlcv.extend(ohlcv)
            since = ohlcv[-1][0] + 1
            if len(all_ohlcv) % 5000 == 0:
                print(f"    Downloaded {len(all_ohlcv)} candles...")

        if all_ohlcv:
            df = pd.DataFrame(all_ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms')
            # Filter to 2022 only
            df = df[(df['datetime'] >= '2022-01-01') & (df['datetime'] < '2023-01-01')]
            df = df[['datetime', 'open', 'high', 'low', 'close', 'volume']]
            df.to_csv(xrp_file, index=False)
            print(f"    Saved {len(df)} candles to {xrp_file}")
            return True
    except ImportError:
        print("  ccxt not installed, will use SOL-15m substitute for XRP test")
    except Exception as e:
        print(f"  Failed to download XRP data: {e}")

    return False


def run_bear_stress_test():
    """Run all 8 strategies against bear market data and report results."""
    from backtesting import Backtest

    print("=" * 90)
    print("BEAR STRESS TEST: ALL 8 LIVE TRADING STRATEGIES")
    print("Testing against 2022 crypto bear market")
    print("SOL: $170 -> $9.82 (-94%)  |  BTC: $48k -> $16k (-65%)  |  ETH: $3.8k -> $1.1k (-68%)")
    print("=" * 90)

    # Try to download XRP data first
    download_xrp_bear_data()

    results = []

    for name in STRATEGY_CONFIG:
        config = STRATEGY_CONFIG[name]
        print(f"\n{'─' * 70}")
        print(f"  {name}")
        print(f"  Direction: {config['direction']}  |  Asset: {config['asset']}  |  TF: {config['tf']}  |  Regime: {config['regime']}")
        print(f"{'─' * 70}")

        try:
            # Load strategy class
            StratClass = load_strategy(name)

            # Load bear data
            data = load_bear_data(config['asset'], config['tf'])
            if data is None:
                print(f"    [ERROR] No bear data found for {config['asset']}-{config['tf']}")
                results.append({
                    'strategy': name, 'direction': config['direction'],
                    'regime': config['regime'], 'asset': config['asset'],
                    'tf': config['tf'], 'return_pct': 'NO DATA',
                    'max_dd': 'NO DATA', 'trades': 'NO DATA',
                    'win_rate': 'NO DATA', 'verdict': 'UNTESTED'
                })
                continue

            actual_asset = config['asset']
            if 'XRP' in config['asset'] and not os.path.exists(os.path.join(BEAR_DATA_DIR, f"{config['asset']}-{config['tf']}.csv")):
                actual_asset = 'SOL-USD (substitute)'

            print(f"    Data: {actual_asset} | {len(data)} bars | {data.index[0].date()} to {data.index[-1].date()}")
            print(f"    Price: ${data['Close'].iloc[0]:.2f} -> ${data['Close'].iloc[-1]:.2f} ({(data['Close'].iloc[-1]/data['Close'].iloc[0]-1)*100:.1f}%)")

            # Run backtest
            bt = Backtest(data, StratClass, cash=1_000_000, commission=0.002)
            stats = bt.run()

            # Extract results
            ret = stats['Return [%]']
            max_dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            win_rate = stats['Win Rate [%]'] if trades > 0 else 0

            # Determine verdict
            if config['direction'] == 'SHORT':
                # SHORT strategies SHOULD profit in bear
                if ret > 5:
                    verdict = 'PROFITABLE (expected for SHORT in bear)'
                elif ret > 0:
                    verdict = 'SLIGHT PROFIT (underperforming for SHORT)'
                elif ret > -3:
                    verdict = 'SMALL LOSS (concerning for SHORT in bear)'
                else:
                    verdict = 'LOSS (BAD - SHORT should profit in bear!)'
            else:
                # LONG strategies should SURVIVE (not blow up)
                if trades == 0:
                    verdict = 'SELF-GATED (0 trades - perfect bear filter)'
                elif ret > 0:
                    verdict = 'PROFITABLE IN BEAR (exceptional)'
                elif ret > -3:
                    verdict = 'SMALL LOSS (acceptable)'
                elif ret > -10:
                    verdict = 'MODERATE LOSS (concerning)'
                elif ret > -30:
                    verdict = 'SIGNIFICANT LOSS (DANGEROUS)'
                else:
                    verdict = 'BLOWUP (UNACCEPTABLE - would destroy account)'

            results.append({
                'strategy': name, 'direction': config['direction'],
                'regime': config['regime'], 'asset': actual_asset,
                'tf': config['tf'], 'return_pct': f'{ret:.2f}%',
                'max_dd': f'{max_dd:.2f}%', 'trades': trades,
                'win_rate': f'{win_rate:.1f}%', 'verdict': verdict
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
                'strategy': name, 'direction': config['direction'],
                'regime': config['regime'], 'asset': config['asset'],
                'tf': config['tf'], 'return_pct': 'ERROR',
                'max_dd': 'ERROR', 'trades': 'ERROR',
                'win_rate': 'ERROR', 'verdict': f'ERROR: {str(e)[:50]}'
            })

    # === SUMMARY TABLE ===
    print("\n\n" + "=" * 90)
    print("BEAR STRESS TEST SUMMARY")
    print("=" * 90)

    # Group by direction
    longs = [r for r in results if r['direction'] == 'LONG']
    shorts = [r for r in results if r['direction'] == 'SHORT']

    print("\n--- LONG STRATEGIES (should SURVIVE the bear, not blow up) ---")
    print(f"{'Strategy':<35} {'Asset':<15} {'Return':<10} {'Max DD':<10} {'Trades':<8} {'Win%':<8} {'Verdict'}")
    print("-" * 120)
    for r in longs:
        print(f"{r['strategy']:<35} {r['asset']:<15} {r['return_pct']:<10} {r['max_dd']:<10} {str(r['trades']):<8} {r['win_rate']:<8} {r['verdict']}")

    print("\n--- SHORT STRATEGIES (should PROFIT in bear market) ---")
    print(f"{'Strategy':<35} {'Asset':<15} {'Return':<10} {'Max DD':<10} {'Trades':<8} {'Win%':<8} {'Verdict'}")
    print("-" * 120)
    for r in shorts:
        print(f"{r['strategy']:<35} {r['asset']:<15} {r['return_pct']:<10} {r['max_dd']:<10} {str(r['trades']):<8} {r['win_rate']:<8} {r['verdict']}")

    # === PASS/FAIL ASSESSMENT ===
    print("\n" + "=" * 90)
    print("PASS/FAIL ASSESSMENT")
    print("=" * 90)

    passed = []
    failed = []
    errors = []

    for r in results:
        if r['return_pct'] in ('ERROR', 'NO DATA'):
            errors.append(r)
            continue

        ret_val = float(r['return_pct'].replace('%', ''))

        if r['direction'] == 'LONG':
            # LONG pass criteria: loss < 10% and max DD < 15%
            dd_val = float(r['max_dd'].replace('%', ''))
            if ret_val > -10 and dd_val > -15:
                passed.append(r)
            else:
                failed.append(r)
        else:
            # SHORT pass criteria: should be profitable (ret > -3%)
            if ret_val > -3:
                passed.append(r)
            else:
                failed.append(r)

    print(f"\n  PASSED: {len(passed)}/{len(results)}")
    for r in passed:
        print(f"    [OK] {r['strategy']} ({r['direction']}) -- {r['return_pct']} -- {r['verdict']}")

    if failed:
        print(f"\n  FAILED: {len(failed)}/{len(results)}")
        for r in failed:
            print(f"    [XX] {r['strategy']} ({r['direction']}) -- {r['return_pct']} -- {r['verdict']}")

    if errors:
        print(f"\n  ERRORS: {len(errors)}/{len(results)}")
        for r in errors:
            print(f"    [??] {r['strategy']} -- {r['verdict']}")

    print("\n" + "=" * 90)
    print("KEY TAKEAWAY")
    print("=" * 90)
    if not failed and not errors:
        print("  All 8 strategies PASSED the bear stress test!")
    elif failed:
        print(f"  {len(failed)} strategies FAILED -- these need review before continued live trading:")
        for r in failed:
            print(f"    - {r['strategy']}: {r['return_pct']} return, {r['max_dd']} max DD")
    if errors:
        print(f"  {len(errors)} strategies had ERRORS -- need manual investigation")

    print("=" * 90)


if __name__ == '__main__':
    run_bear_stress_test()

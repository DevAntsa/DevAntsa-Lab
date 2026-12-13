"""
CB89 smoke test — verify the live IV/RV scaler reproduces backtest outputs.

Loads the cached DVOL history (CB89_dvol_history.csv) and BTC daily closes,
runs the scaler over the historical window, and asserts the regime cell
shares match the p10/p90 boundary definitions within tolerance, plus
spot-checks the get_scaler() routing matches expected multipliers.

Run:
    python -m DevAntsa_Lab.live_trading.tests.test_cb89_scaler
"""
from __future__ import annotations
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from DevAntsa_Lab.live_trading.risk.cb89_scaler import (
    CB89Scaler, MEAN_REV_STRATEGIES,
    DEFAULT_IVRV_HIGH, DEFAULT_IVRV_LOW,
    DEFAULT_BOOST_MEAN_REV, DEFAULT_SUPPRESS_LONG,
)

DVOL_CSV = ROOT / 'DevAntsa_Lab' / 'RBI_Agents' / 'RBI_Regular' / 'Claude_RBI_results' / 'CB89_dvol_history.csv'
# Long-history BTC 4h sits in moon-dev-ai-agents (CB89 backtest source)
MOON_DEV = Path(r'C:\Users\user\MoneyGlich\moon-dev-ai-agents')
BTC_4H_CANDIDATES = [
    MOON_DEV / 'DevAntsa_Lab' / 'RBI_Agents' / 'RBI_FullData' / 'rbi_full_data' / 'BTC-USD-4h.csv',
    ROOT / 'DevAntsa_Lab' / 'RBI_Agents' / 'RBI_FullData' / 'rbi_full_data' / 'BTC-USD-4h.csv',
    ROOT / 'DevAntsa_Lab' / 'RBI_Agents' / 'RBI_Bull' / 'rbi_regime_bull_full' / 'BTC-USD-4h.csv',
]

TOLERANCE_FRACTION = 0.05  # 5% absolute tolerance on regime cell shares


def load_dvol() -> pd.DataFrame:
    df = pd.read_csv(DVOL_CSV)
    df['date'] = pd.to_datetime(df['date'], utc=True)
    return df.sort_values('date').reset_index(drop=True)


def load_btc_daily() -> pd.Series:
    btc_path = next((p for p in BTC_4H_CANDIDATES if p.exists()), None)
    if btc_path is None:
        raise FileNotFoundError(f'No BTC 4h csv. Tried: {[str(p) for p in BTC_4H_CANDIDATES]}')
    df = pd.read_csv(btc_path)
    df['datetime'] = pd.to_datetime(df['datetime'], utc=True)
    daily = df.set_index('datetime')['Close'].resample('1D').last().dropna()
    return daily


def main() -> int:
    print('CB89 smoke test — live scaler vs cached backtest data')
    print('=' * 60)

    dvol = load_dvol()
    btc_daily = load_btc_daily()
    print(f'Loaded {len(dvol)} DVOL points ({dvol["date"].iloc[0].date()} → {dvol["date"].iloc[-1].date()})')
    print(f'Loaded {len(btc_daily)} BTC daily closes ({btc_daily.index[0].date()} → {btc_daily.index[-1].date()})')

    scaler = CB89Scaler()

    # Compute IV/RV ratios across the full DVOL history (no look-ahead)
    rows = []
    for _, row in dvol.iterrows():
        date = row['date']
        iv = row['iv']
        closes = btc_daily.loc[btc_daily.index <= date]
        if len(closes) < 31:
            continue
        ratio = scaler.compute_iv_rv_ratio(iv, closes)
        if ratio is not None:
            rows.append({'date': date, 'iv': iv, 'ivrv': ratio})

    df = pd.DataFrame(rows)
    print(f'\nComputed {len(df)} IV/RV ratios over overlapping window')
    print(f'  Median: {df["ivrv"].median():.3f}')
    print(f'  p10:    {df["ivrv"].quantile(0.10):.3f}  (CB89_IVRV_LOW={DEFAULT_IVRV_LOW})')
    print(f'  p90:    {df["ivrv"].quantile(0.90):.3f}  (CB89_IVRV_HIGH={DEFAULT_IVRV_HIGH})')

    # Regime cell shares (boundaries at config thresholds)
    high = df[df['ivrv'] >= DEFAULT_IVRV_HIGH]
    low = df[df['ivrv'] <= DEFAULT_IVRV_LOW]
    high_share = len(high) / len(df)
    low_share = len(low) / len(df)
    print(f'\nRegime cells (computed live, threshold = config):')
    print(f'  high (≥{DEFAULT_IVRV_HIGH}): {len(high)} ({high_share*100:.2f}%)  expected ~10%')
    print(f'  low  (≤{DEFAULT_IVRV_LOW}): {len(low)} ({low_share*100:.2f}%)  expected ~10%')

    high_err = abs(high_share - 0.10)
    low_err = abs(low_share - 0.10)
    pass_high = high_err <= TOLERANCE_FRACTION
    pass_low = low_err <= TOLERANCE_FRACTION

    print(f'\nTolerance check (≤{TOLERANCE_FRACTION*100:.1f}%):')
    print(f'  high: |{high_share*100:.2f}% - 10.00%| = {high_err*100:.2f}%  {"PASS" if pass_high else "FAIL"}')
    print(f'  low:  |{low_share*100:.2f}% - 10.00%| = {low_err*100:.2f}%  {"PASS" if pass_low else "FAIL"}')

    # Spot-check get_scaler() routing
    print(f'\nMultiplier routing spot checks:')
    routing_results = []
    if len(high) > 0:
        sample = high.iloc[len(high) // 2]
        closes_at = btc_daily.loc[btc_daily.index <= sample['date']]
        for strat in ('DailyCCI', 'DonchianModern'):
            mult = scaler.get_scaler(strat, True, sample['iv'], closes_at)
            expected = DEFAULT_BOOST_MEAN_REV if strat in MEAN_REV_STRATEGIES else 1.0
            ok = abs(mult - expected) < 1e-6
            routing_results.append(ok)
            print(f'  HIGH ivrv={sample["ivrv"]:.2f} {strat:<20} LONG: x{mult:.3f} expected x{expected:.3f}  {"PASS" if ok else "FAIL"}')
    if len(low) > 0:
        sample = low.iloc[len(low) // 2]
        closes_at = btc_daily.loc[btc_daily.index <= sample['date']]
        for is_long, label in ((True, 'LONG'), (False, 'SHORT')):
            mult = scaler.get_scaler('DonchianModern', is_long, sample['iv'], closes_at)
            expected = DEFAULT_SUPPRESS_LONG if is_long else 1.0
            ok = abs(mult - expected) < 1e-6
            routing_results.append(ok)
            print(f'  LOW  ivrv={sample["ivrv"]:.2f} DonchianModern       {label:<5}: x{mult:.3f} expected x{expected:.3f}  {"PASS" if ok else "FAIL"}')

    overall = pass_high and pass_low and all(routing_results)
    print(f'\n{"=" * 60}')
    print(f'SMOKE TEST: {"PASS" if overall else "FAIL"}')
    return 0 if overall else 1


if __name__ == '__main__':
    sys.exit(main())

import pandas as pd
for sym in ['BTCUSDT', 'ETHUSDT', 'SOLUSDT']:
    f = pd.read_csv(f'funding_{sym}.csv', parse_dates=['timestamp'])
    print(f'{sym} FUNDING: {len(f)} rows, {f.timestamp.iloc[0]} to {f.timestamp.iloc[-1]}')
    print(f'  Rate range: [{f.fundingRate.min():.6f}, {f.fundingRate.max():.6f}], mean={f.fundingRate.mean():.6f}')
    print(f'  Frequency: ~{(f.timestamp.diff().dt.total_seconds().median()/3600):.0f}h')
    o = pd.read_csv(f'oi_{sym}.csv', parse_dates=['timestamp'])
    print(f'{sym} OI: {len(o)} rows, {o.timestamp.iloc[0]} to {o.timestamp.iloc[-1]}')
    print(f'  OI range: [{o.openInterest.min():.0f}, {o.openInterest.max():.0f}]')
    print(f'  Frequency: ~{(o.timestamp.diff().dt.total_seconds().median()/3600):.0f}h')
    print()

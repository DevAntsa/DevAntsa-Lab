import pandas as pd
f = pd.read_csv(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data\funding_SOLUSDT.csv', parse_dates=['timestamp'], nrows=3)
print('Funding tz:', f['timestamp'].dtype, f['timestamp'].iloc[0])
o = pd.read_csv(r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\SOL-USD-4h.csv', parse_dates=['datetime'], nrows=3)
print('OHLCV tz:', o['datetime'].dtype, o['datetime'].iloc[0])

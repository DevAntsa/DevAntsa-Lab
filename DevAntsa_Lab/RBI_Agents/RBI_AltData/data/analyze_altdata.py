import pandas as pd

DATA = 'C:/Users/user/MoneyGlich/DevAntsa-Lab/DevAntsa_Lab/RBI_Agents/RBI_AltData/data'

df = pd.read_csv(f'{DATA}/SOLUSDT_funding.csv')
print('=== SOL Funding Rate Stats ===')
print(df['funding_rate'].describe())
print(f'Pctiles: 1%={df["funding_rate"].quantile(0.01):.6f}, 5%={df["funding_rate"].quantile(0.05):.6f}, 10%={df["funding_rate"].quantile(0.10):.6f}')
print(f'Negative count: {(df["funding_rate"] < 0).sum()} / {len(df)} ({(df["funding_rate"] < 0).mean():.1%})')
print(f'< -0.01% (-0.0001): {(df["funding_rate"] < -0.0001).sum()}')
print(f'< -0.02% (-0.0002): {(df["funding_rate"] < -0.0002).sum()}')
print(f'< -0.05% (-0.0005): {(df["funding_rate"] < -0.0005).sum()}')

print()
ls = pd.read_csv(f'{DATA}/SOLUSDT_lsratio.csv')
ls['ls_ratio'] = ls['buy_ratio'] / ls['sell_ratio']
print('=== SOL L/S Ratio Stats ===')
print(ls['ls_ratio'].describe())
print(f'< 0.8: {(ls["ls_ratio"] < 0.8).sum()} ({(ls["ls_ratio"] < 0.8).mean():.1%})')
print(f'< 1.0: {(ls["ls_ratio"] < 1.0).sum()} ({(ls["ls_ratio"] < 1.0).mean():.1%})')

print()
oi = pd.read_csv(f'{DATA}/SOLUSDT_oi.csv')
print('=== SOL OI Stats ===')
print(oi['open_interest'].describe())
oi_chg = oi['open_interest'].pct_change()
print(f'Mean OI 4h change: {oi_chg.mean():.4%}')
rising = (oi_chg > 0)
consec3 = rising & rising.shift(1) & rising.shift(2)
print(f'3 consecutive OI rises: {consec3.sum()} ({consec3.mean():.1%})')

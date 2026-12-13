import pandas as pd
df = pd.read_csv(r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\SOL-USD-4h.csv')
df['datetime'] = pd.to_datetime(df['datetime'])
df = df.set_index('datetime')
sma200 = df['Close'].rolling(200).mean()
sma50 = df['Close'].rolling(50).mean()
ema25 = df['Close'].ewm(span=25, adjust=False).mean()
print('=== SOL 2025-Q4 to 2026 ===')
for month in ['2025-10','2025-11','2025-12','2026-01','2026-02']:
    m = df.loc[month]
    s200 = sma200.loc[month]
    s50 = sma50.loc[month]
    e25 = ema25.loc[month]
    above_sma200 = (m['Close'] > s200).mean() * 100
    sma50_above = (s50 > s200).mean() * 100
    print(f'{month}: Price {m["Close"].iloc[0]:.0f}-{m["Close"].iloc[-1]:.0f}, SMA200={s200.iloc[-1]:.0f}, SMA50={s50.iloc[-1]:.0f}, above_SMA200={above_sma200:.0f}%, SMA50>SMA200={sma50_above:.0f}%')
    prev_low = m['Low'].shift(1)
    prev_close = m['Close'].shift(1)
    elastic = (prev_low < e25.loc[month]) & (m['Close'] > prev_close) & (m['Close'] > e25.loc[month])
    gated = elastic & (m['Close'] > s200) & (s50 > s200)
    print(f'  Elastic signals: {elastic.sum()} raw, {gated.sum()} gated')

# Check swing structure in 2026
print('\n=== 2026 Price Action ===')
q = df.loc['2026']
print(f'2026 range: {q["Low"].min():.0f} - {q["High"].max():.0f}')
print(f'2026 open: {q["Open"].iloc[0]:.0f}, close: {q["Close"].iloc[-1]:.0f}')
print(f'Bars: {len(q)}')
# 20-bar swing lows/highs
for i in range(20, len(q)):
    sl = q['Low'].iloc[i-20:i].min()
    sh = q['High'].iloc[i-20:i].max()

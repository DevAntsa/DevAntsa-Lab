"""Collect BTC + ETH market cap data from CoinGecko, paginated by year."""
import requests
import pandas as pd
import time
import os
from datetime import datetime

OUT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'

def fetch_coin_chart(coin_id, from_ts, to_ts):
    url = f"https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart/range"
    params = {'vs_currency': 'usd', 'from': int(from_ts), 'to': int(to_ts)}
    resp = requests.get(url, params=params, timeout=30)
    if resp.status_code == 200:
        return resp.json()
    else:
        print(f"  ERROR {resp.status_code}: {resp.text[:200]}")
        return None

def collect_all():
    # Paginate by 365-day chunks
    periods = [
        (datetime(2021,1,1), datetime(2021,12,31)),
        (datetime(2022,1,1), datetime(2022,12,31)),
        (datetime(2023,1,1), datetime(2023,12,31)),
        (datetime(2024,1,1), datetime(2024,12,31)),
        (datetime(2025,1,1), datetime(2025,12,31)),
        (datetime(2026,1,1), datetime(2026,3,13)),
    ]

    all_data = {}
    for coin_id in ['bitcoin', 'ethereum']:
        print(f"\n=== {coin_id} ===")
        frames_cap = []
        frames_price = []

        for start, end in periods:
            from_ts = start.timestamp()
            to_ts = end.timestamp()
            print(f"  Fetching {start.date()} to {end.date()}...")
            data = fetch_coin_chart(coin_id, from_ts, to_ts)
            if data:
                caps = data.get('market_caps', [])
                prices = data.get('prices', [])
                if caps:
                    df_c = pd.DataFrame(caps, columns=['ts', 'market_cap'])
                    df_c['ts'] = pd.to_datetime(df_c['ts'], unit='ms')
                    frames_cap.append(df_c)
                if prices:
                    df_p = pd.DataFrame(prices, columns=['ts', 'price'])
                    df_p['ts'] = pd.to_datetime(df_p['ts'], unit='ms')
                    frames_price.append(df_p)
                print(f"    Got {len(caps)} cap points, {len(prices)} price points")
            time.sleep(1.2)

        if frames_cap and frames_price:
            cap_df = pd.concat(frames_cap).drop_duplicates('ts').set_index('ts').sort_index()
            price_df = pd.concat(frames_price).drop_duplicates('ts').set_index('ts').sort_index()
            combined = cap_df.join(price_df)
            all_data[coin_id] = combined
            print(f"  Total: {len(combined)} points from {combined.index[0].date()} to {combined.index[-1].date()}")

    if 'bitcoin' in all_data and 'ethereum' in all_data:
        btc = all_data['bitcoin']
        eth = all_data['ethereum']

        merged = pd.DataFrame()
        merged['btc_cap'] = btc['market_cap']
        merged['eth_cap'] = eth['market_cap']
        merged['btc_price'] = btc['price']
        merged['eth_price'] = eth['price']
        merged = merged.dropna()
        merged['total_cap_proxy'] = merged['btc_cap'] + merged['eth_cap']
        merged['btc_dominance'] = merged['btc_cap'] / merged['total_cap_proxy']
        merged['eth_btc_ratio'] = merged['eth_price'] / merged['btc_price']

        outpath = os.path.join(OUT_DIR, 'macro_crypto_daily.csv')
        merged.to_csv(outpath)
        print(f"\nSaved to {outpath}")
        print(f"  {len(merged)} rows from {merged.index[0].date()} to {merged.index[-1].date()}")
        print(f"  BTC dom: {merged['btc_dominance'].min()*100:.1f}%-{merged['btc_dominance'].max()*100:.1f}%")
        print(f"  ETH/BTC: {merged['eth_btc_ratio'].min():.4f}-{merged['eth_btc_ratio'].max():.4f}")
        print(f"  Total cap: ${merged['total_cap_proxy'].min()/1e12:.2f}T-${merged['total_cap_proxy'].max()/1e12:.2f}T")

if __name__ == "__main__":
    collect_all()

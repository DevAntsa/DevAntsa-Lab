"""Collect total crypto market cap + BTC dominance from CoinGecko for backtesting."""
import requests
import pandas as pd
import time
import os

OUT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'

def fetch_total_market_cap():
    """CoinGecko /global/market_cap_chart — total market cap daily since 2021."""
    # CoinGecko free API: /coins/bitcoin/market_chart for BTC dominance proxy
    # For total market cap: use /global/market_cap_chart?days=max (requires pro)
    # Alternative: fetch BTC + ETH + top coins market caps, or use /global endpoint

    # Simpler approach: fetch BTC price as market cap proxy (BTC drives 40-60% of total)
    # Plus we can compute BTC dominance from BTC vs ETH prices relative moves

    # Actually, let's use CoinGecko /coins/{id}/market_chart?vs_currency=usd&days=max
    # This gives us daily price + market cap for each coin

    all_data = {}

    for coin_id in ['bitcoin', 'ethereum']:
        print(f"Fetching {coin_id} market chart from CoinGecko...")
        # Max days for free API = 365. Need to paginate by year.
        # Actually free API gives full history with days=max but at daily resolution
        url = f"https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart"
        params = {
            'vs_currency': 'usd',
            'days': 'max',
            'interval': 'daily'
        }

        resp = requests.get(url, params=params, timeout=30)
        if resp.status_code == 200:
            data = resp.json()
            # market_caps: [[timestamp_ms, cap], ...]
            # total_volumes: [[timestamp_ms, vol], ...]
            caps = data.get('market_caps', [])
            prices = data.get('prices', [])

            df_caps = pd.DataFrame(caps, columns=['timestamp', 'market_cap'])
            df_caps['timestamp'] = pd.to_datetime(df_caps['timestamp'], unit='ms')
            df_caps = df_caps.set_index('timestamp')

            df_prices = pd.DataFrame(prices, columns=['timestamp', 'price'])
            df_prices['timestamp'] = pd.to_datetime(df_prices['timestamp'], unit='ms')
            df_prices = df_prices.set_index('timestamp')

            combined = df_caps.join(df_prices)
            all_data[coin_id] = combined

            print(f"  Got {len(combined)} daily points from {combined.index[0].date()} to {combined.index[-1].date()}")
            print(f"  Market cap range: ${combined['market_cap'].min()/1e9:.0f}B - ${combined['market_cap'].max()/1e9:.0f}B")
        else:
            print(f"  ERROR: {resp.status_code} - {resp.text[:200]}")

        time.sleep(1.5)  # Rate limit

    if 'bitcoin' in all_data and 'ethereum' in all_data:
        btc = all_data['bitcoin']
        eth = all_data['ethereum']

        # Total market cap proxy: BTC + ETH (covers ~65% of market)
        # True total would need more coins but this is a good proxy
        merged = pd.DataFrame()
        merged['btc_cap'] = btc['market_cap']
        merged['eth_cap'] = eth['market_cap']
        merged['btc_price'] = btc['price']
        merged['eth_price'] = eth['price']
        merged['total_cap_proxy'] = merged['btc_cap'] + merged['eth_cap']
        merged['btc_dominance'] = merged['btc_cap'] / merged['total_cap_proxy']
        merged['eth_btc_ratio'] = merged['eth_price'] / merged['btc_price']

        # Filter to 2021+
        merged = merged[merged.index >= '2021-01-01']
        merged = merged.dropna()

        outpath = os.path.join(OUT_DIR, 'macro_crypto_daily.csv')
        merged.to_csv(outpath)
        print(f"\nSaved to {outpath}")
        print(f"  {len(merged)} daily rows from {merged.index[0].date()} to {merged.index[-1].date()}")
        print(f"  BTC dominance range: {merged['btc_dominance'].min()*100:.1f}% - {merged['btc_dominance'].max()*100:.1f}%")
        print(f"  ETH/BTC ratio range: {merged['eth_btc_ratio'].min():.4f} - {merged['eth_btc_ratio'].max():.4f}")
        print(f"  Total cap proxy range: ${merged['total_cap_proxy'].min()/1e12:.2f}T - ${merged['total_cap_proxy'].max()/1e12:.2f}T")

        return merged

    return None


if __name__ == "__main__":
    fetch_total_market_cap()

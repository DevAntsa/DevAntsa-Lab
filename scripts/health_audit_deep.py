"""
Production deep health audit — runs daily via cron on Hetzner.

Purpose: catch silent failures that /pulse misses.
  - Strategy data dependencies (FNG file, on-chain feed, funding API)
  - File deployment gaps (jitter module, executor sync)
  - Latent code bugs (signature mismatches, RangeIndex issues)
  - Backup file presence
  - Server clock drift

Exit codes:
  0 = all PASS or only WARNs
  1 = at least 1 FAIL

Telegram behavior:
  - Send alert if any FAIL OR if --weekly flag is set (Sundays)
  - Otherwise silent

Cron entry (run daily at 06:00 UTC):
  0 6 * * * cd /root/trading && /root/miniconda3/envs/tflow/bin/python \
       /root/trading/scripts/health_audit_deep.py >> /var/log/health_audit.log 2>&1
"""
from __future__ import annotations
import sys, os, json, datetime, glob, argparse, traceback

sys.path.insert(0, '/root/trading')
from dotenv import load_dotenv
load_dotenv('/root/trading/.env')

PASSES, FAILS, WARNS = [], [], []

def OK(msg): PASSES.append(msg)
def F(msg): FAILS.append(msg)
def W(msg): WARNS.append(msg)


def run_audit():
    """Run all audit checks. Mutates module-level PASSES/FAILS/WARNS."""

    # 1. Bybit API + equity
    try:
        from DevAntsa_Lab.live_trading.execution import create_executor
        e = create_executor()
        eq = e.get_equity()
        OK(f'Bybit equity: ${eq:,.2f}')
    except Exception as ex:
        F(f'Bybit equity fetch: {ex}')
        e = None

    # 2. v15 strategies real-data
    if e is not None:
        try:
            from DevAntsa_Lab.live_trading.engine.signal_engine import SignalEngine
            se = SignalEngine(data_fetcher=e)
            v15_strats = [s for s in se.strategies
                          if s.name.startswith(('CB_S', 'CB97', 'CB49'))]
            for s in v15_strats:
                try:
                    df = e.get_ohlcv(s.assets[0], s.timeframe, limit=s.min_bars)
                    out = s.compute_indicators(df.copy())
                    n_atr = (out['ATR'].notna().sum()
                             if 'ATR' in out.columns else 0)
                    if n_atr <= 50:
                        W(f'{s.name}: only {n_atr} valid ATR bars')
                except Exception as ex:
                    F(f'{s.name}.compute_indicators: {type(ex).__name__}: {ex}')
            OK(f'v15 strategies registered: {len(v15_strats)}')

            # 2b. SMC Pullback v1 strategies (gated by master flag)
            try:
                from DevAntsa_Lab.live_trading import config as cfg
                if getattr(cfg, 'SMC_PULLBACK_V1_ENABLED', False):
                    smc_strats = [s for s in se.strategies if 'Pullback' in s.name]
                    for s in smc_strats:
                        try:
                            df = e.get_ohlcv(s.assets[0], s.timeframe, limit=s.min_bars)
                            out = s.compute_indicators(df.copy())
                            n_atr = (out['ATR'].notna().sum()
                                     if 'ATR' in out.columns else 0)
                            if n_atr <= 50:
                                W(f'{s.name}: only {n_atr} valid ATR bars')
                        except Exception as ex2:
                            F(f'{s.name}.compute_indicators: {type(ex2).__name__}: {ex2}')
                    enabled = [
                        ('SOL', getattr(cfg, 'SMC_BULL_SOL_ENABLED', False)),
                        ('ETH', getattr(cfg, 'SMC_BEAR_ETH_ENABLED', False)),
                        ('BTC', getattr(cfg, 'SMC_BULL_BTC_ENABLED', False)),
                    ]
                    expected = sum(1 for _, v in enabled if v)
                    if len(smc_strats) != expected:
                        F(f'SMC count mismatch: {len(smc_strats)} registered vs {expected} expected by flags')
                    else:
                        active = [n for n, v in enabled if v]
                        phase = ('Phase 2 full' if expected == 3
                                 else f'Phase 1 ({",".join(active)})' if expected == 1
                                 else f'partial ({",".join(active)})')
                        OK(f'SMC strategies: {len(smc_strats)} registered, {phase}')
                else:
                    OK('SMC strategies: master flag OFF (no SMC active)')
            except Exception as ex2:
                F(f'SMC strategy check: {ex2}')
        except Exception as ex:
            F(f'SignalEngine load: {ex}')

    # 3. FNG history file
    fng_path = '/root/trading/DevAntsa_Lab/live_trading/data/fng_history.csv'
    if os.path.exists(fng_path):
        try:
            import pandas as pd
            fng = pd.read_csv(fng_path, parse_dates=['date'])
            latest = pd.Timestamp(fng['date'].max())
            if latest.tzinfo is None:
                latest = latest.tz_localize('UTC')
            age_days = (datetime.datetime.now(datetime.timezone.utc)
                        - latest.to_pydatetime()).days
            if age_days <= 2:
                OK(f'FNG file: {len(fng)} rows, latest {latest.date()}')
            else:
                W(f'FNG file STALE: latest {latest.date()}, age {age_days}d')
        except Exception as ex:
            F(f'FNG file load: {ex}')
    else:
        F(f'FNG file MISSING: {fng_path} — CB49 silent failure')

    # 4. OnChain feed
    try:
        from DevAntsa_Lab.live_trading.data_feeds.onchain_metrics import OnChainMetrics
        feed = OnChainMetrics()
        for m in ['aa', 'tx_count', 'hash_rate', 'mempool', 'tx_fees', 'dex_total']:
            try:
                s = feed.get_metric_history(m, force_refresh=False)
                if len(s) <= 60:
                    W(f'OnChain {m}: only {len(s)} days')
            except Exception as ex:
                F(f'OnChain {m}: {ex}')
        OK(f'OnChain metrics check complete')
    except Exception as ex:
        F(f'OnChain feed module: {ex}')

    # 5. DVOL feed (informational, CB89 OFF)
    try:
        from DevAntsa_Lab.live_trading.data_feeds.deribit_dvol import DeribitDVOL
        latest = DeribitDVOL().get_latest()
        if latest:
            age_h = (datetime.datetime.now(datetime.timezone.utc)
                     - latest.timestamp).total_seconds() / 3600
            if age_h < 18:
                OK(f'DVOL: {latest.iv_close:.2f}%, age {age_h:.1f}h')
            else:
                W(f'DVOL stale: age {age_h:.1f}h')
        else:
            W(f'DVOL feed returned None')
    except Exception as ex:
        W(f'DVOL feed (informational): {ex}')

    # 6. Funding history
    if e is not None:
        try:
            btc_fund = e.get_funding_history('BTCUSDT', limit=10)
            eth_fund = e.get_funding_history('ETHUSDT', limit=10)
            if len(btc_fund) >= 5 and len(eth_fund) >= 5:
                OK(f'Funding history: BTC {len(btc_fund)} / ETH {len(eth_fund)}')
            else:
                F(f'Insufficient funding: BTC={len(btc_fund)} ETH={len(eth_fund)}')
        except Exception as ex:
            F(f'Funding fetch: {ex}')

    # 6b. Liq data local-backup freshness
    # Marker file is touched by sync_liq_data.bat on the user's Windows
    # machine after a successful pull. WARN if >9 days, FAIL if missing.
    marker = '/root/trading/DevAntsa_Lab/live_trading/data/local_sync_marker.txt'
    if os.path.exists(marker):
        try:
            with open(marker) as f:
                ts_str = f.read().strip()
            ts = datetime.datetime.strptime(ts_str, '%Y-%m-%d %H:%M:%S UTC').replace(
                tzinfo=datetime.timezone.utc)
            age_days = (datetime.datetime.now(datetime.timezone.utc) - ts).days
            if age_days <= 9:
                OK(f'Liq local backup: synced {age_days}d ago ({ts_str})')
            else:
                W(f'Liq local backup STALE: {age_days}d old (>9d threshold) — run sync_liq_data.bat')
        except Exception as ex:
            W(f'Liq local backup marker unreadable: {ex}')
    else:
        W(f'Liq local backup marker MISSING — sync_liq_data.bat never ran (or marker deleted)')

    # 7. Backup files (revert paths)
    for b in [
        '/root/trading/DevAntsa_Lab/live_trading/config.py.pre_v15_flip',
        '/root/trading/DevAntsa_Lab/live_trading/config.py.pre_cb49',
        '/root/trading/DevAntsa_Lab/live_trading/config.py.pre_be28_scaler',
        '/root/trading/DevAntsa_Lab/live_trading/config.py.pre_smc_v1_flip',
        '/root/trading/DevAntsa_Lab/live_trading/config.py.pre_smc_phase2_flip',
    ]:
        if not os.path.exists(b):
            F(f'Backup MISSING: {os.path.basename(b)}')
    OK(f'Backup files check complete')

    # 8. Critical env vars
    for env in ['BYBIT_API_KEY', 'BYBIT_API_SECRET',
                'TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID']:
        if not (os.getenv(env, '') and len(os.getenv(env, '')) > 5):
            F(f'Env MISSING: {env}')

    # 9. State persistence
    try:
        with open('/root/trading/DevAntsa_Lab/live_trading/data/state.json') as f:
            s = json.load(f)
        saved_at = s.get('saved_at', '')
        if saved_at:
            saved_dt = datetime.datetime.fromisoformat(saved_at.replace('Z', '+00:00'))
            age_min = ((datetime.datetime.now(datetime.timezone.utc) - saved_dt)
                       .total_seconds() / 60)
            if age_min > 300:
                F(f'state.json stale: {age_min:.0f} min old (loop down?)')
            else:
                OK(f'state.json fresh ({age_min:.0f}min old)')
        if 'last_summary_date' in s and s['last_summary_date']:
            OK(f'last_summary_date persisted: {s["last_summary_date"]}')
        else:
            W(f'last_summary_date not in state.json')
    except Exception as ex:
        F(f'state.json: {ex}')

    # 10. Multi-account jitter import
    try:
        from DevAntsa_Lab.live_trading.risk.multi_account_jitter import (
            compute_jitter_seconds, get_account_index,
        )
        OK(f'Jitter module: account_index={get_account_index()}, '
           f'delay={compute_jitter_seconds()}s')
    except Exception as ex:
        F(f'Jitter import: {ex}')

    # 11. Executor signature has is_entry
    try:
        import inspect
        from DevAntsa_Lab.live_trading.execution import create_executor
        e2 = create_executor()
        sig = inspect.signature(e2.place_market_order)
        if 'is_entry' not in sig.parameters:
            F(f'Executor STALE: place_market_order missing is_entry param')
        else:
            OK(f'Executor place_market_order has is_entry')
    except Exception as ex:
        W(f'Executor signature check: {ex}')

    # 12. Liq collector
    liq_dir = '/root/trading/DevAntsa_Lab/liquidation_collector/data'
    today_str = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
    for asset in ['BTCUSDT', 'ETHUSDT', 'SOLUSDT']:
        files = sorted(glob.glob(f'{liq_dir}/{asset}/*.csv'))
        if not files:
            F(f'Liq collector {asset}: no files')
            continue
        latest_name = os.path.basename(files[-1]).replace('.csv', '')
        if latest_name != today_str:
            F(f'Liq collector {asset}: latest {latest_name}, expected {today_str}')

    # 13. Server clock
    try:
        import urllib.request
        req = urllib.request.Request('https://api.bybit.com/v5/market/time')
        with urllib.request.urlopen(req, timeout=5) as resp:
            t = json.loads(resp.read())
            bybit_ts = int(t['result']['timeNano']) // 10**9
            bybit_now = datetime.datetime.fromtimestamp(bybit_ts, datetime.timezone.utc)
            drift = (datetime.datetime.now(datetime.timezone.utc) - bybit_now).total_seconds()
            if abs(drift) >= 5:
                F(f'Clock drift {drift:+.1f}s vs Bybit')
    except Exception as ex:
        W(f'Clock check: {ex}')

    # 14. Disk
    try:
        import shutil
        total, used, free = shutil.disk_usage('/')
        pct = used * 100 // total
        if pct >= 80:
            W(f'Disk usage HIGH: {pct}%')
    except Exception as ex:
        F(f'Disk check: {ex}')


def send_telegram_alert(weekly: bool = False) -> None:
    """Send Telegram only if FAILs OR --weekly flag."""
    if not FAILS and not weekly:
        return  # Silent on clean days
    try:
        import urllib.request, urllib.parse
        token = os.getenv('TELEGRAM_BOT_TOKEN', '')
        chat_id = os.getenv('TELEGRAM_CHAT_ID', '')
        if not token or not chat_id:
            return

        ts = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        if FAILS:
            emoji = '\U0001F6A8'  # 🚨
            header = 'PULSE-DEEP: FAIL'
        else:
            emoji = '✅'  # ✅
            header = 'PULSE-DEEP: WEEKLY ALL-CLEAR'

        body_lines = [
            f'{emoji} *{header}* {ts}',
            '',
            f'PASS: {len(PASSES)}  WARN: {len(WARNS)}  FAIL: {len(FAILS)}',
        ]
        if FAILS:
            body_lines.append('')
            body_lines.append('*FAILS:*')
            for f in FAILS[:10]:
                body_lines.append(f'  • {f}')
        if WARNS and (FAILS or weekly):
            body_lines.append('')
            body_lines.append('*WARNS:*')
            for w in WARNS[:5]:
                body_lines.append(f'  • {w}')

        msg = '\n'.join(body_lines)
        url = f'https://api.telegram.org/bot{token}/sendMessage'
        data = urllib.parse.urlencode({
            'chat_id': chat_id, 'text': msg, 'parse_mode': 'Markdown',
        }).encode()
        urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=15)
    except Exception as ex:
        # Logged via stderr, cron captures
        sys.stderr.write(f'Telegram alert send failed: {ex}\n')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--weekly', action='store_true',
                   help='Send Telegram even if no FAILs (weekly health-check)')
    p.add_argument('--verbose', action='store_true',
                   help='Print all PASS/WARN/FAIL to stdout')
    args = p.parse_args()

    try:
        run_audit()
    except Exception as ex:
        F(f'AUDIT CRASHED: {type(ex).__name__}: {ex}\n{traceback.format_exc()}')

    ts = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    print(f'[{ts}] PASS={len(PASSES)} WARN={len(WARNS)} FAIL={len(FAILS)}')

    if args.verbose or FAILS:
        for f in FAILS: print(f'  FAIL: {f}')
        for w in WARNS: print(f'  WARN: {w}')
        if args.verbose:
            for p in PASSES: print(f'  PASS: {p}')

    send_telegram_alert(weekly=args.weekly)
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()

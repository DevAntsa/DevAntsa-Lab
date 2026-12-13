"""Quick verification of CFT Bybit data — pulls fresh from exchange."""
from dotenv import load_dotenv
load_dotenv()
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from DevAntsa_Lab.live_trading.config import BYBIT_BASE_URL, BYBIT_ACCOUNT_TYPE
from DevAntsa_Lab.live_trading.execution.bybit_executor import BybitExecutor

print("=== CFT Bybit Account Verification ===")
api_key = os.getenv("BYBIT_API_KEY", "")[:8] + "..."
print(f"API endpoint: {BYBIT_BASE_URL}")
print(f"Account type: {BYBIT_ACCOUNT_TYPE}")
print(f"API key:      {api_key}")
print()

exe = BybitExecutor(base_url=BYBIT_BASE_URL, account_type=BYBIT_ACCOUNT_TYPE)

# Wallet balance
wb = exe.get_wallet_balance()
total_equity = float(wb.get("totalEquity", 0))
total_wallet = float(wb.get("totalWalletBalance", 0))
total_upnl = float(wb.get("totalPerpUPL", 0))
total_avail = float(wb.get("totalAvailableBalance", 0))

print("--- Wallet Balance (live from Bybit) ---")
print(f"  Total equity:     {total_equity:>12,.2f}")
print(f"  Wallet balance:   {total_wallet:>12,.2f}  (realized)")
print(f"  Unrealized PnL:   {total_upnl:>12,.2f}")
print(f"  Available:        {total_avail:>12,.2f}")
print()

# Open positions
positions = exe.get_positions()
print(f"--- Open positions ({len(positions)}) ---")
for p in positions:
    sym = p.get("symbol")
    side = p.get("side")
    size = float(p.get("size", 0))
    entry = float(p.get("avgPrice", 0))
    upnl = float(p.get("unrealisedPnl", 0))
    print(f"  {sym} {side} qty={size} entry={entry:.2f} uPnL={upnl:+.2f}")
print()

# Closed trades per asset
total_realized = 0
for asset in ["ETHUSDT", "BTCUSDT", "SOLUSDT"]:
    closed = exe.get_closed_pnl(asset, limit=10)
    if not closed:
        continue
    print(f"--- {asset} Closed Trades ---")
    asset_total = 0
    for c in closed:
        side = c.get("side")
        entry = float(c.get("avgEntryPrice", 0))
        exit_p = float(c.get("avgExitPrice", 0))
        pnl = float(c.get("closedPnl", 0))
        qty = c.get("qty")
        updated = c.get("updatedTime", "")
        asset_total += pnl
        print(f"  {side} qty={qty} {entry:.2f} -> {exit_p:.2f}  PnL: {pnl:+,.2f}")
    print(f"  {asset} net: {asset_total:+,.2f}")
    print()
    total_realized += asset_total

print("=== SUMMARY ===")
print(f"  Starting equity:    {199978.80:>12,.2f}")
print(f"  Current equity:     {total_equity:>12,.2f}")
print(f"  Realized P&L:       {total_realized:+12,.2f}")
print(f"  Unrealized P&L:     {total_upnl:+12,.2f}")
print(f"  Total change:       {total_equity - 199978.80:+12,.2f}")
print(f"  Phase 1 progress:   {(total_equity - 199978.80) / 16000 * 100:6.2f}% of $16,000 target")

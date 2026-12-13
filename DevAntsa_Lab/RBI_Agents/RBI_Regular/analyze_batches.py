import csv
import os
from collections import defaultdict

stats_file = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Regular\data\backtest_stats.csv'

rows = []
with open(stats_file, 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        rows.append(row)

# Get all unique strategy names
all_names = set(r['Strategy Name'] for r in rows)
print(f"Total unique strategy names: {len(all_names)}")
print("All names:", sorted(all_names))

# Known Batch 3 names
batch3_names = {
    'AcceleratingRibbon', 'PyramidalMomentum', 'PyramidalTrail', 'JerkPyramid',
    'PyramidalReentry', 'PyramidalSurge', 'ExpandingPyramid', 'DualROCPyramid',
    'AccelerationPyramid', 'PyramidalAlignment', 'PersistentPyramid',
    'ProximityPyramid', 'PyramidalCrossover', 'PyramidKeltner', 'PyramidSurge',
    'BitemporalThrust', 'DivergentPyramiding', 'AdaptivePyramiding', 'PyramidalRetracement'
}

# Everything not in batch3
new_names = all_names - batch3_names
print(f"\nPotential Batch 4 strategy names ({len(new_names)}):", sorted(new_names))

# For each potential batch 4 strategy, find the BEST version per asset
for name in sorted(new_names):
    strat_rows = [r for r in rows if r['Strategy Name'] == name]

    # Get unique file paths (versions)
    versions = set(r['File Path'] for r in strat_rows)

    print(f"\n{'='*80}")
    print(f"STRATEGY: {name} ({len(versions)} versions, {len(strat_rows)} total rows)")
    print(f"{'='*80}")

    # Group by file path
    by_version = defaultdict(list)
    for r in strat_rows:
        by_version[r['File Path']].append(r)

    # Find version with best average return
    best_avg = -999
    best_version = None
    best_version_data = None
    for path, vrows in by_version.items():
        avg_ret = sum(float(r['Return %']) for r in vrows) / len(vrows)
        if avg_ret > best_avg:
            best_avg = avg_ret
            best_version = path
            best_version_data = vrows

    if best_version_data:
        fname = os.path.basename(best_version)
        print(f"Best version: {fname}")
        print(f"Assets tested: {len(best_version_data)}")
        header = f"{'Asset':<15} {'Return%':>10} {'B&H%':>10} {'Ret/B&H':>10} {'Sharpe':>10} {'MaxDD%':>10} {'Trades':>8}"
        print(header)
        print('-' * 73)

        total_ret = 0
        total_sharpe = 0
        total_dd = 0
        total_trades = 0
        best_sharpe_asset = None
        best_sharpe_val = -999
        best_ret_asset = None
        best_ret_val = -999

        for r in sorted(best_version_data, key=lambda x: x['Data']):
            ret = float(r['Return %'])
            bh = float(r['Buy & Hold %'])
            sharpe = float(r['Sharpe Ratio'])
            dd = float(r['Max Drawdown %'])
            trades = int(r['Trades'])
            ratio = f"{ret/bh*100:.1f}%" if bh != 0 else "N/A"

            line = f"{r['Data']:<15} {ret:>10.2f} {bh:>10.2f} {ratio:>10} {sharpe:>10.4f} {dd:>10.2f} {trades:>8}"
            print(line)

            total_ret += ret
            total_sharpe += sharpe
            total_dd += dd
            total_trades += trades

            if sharpe > best_sharpe_val:
                best_sharpe_val = sharpe
                best_sharpe_asset = r['Data']
            if ret > best_ret_val:
                best_ret_val = ret
                best_ret_asset = r['Data']

        n = len(best_version_data)
        print('-' * 73)
        avg_line = f"{'AVERAGE':<15} {total_ret/n:>10.2f} {'':>10} {'':>10} {total_sharpe/n:>10.4f} {total_dd/n:>10.2f} {total_trades//n:>8}"
        print(avg_line)
        print(f"Best Sharpe: {best_sharpe_val:.4f} on {best_sharpe_asset}")
        print(f"Best Return: {best_ret_val:.2f}% on {best_ret_asset}")

# Also check: did AccelerationPyramid get re-run in Batch 4?
print(f"\n\n{'='*80}")
print("AccelerationPyramid versions (checking for Batch 4 re-runs):")
print(f"{'='*80}")
ap_rows = [r for r in rows if r['Strategy Name'] == 'AccelerationPyramid']
ap_versions = set(r['File Path'] for r in ap_rows)
for v in sorted(ap_versions):
    vrows = [r for r in ap_rows if r['File Path'] == v]
    fname = os.path.basename(v)
    avg_ret = sum(float(r['Return %']) for r in vrows) / len(vrows)
    times = set(r['Time'] for r in vrows)
    print(f"  {fname}: avg_ret={avg_ret:.2f}%, time={times}, assets={len(vrows)}")

# Summary: show latest timestamps in the file to confirm what's from Batch 4
print(f"\n\n{'='*80}")
print("Latest 20 entries by timestamp:")
print(f"{'='*80}")
# Sort by Time column
sorted_rows = sorted(rows, key=lambda r: r['Time'], reverse=True)
for r in sorted_rows[:20]:
    fname = os.path.basename(r['File Path'])
    print(f"  {r['Time']}  {r['Strategy Name']:<25} {r['Data']:<15} Ret={r['Return %']:>8}%  {fname}")

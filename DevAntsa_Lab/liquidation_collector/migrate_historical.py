"""
One-time migration: backfill `exchange=binance` column into historical CSVs.

Old schema: timestamp_ms, timestamp_utc, symbol, side, price, quantity, value_usd
New schema: timestamp_ms, timestamp_utc, exchange, symbol, side, price, quantity, value_usd

Handles both uncompressed .csv and gzipped .csv.gz files in-place.
Safe to re-run (skips files that already have the `exchange` column).

Usage:
    python migrate_historical.py [path_to_data_dir]
    (default: ./data)
"""
import csv
import gzip
import os
import shutil
import sys
from pathlib import Path

OLD_HEADER = ["timestamp_ms", "timestamp_utc", "symbol", "side", "price", "quantity", "value_usd"]
NEW_HEADER = ["timestamp_ms", "timestamp_utc", "exchange", "symbol", "side", "price", "quantity", "value_usd"]


def migrate_csv(path: Path, exchange: str = "binance") -> str:
    """Migrate one CSV file in place. Returns status string."""
    is_gz = path.suffix == ".gz"
    opener = gzip.open if is_gz else open

    # Read existing
    with opener(path, "rt", newline="") as f:
        reader = csv.reader(f)
        rows = list(reader)

    if not rows:
        return "empty"

    header = rows[0]
    if header == NEW_HEADER:
        return "already-migrated"
    if header != OLD_HEADER:
        return f"unknown-header: {header}"

    # Write to temp, then atomic rename
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with opener(tmp_path, "wt", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(NEW_HEADER)
        for row in rows[1:]:
            # old: [ts_ms, ts_utc, symbol, side, price, qty, value]
            # new: [ts_ms, ts_utc, exchange, symbol, side, price, qty, value]
            writer.writerow([row[0], row[1], exchange, row[2], row[3], row[4], row[5], row[6]])

    shutil.move(str(tmp_path), str(path))
    return f"migrated ({len(rows)-1} rows)"


def main() -> None:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data")
    if not base.exists():
        print(f"Data dir not found: {base}")
        sys.exit(1)

    totals = {"migrated": 0, "already-migrated": 0, "skipped": 0, "errors": 0}
    for symbol_dir in sorted(base.iterdir()):
        if not symbol_dir.is_dir():
            continue
        for f in sorted(symbol_dir.iterdir()):
            if f.suffix not in {".csv"} and not (f.suffix == ".gz" and f.with_suffix("").suffix == ".csv"):
                continue
            try:
                result = migrate_csv(f)
                status = result.split()[0]
                if status.startswith("migrated"):
                    totals["migrated"] += 1
                elif status == "already-migrated":
                    totals["already-migrated"] += 1
                else:
                    totals["skipped"] += 1
                print(f"{f.relative_to(base)}: {result}")
            except Exception as e:
                print(f"{f.relative_to(base)}: ERROR {e}")
                totals["errors"] += 1

    print("\n" + "=" * 40)
    print(f"  migrated:         {totals['migrated']}")
    print(f"  already-migrated: {totals['already-migrated']}")
    print(f"  skipped:          {totals['skipped']}")
    print(f"  errors:           {totals['errors']}")


if __name__ == "__main__":
    main()

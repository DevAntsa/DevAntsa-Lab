"""
Liquidation Collector Monitor
Shows real-time statistics about data collection
"""
import json
import csv
import gzip
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict
import sys


class CollectorMonitor:
    def __init__(self, config_path: str = "config.json"):
        with open(config_path, 'r') as f:
            self.config = json.load(f)

        self.symbols = self.config['symbols']
        self.data_dir = Path(self.config['data_dir'])
        self.log_dir = Path(self.config['log_dir'])

    def get_file_size(self, path: Path) -> float:
        """Get file size in MB"""
        return path.stat().st_size / (1024 * 1024)

    def count_events_in_file(self, path: Path) -> int:
        """Count events in a CSV file"""
        try:
            if path.suffix == '.gz':
                with gzip.open(path, 'rt') as f:
                    return sum(1 for _ in f) - 1  # Subtract header
            else:
                with open(path, 'r') as f:
                    return sum(1 for _ in f) - 1  # Subtract header
        except Exception as e:
            print(f"Error reading {path}: {e}")
            return 0

    def get_today_stats(self) -> dict:
        """Get statistics for today's data"""
        today = datetime.utcnow().date()
        stats = {}

        for symbol in self.symbols:
            symbol_dir = self.data_dir / symbol
            if not symbol_dir.exists():
                stats[symbol] = {'events': 0, 'size_mb': 0, 'file_exists': False}
                continue

            today_file = symbol_dir / f"{today.strftime('%Y-%m-%d')}.csv"

            if today_file.exists():
                events = self.count_events_in_file(today_file)
                size_mb = self.get_file_size(today_file)
                stats[symbol] = {
                    'events': events,
                    'size_mb': size_mb,
                    'file_exists': True
                }
            else:
                stats[symbol] = {'events': 0, 'size_mb': 0, 'file_exists': False}

        return stats

    def get_total_stats(self) -> dict:
        """Get total statistics across all data"""
        total_stats = {
            'total_events': 0,
            'total_size_mb': 0,
            'days_collected': set(),
            'by_symbol': defaultdict(lambda: {'events': 0, 'size_mb': 0, 'days': 0})
        }

        for symbol in self.symbols:
            symbol_dir = self.data_dir / symbol
            if not symbol_dir.exists():
                continue

            for file_path in symbol_dir.glob('*.csv*'):
                events = self.count_events_in_file(file_path)
                size_mb = self.get_file_size(file_path)

                total_stats['total_events'] += events
                total_stats['total_size_mb'] += size_mb
                total_stats['by_symbol'][symbol]['events'] += events
                total_stats['by_symbol'][symbol]['size_mb'] += size_mb

                # Extract date from filename
                date_str = file_path.stem.replace('.csv', '')
                total_stats['days_collected'].add(date_str)
                if date_str not in [d for d in total_stats['by_symbol'][symbol].get('dates', [])]:
                    total_stats['by_symbol'][symbol].setdefault('dates', []).append(date_str)

        # Convert set to count
        total_stats['unique_days'] = len(total_stats['days_collected'])

        return total_stats

    def check_collector_running(self) -> dict:
        """Check if collector is running by examining recent logs"""
        log_files = sorted(self.log_dir.glob('collector_*.log'), reverse=True)

        if not log_files:
            return {'running': False, 'last_log': None}

        latest_log = log_files[0]

        try:
            with open(latest_log, 'r') as f:
                lines = f.readlines()

            if not lines:
                return {'running': False, 'last_log': latest_log}

            # Check last line timestamp
            last_line = lines[-1].strip()

            # Extract timestamp from log line (format: YYYY-MM-DD HH:MM:SS,mmm)
            if len(last_line) > 23:
                timestamp_str = last_line[:23]
                try:
                    last_event = datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S,%f')
                    time_since_last = (datetime.now() - last_event).total_seconds()

                    # If last log was less than 5 minutes ago, assume running
                    running = time_since_last < 300

                    return {
                        'running': running,
                        'last_log': latest_log,
                        'last_event': last_event,
                        'seconds_since': time_since_last
                    }
                except ValueError:
                    pass

            return {'running': False, 'last_log': latest_log}

        except Exception as e:
            return {'running': False, 'last_log': latest_log, 'error': str(e)}

    def get_disk_usage(self) -> dict:
        """Get disk usage for data directory"""
        if not self.data_dir.exists():
            return {'used_mb': 0, 'used_gb': 0}

        total_size = sum(
            f.stat().st_size
            for f in self.data_dir.rglob('*')
            if f.is_file()
        )

        return {
            'used_mb': total_size / (1024 * 1024),
            'used_gb': total_size / (1024 * 1024 * 1024)
        }

    def display_status(self):
        """Display collector status"""
        print("\n" + "=" * 80)
        print("LIQUIDATION COLLECTOR STATUS")
        print("=" * 80)

        # Check if collector is running
        running_status = self.check_collector_running()

        if running_status['running']:
            print("Status: ✓ RUNNING")
            if 'last_event' in running_status:
                print(f"Last activity: {running_status['seconds_since']:.0f} seconds ago")
        else:
            print("Status: ✗ NOT RUNNING")
            if 'last_log' in running_status and running_status['last_log']:
                print(f"Last log: {running_status['last_log'].name}")

        print()

        # Today's stats
        print("=" * 80)
        print(f"DATA COLLECTED TODAY ({datetime.utcnow().date()})")
        print("=" * 80)

        today_stats = self.get_today_stats()
        total_today_events = 0
        total_today_size = 0

        for symbol, stats in today_stats.items():
            if stats['file_exists']:
                print(f"  {symbol:10s}: {stats['events']:6,} events ({stats['size_mb']:6.2f} MB)")
                total_today_events += stats['events']
                total_today_size += stats['size_mb']
            else:
                print(f"  {symbol:10s}: No data file yet")

        print(f"  {'TOTAL':10s}: {total_today_events:6,} events ({total_today_size:6.2f} MB)")
        print()

        # Overall stats
        print("=" * 80)
        print("TOTAL DATA COLLECTED")
        print("=" * 80)

        total_stats = self.get_total_stats()
        print(f"  Total events: {total_stats['total_events']:,}")
        print(f"  Total size: {total_stats['total_size_mb']:.2f} MB ({total_stats['total_size_mb']/1024:.2f} GB)")
        print(f"  Days collected: {total_stats['unique_days']}")
        print()

        print("  By Symbol:")
        for symbol in self.symbols:
            symbol_stats = total_stats['by_symbol'][symbol]
            days = len(symbol_stats.get('dates', []))
            print(f"    {symbol:10s}: {symbol_stats['events']:8,} events, {symbol_stats['size_mb']:7.2f} MB, {days:3} days")

        print()

        # Disk usage
        disk = self.get_disk_usage()
        print("=" * 80)
        print("DISK USAGE")
        print("=" * 80)
        print(f"  Data directory: {self.data_dir.absolute()}")
        print(f"  Used: {disk['used_mb']:.2f} MB ({disk['used_gb']:.3f} GB)")
        print()

        # Recent errors from logs
        if running_status.get('last_log'):
            print("=" * 80)
            print("RECENT LOG ENTRIES (Last 10)")
            print("=" * 80)

            try:
                with open(running_status['last_log'], 'r') as f:
                    lines = f.readlines()

                # Show last 10 lines
                for line in lines[-10:]:
                    print(f"  {line.strip()}")
            except Exception as e:
                print(f"  Could not read log: {e}")

            print()

        print("=" * 80)

        # Recommendations
        if not running_status['running']:
            print("\n⚠ COLLECTOR NOT RUNNING - Start it with: python collector.py")

        if total_today_events == 0:
            print("\n⚠ NO DATA COLLECTED TODAY - Check if collector is running")

        if total_stats['unique_days'] >= 90:
            print(f"\n✓ READY FOR BACKTESTING - {total_stats['unique_days']} days of data collected")
        elif total_stats['unique_days'] >= 30:
            print(f"\n⏳ {total_stats['unique_days']} days collected - Need 90+ days for full backtesting")
        elif total_stats['unique_days'] > 0:
            print(f"\n⏳ {total_stats['unique_days']} days collected - Need 30+ days for basic testing")

        print()


if __name__ == "__main__":
    try:
        monitor = CollectorMonitor()
        monitor.display_status()
    except FileNotFoundError as e:
        print(f"\n✗ Error: {e}")
        print("Make sure you're running this from the liquidation_collector directory")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

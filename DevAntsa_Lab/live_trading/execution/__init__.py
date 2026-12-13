"""
Execution Layer
===============
Exchange API wrappers for live trading execution.

Modules:
    binance_executor.py  - Binance USDS-M Futures API wrapper (demo validation)
    bybit_executor.py    - Bybit V5 USDT Perpetuals API wrapper (CFT prop firm)

Both executors share the same public interface. Use create_executor() to
get the right one based on config.EXCHANGE setting.
"""

from DevAntsa_Lab.live_trading.config import EXCHANGE


def create_executor():
    """
    Factory: returns the correct executor based on config.EXCHANGE.
    Both executors have identical public interfaces.
    """
    if EXCHANGE == "bybit":
        from DevAntsa_Lab.live_trading.execution.bybit_executor import BybitExecutor
        return BybitExecutor()
    else:
        from DevAntsa_Lab.live_trading.execution.binance_executor import BinanceExecutor
        return BinanceExecutor()

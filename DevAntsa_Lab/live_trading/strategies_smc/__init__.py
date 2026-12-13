"""
SMC Pullback Continuation v1 strategies.

Three cells, each a StrategyBase subclass:
  - BullSOLPullbackV1  (asset=SOL, direction=LONG,  regime=bull)
  - BearETHPullbackV1  (asset=ETH, direction=SHORT, regime=bear)
  - BullBTCPullbackV1  (asset=BTC, direction=LONG,  regime=bull)

All wrap SMCPullbackStrategy (the R&D detection engine in
smc_pullback_strategy.py) via _adapters.py.

Deploy via main_loop with separate config flag per cell:
  SMC_BULL_SOL_ENABLED, SMC_BEAR_ETH_ENABLED, SMC_BULL_BTC_ENABLED
All default OFF.

See also:
  - project_smc_pullback_v1_validation.md for validation report
  - vb09_lookahead_audit.py for corrected detection
"""

from .smc_pullback_strategy import SMCPullbackStrategy, SMCPullbackSignal
from ._adapters import (
    BullSOLPullbackV1,
    BearETHPullbackV1,
    BullBTCPullbackV1,
)

__all__ = [
    'SMCPullbackStrategy',
    'SMCPullbackSignal',
    'BullSOLPullbackV1',
    'BearETHPullbackV1',
    'BullBTCPullbackV1',
]

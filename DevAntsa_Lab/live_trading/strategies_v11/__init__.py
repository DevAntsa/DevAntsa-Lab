"""
Portfolio v12 Strategies (10 strategies, 3 regimes)
====================================================
Bull (4): DonchianModern (BTC), EhlersInstantTrend (SOL), VolumeWeightedTSMOM (SOL),
          FundingMomentumLong (ETH, alt-data)
Sideways (3): CrossAssetBTCSignal (SOL-4h), DailyCCI (SOL-D), EMABounce (ETH)
Bear (3): ExitMicroTune (ETH), BCDExitTune (SOL), PanicSweepOpt (BTC)
"""

from DevAntsa_Lab.live_trading.strategies_v11.bull_donchian_modern import DonchianModern
from DevAntsa_Lab.live_trading.strategies_v11.bull_ehlers_it import EhlersInstantTrend
from DevAntsa_Lab.live_trading.strategies_v11.bull_vw_tsmom import VolumeWeightedTSMOM
from DevAntsa_Lab.live_trading.strategies_v11.bull_funding_momentum import FundingMomentumLong
from DevAntsa_Lab.live_trading.strategies_v11.sideways_cross_asset import CrossAssetBTCSignal
from DevAntsa_Lab.live_trading.strategies_v11.sideways_multi_cci import MultiSignalCCI
from DevAntsa_Lab.live_trading.strategies_v11.sideways_daily_cci import DailyCCI
from DevAntsa_Lab.live_trading.strategies_v11.sideways_ema_bounce import EMABounce
from DevAntsa_Lab.live_trading.strategies_v11.bear_exit_microtune import ExitMicroTune
from DevAntsa_Lab.live_trading.strategies_v11.bear_bcd_exit_tune import BCDExitTune
from DevAntsa_Lab.live_trading.strategies_v11.bear_panic_sweep import PanicSweepOpt

ALL_V11_STRATEGIES = [
    DonchianModern,
    EhlersInstantTrend,
    VolumeWeightedTSMOM,
    FundingMomentumLong,
    CrossAssetBTCSignal,
    MultiSignalCCI,
    DailyCCI,
    EMABounce,
    ExitMicroTune,
    BCDExitTune,
    PanicSweepOpt,
]

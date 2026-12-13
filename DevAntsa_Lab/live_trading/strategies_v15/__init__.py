"""
Portfolio v15 Strategies — 5 new slots (validated CB_VPORT 2026-05-06).

Each slot ports the corresponding RBI Claude_RBI_results/strategies/ source
(backtesting.py framework) to live_trading StrategyBase framework.

Multi-asset slots are split into per-asset subclasses (BTC/ETH/SOL) because
the live framework enforces one position per strategy_name. Shared logic
lives in a base class; subclasses differ only in the asset they bind to.

Slot map:
  #11 CB49_v14 RegimeRiderPyramid       (Bull,     BTC + ETH + SOL) [1-unit port]
  #12 CB-S6    VolSpikeAbsorption        (Sideways, BTC + ETH + SOL) [bidirectional]
  #13 CB-S5-ENS OnChainEnsemble (mean)   (Sideways, BTC + ETH + SOL) [bidirectional]
  #14 CB-S7-v2 FundingPersistence        (Bull,     BTC + ETH)        [bidirectional]
  #15 CB97-v2  CrossAssetCascade         (Sideways, ETH + SOL)        [bidirectional]
"""

from DevAntsa_Lab.live_trading.strategies_v15.cb49_v14_recovery import (
    CB49_v14_BTC,
    CB49_v14_ETH,
    CB49_v14_SOL,
)
from DevAntsa_Lab.live_trading.strategies_v15.cb_s6_vol_spike import (
    CB_S6_BTC,
    CB_S6_ETH,
    CB_S6_SOL,
)
from DevAntsa_Lab.live_trading.strategies_v15.cb_s5_ens_onchain import (
    CB_S5_ENS_BTC,
    CB_S5_ENS_ETH,
    CB_S5_ENS_SOL,
)
from DevAntsa_Lab.live_trading.strategies_v15.cb_s7_v2_funding import (
    CB_S7_v2_BTC,
    CB_S7_v2_ETH,
)
from DevAntsa_Lab.live_trading.strategies_v15.cb97_v2_cascade import (
    CB97_v2_SOL,
)


ALL_V15_CLASSES = [
    # Slot #11 — Recovery zone breakout (LONG, multi-asset)
    CB49_v14_BTC, CB49_v14_ETH, CB49_v14_SOL,
    # Slot #12 — Vol-spike absorption (bidirectional, multi-asset)
    CB_S6_BTC, CB_S6_ETH, CB_S6_SOL,
    # Slot #13 — On-chain ensemble (bidirectional, multi-asset)
    CB_S5_ENS_BTC, CB_S5_ENS_ETH, CB_S5_ENS_SOL,
    # Slot #14 — Funding persistence (bidirectional, BTC + ETH)
    CB_S7_v2_BTC, CB_S7_v2_ETH,
    # Slot #15 — Cross-asset cascade (ETH leader → SOL follower, single pair)
    CB97_v2_SOL,
]

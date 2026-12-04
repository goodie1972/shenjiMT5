# ═══════════════════════════════════════════════════════════════════════
# bb_reverse v1 · M30 — ADX>40 两K反向反手 + ADX<=40 用户8组合
#
# 与 H1 版共用 strategies/bb_reverse_core.py 的 BBReverseMixin。
# 两周期只差 K_SL / TIMEOUT_BARS / magic。
#
# 【用户裁定 2026-11-26】K_SL=1.0（用户明确「M30 设置 k=1」），超时 48 根。
#   形态判据不叠加长上影——实测叠加后 M30 反手信号 0 笔，故只用两K反向+轨内外。
# 回测（口径A，EA直供，k=1）：17 笔 净+18 PF1.132 —— 样本极少，纸面观察级。
# 状态：2026-11-26 建文件入纸面池，magic 662106，max_positions=2。
# ═══════════════════════════════════════════════════════════════════════

import logging

from core.bridge import MT4BridgeBase
from strategies.base import BaseStrategy
from strategies.bb_reverse_core import BBReverseMixin

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v1"
STRATEGY_MAGIC = 662106
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 662106, "date": "2026-11-26",
     "desc": ("首版（M30）：bb_reverse 高位两K反向反手（ADX>40，前根收轨外+本根收轨内+两根反向，"
              "上轨做空/下轨做多）+ 顺势区用户8组合。出场持到对侧轨+mid_seen+"
              "硬止损 K_SL=1.0×ATR(bar1)+超时48根。K_TP=99 禁用引擎ATR止盈。"
              "不叠加长上影（实测 M30 叠加后信号归零）。与 H1 版共用 bb_reverse_core.py。"
              "EA直供口径A回测 17笔 净+18 PF1.132，样本极少，纸面观察级。")},
]


class bb_reverse_m30(BBReverseMixin, BaseStrategy):
    """bb_reverse v1 M30：ADX>40 两K反向反手，ADX<=40 用户8组合。"""

    name = "bb_reverse_m30"
    default_timeframe = "M30"
    legacy_magics: list[int] = []

    STRATEGY_VERSION = STRATEGY_VERSION
    STRATEGY_MAGIC = STRATEGY_MAGIC
    STRATEGY_LEGACY_MAGICS = STRATEGY_LEGACY_MAGICS
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    K_SL = 1.0
    K_TP = 99.0
    TIMEOUT_BARS = 48

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe or self.default_timeframe)
        self._br_init()

    # ── 契约入口（AST 审核只看本类、不认 mixin，故逐个显式转发）──
    def generate_signal(self):
        return BBReverseMixin.generate_signal(self)

    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry"):
        return BBReverseMixin.get_dynamic_sl_tp(self, direction, entry_price, atr_val, position_type)

    def mark_extreme_entry(self, ticket, entry_signal=None):
        return BBReverseMixin.mark_extreme_entry(self, ticket, entry_signal)

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        return BBReverseMixin.check_partial_exit(self, position, bid, ask)

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        return BBReverseMixin.check_ema20_exit(self, position, bid, ask)

# ═══════════════════════════════════════════════════════════════════════
# bb_reverse v1 · H1 — ADX>40 两K反向反手 + ADX<=40 用户8组合
#
# 与 M30 版共用 strategies/bb_reverse_core.py 的 BBReverseMixin，
# 两周期只差 K_SL / TIMEOUT_BARS / magic，逻辑只此一份。
#
# 【用户裁定 2026-11-26】
#   高位 ADX>40：默认不进场；仅当「前根收盘上轨外 + 本根收盘回轨内 +
#   前阳后阴(两根反向)」才反手做空（下轨镜像做多）。不叠加长上影条件
#   （实测叠加后 M30 信号归零；见 research/bb_reverse_shape_probe_out.txt）。
#   顺势 ADX<=40：用户 8 组合，A 型(ADX升+pdi>ndi+DI增)做多，绝不反手做空。
#   出场：中轨不平、持到对侧轨、须先碰中轨；硬止损 K_SL×ATR(bar1)；超时 24 根。
#
# 参数：K_SL=1.5（用户 14:24 裁定「H1 k 建议 1.5 避免滑点」），K_TP=99（禁用 ATR 止盈）。
# 回测（口径A，EA直供，k=1.5）：17 笔 净+434 PF3.606 胜64.7% —— 样本少，纸面观察级。
# 状态：2026-11-26 建文件入纸面池，magic 662105，max_positions=2。
# ⚠️ 出场按引擎市价平仓，纸面成绩不会等于回测的限价成交成绩。
# ═══════════════════════════════════════════════════════════════════════

import logging

from core.bridge import MT4BridgeBase
from strategies.base import BaseStrategy
from strategies.bb_reverse_core import BBReverseMixin

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v1"
STRATEGY_MAGIC = 662105
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 662105, "date": "2026-11-26",
     "desc": ("首版（H1）：bb_reverse 高位两K反向反手（ADX>40，前根收轨外+本根收轨内+两根反向，"
              "上轨做空/下轨做多）+ 顺势区用户8组合（A型做多）。出场持到对侧轨+mid_seen+"
              "硬止损 K_SL=1.5×ATR(bar1)+超时24根。K_TP=99 禁用引擎ATR止盈。"
              "PROTECTION_TICK=False 策略自管出场。与 M30 版共用 bb_reverse_core.py。"
              "EA直供口径A回测 17笔 净+434 PF3.606，样本少，纸面观察级。")},
]


class bb_reverse_h1(BBReverseMixin, BaseStrategy):
    """bb_reverse v1 H1：ADX>40 两K反向反手，ADX<=40 用户8组合。"""

    name = "bb_reverse_h1"
    default_timeframe = "H1"
    legacy_magics: list[int] = []

    STRATEGY_VERSION = STRATEGY_VERSION
    STRATEGY_MAGIC = STRATEGY_MAGIC
    STRATEGY_LEGACY_MAGICS = STRATEGY_LEGACY_MAGICS
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    K_SL = 1.5
    K_TP = 99.0
    TIMEOUT_BARS = 24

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

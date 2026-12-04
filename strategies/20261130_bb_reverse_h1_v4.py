# ═══════════════════════════════════════════════════════════════════════
# bb_reverse v4 · H1 — 入场三分支(只外轨) + base 出场(持到对侧轨)
#
# 与 M30 版共用 strategies/bb_reverse_core.py；两周期差在
# STRICT_RAIL / EXIT_MODE / K_SL / TIMEOUT_BARS / magic。
#
# 【v4 用户裁定 2026-11-30：单独修 direction 回填 bug（P81）】
#   core generate_signal 把 iv["direction"] 从"决策前写死0"改为"_decide 后回填"，
#   修复 mark_extreme_entry 恒取 ndi 的多单 DI 口径错误。H1 base 出场不读 di_key，
#   本次修复对 H1 出场行为零影响，仅为共用 core 版本对齐。magic 保持 662107。
#
# 【v3 用户裁定 2026-11-27 21:12：去掉中轨入场】
#   core 加总闸 BLOCK_MID_ENTRY=True：rail==mid 一律不进，覆盖 v2 漏掉的三分支
#   (HI_REVERSE/HI_TREND/TREND)。出场 base 不变。magic 保持 662107（在途 2 单无缝衔接）。
#   代价：H1 中轨单回测是盈利主力(+1968)，去掉后净 +4976→+3008/PF1.39；用户裁定仍去。
#
# 【v2 用户裁定 2026-11-26 22:20（历史）】
#   入场：ADX升且>=40 -> 衰竭/两K反向高位反手、否则主动DI增顺势，其余不交易；
#         ADX降 -> 8组合(允许中轨 FADE)；ADX升<40 -> 8组合(A型做多)。
#         STRICT_RAIL=False => 保留 ADX降中轨 FADE（v2 的 H1 +1641.7 来源，v3 已被总闸拦）。
#   出场：base = 中轨不平、持到对侧轨 + mid_seen 闸 + 硬止损 1.5ATR + 超时24根。
#         K_TP=99 禁用引擎 ATR 止盈；PROTECTION_TICK=False 策略自管出场。
#
# 【2x2 矩阵实证 research/bb_grid_fill_out.txt】
#   H1 含中轨+base 净+5025 PF1.442（三周期四组合中最优），三段全正。
#   → H1 采用此组合；不与 v4 出场叠加（含中轨+v4 仅+2633，保留率7.9%）。
#
# magic 662107（新号；v1 的 662105 未入池、已在 backup）。
# ⚠️ 纸面模式现场观察：按引擎市价平仓，成绩不会等于回测限价口径。
# ═══════════════════════════════════════════════════════════════════════

import logging

from core.bridge import MT4BridgeBase
from strategies.base import BaseStrategy
from strategies.bb_reverse_core import BBReverseMixin

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v4"
STRATEGY_MAGIC = 662107
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 662105, "date": "2026-11-26",
     "desc": ("首版（H1，未入池、已备份）：ADX>40 两K反向反手 + ADX<=40 用户8组合；"
              "出场持到对侧轨+mid_seen+SL1.5ATR+超时24根。")},
    {"version": "v2", "magic": 662107, "date": "2026-11-26",
     "desc": ("规则重构（用户22:20裁定）：入场改三分支——ADX升>=40 高位反手(衰竭/两K反向)"
              "或顺势(主动DI增)、ADX降走8组合(STRICT_RAIL=False 保留中轨FADE)、ADX升<40走8组合。"
              "出场维持 base(持到对侧轨+mid_seen+SL1.5ATR+超时24根)。新增 iv.direction/family "
              "供 mark_extreme_entry 取入场方向；出场均按 bar1 只读。K_TP=99、PROTECTION_TICK=False。"
              "实证 H1 含中轨+base 净+5025 PF1.442（2x2矩阵最优），magic 换 662107。")},
    {"version": "v3", "magic": 662107, "date": "2026-11-27",
     "desc": ("用户 21:12 裁定去掉中轨入场：core _decide 入口加总闸 BLOCK_MID_ENTRY=True，"
              "rail==mid 一律不进（覆盖 v2 漏拦的 HI_REVERSE/HI_TREND/TREND 三分支）。"
              "出场 base 不变，magic 保持 662107 让在途2单无缝衔接（不换号，避免孤儿单/统计割裂）。"
              "实证 H1 去中轨 净+4976→+3008/PF1.392（砍掉中轨 FADE+1642/TREND+268 盈利主力），"
              "用户明知代价仍裁定两周期统一去掉。")},
    {"version": "v4", "magic": 662107, "date": "2026-11-30",
     "desc": ("单独修 P81 direction 回填 bug：core generate_signal 的 iv['direction'] 原在 "
              "_decide() 之前写死为初始 0，致 mark_extreme_entry 恒取 di_key=ndi，"
              "多单动能判定用错 DI（回测用 pdi）。改为 _decide() 后与 family/note 统一回填。"
              "H1 base 出场不读 di_key，行为零变化；magic 保持 662107。")},
]


class bb_reverse_h1(BBReverseMixin, BaseStrategy):
    """bb_reverse v4 H1：入场三分支(只外轨+总闸拦中轨)，base 出场持到对侧轨。"""

    name = "bb_reverse_h1"
    default_timeframe = "H1"
    legacy_magics: list[int] = []

    STRATEGY_VERSION = STRATEGY_VERSION
    STRATEGY_MAGIC = STRATEGY_MAGIC
    STRATEGY_LEGACY_MAGICS = STRATEGY_LEGACY_MAGICS
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    STRICT_RAIL = True         # v3 只外轨（与总闸双保险；v2 曾 False 含中轨）
    BLOCK_MID_ENTRY = True     # v3 总闸：rail==mid 一律不进
    EXIT_MODE = "base"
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

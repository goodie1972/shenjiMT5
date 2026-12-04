# ═══════════════════════════════════════════════════════════════════════
# bb_reverse v4 · M30 — 入场三分支(只外轨+总闸) + v4 出场(动能分流)
#
# 与 H1 版共用 strategies/bb_reverse_core.py；两周期差在
# STRICT_RAIL / EXIT_MODE / K_SL / TIMEOUT_BARS / magic。
#
# 【v4 用户裁定 2026-11-30：单独修 direction 回填 bug（P81）★本周期实际受益】
#   core generate_signal 把 iv["direction"] 从"决策前写死0"改为"_decide 后回填"，
#   修复 mark_extreme_entry 恒取 ndi 的多单 DI 口径错误。M30 v4 出场读 di_key，
#   修复后多单动能判定回到正确 pdi，与回测口径一致。
#   实证（research/bb_direction_fix_impact_out.txt）：M30 净 +827→+1119/PF1.15→1.195，
#   差异全在多单 82 笔，空单不变。magic 保持 662108（当前无在途单）。
#
# 【v3 用户裁定 2026-11-27 21:12：去掉中轨入场】
#   core 加总闸 BLOCK_MID_ENTRY=True：rail==mid 一律不进，覆盖 v2 漏掉的三分支
#   (HI_REVERSE/HI_TREND/TREND)。M30 v2 已有 101 单 mid 泄漏(TREND 99单 PF0.578 均持3.3根=
#   实盘261126013追高单同族)，总闸正好拦掉。出场 v4 不变。magic 保持 662108（在途2单无缝衔接）。
#   实证 M30 去中轨 净+1164→+1431/PF1.281（中轨单净亏−363，去掉反而改善）。
#
# 【v2 用户裁定 2026-11-26 22:20（历史）】
#   入场：ADX升且>=40 -> 衰竭/两K反向高位反手、否则主动DI增顺势，其余不交易；
#         ADX降 -> 必须先真实触上/下轨(STRICT_RAIL=True)，再走8组合；
#         ADX升<40 -> 8组合。
#   出场 v4：顺势(TREND/HI_TREND)回踩同侧轨, 动能不减全仓续 / 衰减半仓出；
#            逆势(FADE/HI_REVERSE)到中轨, 动能不减半仓出 / 衰减全仓出；
#            横盘3根强制减半 + 离轨全平 + 对侧轨全平 + 超时48根。
#            动能 = ADX>=入场ADX 且 持仓方向DI>=入场DI。硬止损 1.0ATR。
#
# 【2x2 矩阵实证 research/bb_grid_fill_out.txt】
#   M30 严格+v4 净+1112 PF1.197（严格+base +1425 更高，但用户裁定用 v4 动能出场）；
#   含中轨+v4 反降至 +1018，故 M30 用严格入场；modeD(只反手顺势) +185 暂不启用。
#
# magic 662108（新号；v1 的 662106 未入池、已在 backup）。
# ⚠️ 纸面模式现场观察：引擎市价平仓 + 分批子票，成绩不会等于回测限价口径。
# ═══════════════════════════════════════════════════════════════════════

import logging

from core.bridge import MT4BridgeBase
from strategies.base import BaseStrategy
from strategies.bb_reverse_core import BBReverseMixin

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v4"
STRATEGY_MAGIC = 662108
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 662106, "date": "2026-11-26",
     "desc": ("首版（M30，未入池、已备份）：ADX>40 两K反向反手 + ADX<=40 用户8组合；"
              "出场持到对侧轨+mid_seen+SL1.0ATR+超时48根。")},
    {"version": "v2", "magic": 662108, "date": "2026-11-26",
     "desc": ("规则重构（用户22:20裁定）：入场改三分支——ADX升>=40 高位反手(衰竭/两K反向)"
              "或顺势(主动DI增)、ADX降先触外轨后走8组合(STRICT_RAIL=True)、ADX升<40走8组合。"
              "出场改 v4 动能分流：顺势回踩同侧轨动能衰减半仓、逆势到中轨动能不减半仓/衰减全仓，"
              "横盘3根减半+离轨+对侧轨+超时48根；动能=ADX>=入场且持仓DI>=入场。"
              "iv.direction/family 供入场快照；出场均按 bar1 只读。K_TP=99、PROTECTION_TICK=False。"
              "实证 M30 严格+v4 净+1112 PF1.197，magic 换 662108。")},
    {"version": "v3", "magic": 662108, "date": "2026-11-27",
     "desc": ("用户 21:12 裁定去掉中轨入场：core _decide 入口加总闸 BLOCK_MID_ENTRY=True，"
              "rail==mid 一律不进（覆盖 v2 漏拦的 HI_REVERSE/HI_TREND/TREND 三分支，"
              "其中 M30 TREND mid 99单 PF0.578 均持3.3根=实盘261126013追高单同族）。"
              "出场 v4 不变，magic 保持 662108 让在途2单无缝衔接。"
              "实证 M30 去中轨 净+1164→+1431/PF1.281（中轨单净亏−363）。")},
    {"version": "v4", "magic": 662108, "date": "2026-11-30",
     "desc": ("单独修 P81 direction 回填 bug：core generate_signal 的 iv['direction'] 原在 "
              "_decide() 之前写死为初始 0，致 mark_extreme_entry 恒取 di_key=ndi，"
              "多单动能判定用错 DI（回测用 pdi）。改为 _decide() 后与 family/note 统一回填。"
              "M30 v4 出场读 di_key 故实际受益：实证净 +827→+1119/PF1.150→1.195，"
              "差异全在多单 82 笔、空单不变。magic 保持 662108。")},
]


class bb_reverse_m30(BBReverseMixin, BaseStrategy):
    """bb_reverse v4 M30：入场三分支(只外轨+总闸拦中轨)，v4 动能出场（DI 口径已修复）。"""

    name = "bb_reverse_m30"
    default_timeframe = "M30"
    legacy_magics: list[int] = []

    STRATEGY_VERSION = STRATEGY_VERSION
    STRATEGY_MAGIC = STRATEGY_MAGIC
    STRATEGY_LEGACY_MAGICS = STRATEGY_LEGACY_MAGICS
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    STRICT_RAIL = True         # 严格：ADX降 FADE 必须先触上/下轨
    BLOCK_MID_ENTRY = True     # v3 总闸：rail==mid 一律不进
    EXIT_MODE = "v4"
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

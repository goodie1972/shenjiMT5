# ═══════════════════════════════════════════════════════════════════════
# bb_osc v1 · M30 — BB 震荡三形态（§22 基线）
#
# 与 H1 版共用 strategies/bb_osc_core.py 的同一份逻辑（BBOSCMixin），
# 两周期只差 k_sl/k_tp 与 magic，避免代码漂移。
#
# 规则：最宽松三条件剔除趋势（dW>0 & |dm|>=tan5° & dADX>0），震荡分 H/U/D；
#       H 双向、U 仅多、D 仅空；趋势段只出不进；同方向 ≤2 单跨形态累计；
#       碰对面轨道 / 顺势离开轨道＝止盈，逆向斜率连续 2 根确认后强平＝止损；
#       保护型 SL/TP = entry ∓ k×ATR14(bar1) 只作极端兜底（读法丙）。
# 参数：k_sl=8 / k_tp=8（第 17 次裁定 #2C 按周期各自最优）。
# 回测基准（§22.3，3Y · raw ATR · 强平 ON）：+1,766 / PF1.104 / MDD668 / 3,289 笔。
#       1Y +867 / PF1.088；ALL −3,761 / 0.929（按裁定 #4A 仅如实列出，不据此否决）。
#
# ★ 第 20 次裁定 C：回退 §22 基线，不引入中轨触发与完整分批
#   （§23 实测 G1+G2 共 80 组非基线配置 0 组超过基线）。
# ★ 第 20 次裁定 A：已确认接受「纸面成绩 ≠ 回测成绩」的六处结构性差异，
#   详见 bb_osc_core.py 文件头与规格 §24.2；其中出场按市价平仓、不指定 rail/last_on
#   挂单价，是最主要的口径差。纸面观察的目的是看生产口径下的真实行为。
#
# 状态：2026-11-15 建文件并入纸面池（用户裁定 B）。
#       paper_trading.enabled=true，magic 662101，max_positions=2（近似回测 2 单上限）。
# ⚠️ #3C 的「无前视 ATR 硬上限」阈值尚未定稿 → 本版 ATR_CAP_MODE="raw"、
#     ATR_CAP_MULT=None，接口已留，待补测后由用户裁定再切换（不得自行填值）。
# ═══════════════════════════════════════════════════════════════════════

import logging

from core.bridge import MT4BridgeBase
from strategies.base import BaseStrategy
from strategies.bb_osc_core import BBOSCMixin

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v2"
STRATEGY_MAGIC = 662103
STRATEGY_LEGACY_MAGICS: list[int] = [662101]
STRATEGY_CHANGELOG = [
    {"version": "v2", "magic": 662103, "date": "2026-11-26",
     "desc": ("【仅观测增强 · 不升版本/不换 magic/不改文件名】出场 detail 侧变量名热修："
              "11-25 观测增强的 _last_exit_detail 四处误用未定义变量 pos.order_type，"
              "导致出场判定每根 M30 换线抛 NameError: name 'pos' is not defined、"
              "策略层出场中断（bb_force_close/bb_rail_tp/bb_band_exit 分支）。"
              "改为 check_ema20_exit 内由 position 派生的 order_type，"
              "并经运行时三分支实测通过。入场判定/参数/手数/止损几何/交易逻辑零改动。"),
     },
    {"version": "v2", "magic": 662103, "date": "2026-11-25",
     "desc": ("【仅观测增强 · 不升版本/不换 magic/不改文件名】进场决策面板 gates 修复："
              "bb_osc_core.BBOSCMixin.generate_signal 原返回 6 元组、gates 只塞进 "
              "indicator_values（第 8 位缺失 → 引擎 _last_signal[\"gates\"] 永不落库，"
              "近 30 天 bb_osc 票 entry.gates 100% null）。改为契约 8 元组，按信号方向自报 "
              "{\"long\":gates,\"short\":[]} / {\"long\":[],\"short\":gates}；"
              "check_ema20_exit 三个平仓点补 _last_exit_detail（bb_force_close/bb_rail_tp/"
              "bb_band_exit），修复 exit 恒为 strategy_exit 占位。"
              "入场判定/参数(k_sl=8,k_tp=8)/手数/止损几何/交易逻辑零改动。"),
     },
    {"version": "v2", "magic": 662103, "date": "2026-11-18",
     "desc": ("保护层合规修复：移除 PROTECTION_TICK=False，恢复引擎逐 tick 接管分批/保本/trail。"
              "策略自身的 check_partial_exit / check_ema20_exit 不变；"
              "差异在于引擎现在同步管理 PARTIAL_TP_ATR=2.0×ATR（全局默认）、"
              "PROTECTION_BE_TRIGGER_ATR=1.0×ATR、TRAIL_ATR=2.5×ATR。"
              "与 v1 的差别仅在保护层的介入时机，入场与信号层出场逻辑完全一致。"),
     },
    {"version": "v1", "magic": 662101, "date": "2026-11-15",
     "desc": ("首版（M30）：BB 震荡三形态 §22 基线。最宽松三条件剔趋势、H/U/D 入场、"
              "rail/顺势离场/强平三类规则型出场、独立 ATR 倍数保护型 SL/TP(8,8)。"
              "按第 20 次裁定 C 回退，不引入中轨触发与完整分批（§23 实测为负贡献）；"
              "按裁定 A 接受生产口径六处差异（出场市价、单信号、EA 指标精度、"
              "ATR 上限未定、成本口径、成交时序），纸面成绩不等于回测 +1,766。"
              "与 H1 版共用 bb_osc_core.py。")},
]


class bb_osc_m30(BBOSCMixin, BaseStrategy):
    """bb_osc v1 M30：BB 震荡三形态，§22 基线口径。"""

    name = "bb_osc_m30"
    default_timeframe = "M30"
    legacy_magics: list[int] = []

    STRATEGY_VERSION = STRATEGY_VERSION
    STRATEGY_MAGIC = STRATEGY_MAGIC
    STRATEGY_LEGACY_MAGICS = STRATEGY_LEGACY_MAGICS
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    K_SL = 8.0
    K_TP = 8.0

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe or self.default_timeframe)
        self._bb_init()

    # ── 契约入口（AST 审核只看本类、不认 mixin，故逐个显式转发）──
    def generate_signal(self):
        return BBOSCMixin.generate_signal(self)

    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry"):
        return BBOSCMixin.get_dynamic_sl_tp(self, direction, entry_price, atr_val, position_type)

    def mark_extreme_entry(self, ticket, entry_signal=None):
        return BBOSCMixin.mark_extreme_entry(self, ticket, entry_signal)

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        return BBOSCMixin.check_partial_exit(self, position, bid, ask)

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        return BBOSCMixin.check_ema20_exit(self, position, bid, ask)

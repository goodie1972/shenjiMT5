# ═══════════════════════════════════════════════════════════════════════
# new_follow_wave v4 · M15 — E2 入场 + X3 结构出场 + 3.0×ATR 硬止损
#
# 与 M30 版共用 strategies/nfw_v4_core.py 的同一份逻辑（NFWV4Mixin），
# 两周期只差结构窗 SWING_BARS（M15=5 / M30=15）与 magic，避免代码漂移。
#
# 组合来源（research/nfw_x3_sl_sweep_result.md）：
#   2×2 交叉证明「v2 的价值在入场、短板在出场」；换出场（X3）在 M15 恒正
#   （3Y +702 净利、均笔 0.84→1.26、PF 1.15→1.25）。X3 原生无止损，
#   补 3.0×ATR 后 M15 3Y 1.22/+1684（仅损失 11% 净利，止损触发率 17.6%，
#   权益 MDD 491→382）。1.0/1.5 倍止损率 61%/44%、利润剩不到四成，已淘汰。
#
# 回测基准（单仓 / bar1 只读 / 价格 round 2 位 / 分批全记账 / 不扣成本）
#   M15 SL3.0：1Y 1.25/+1119  3Y 1.22/+1684  5Y 1.18/+1802  ALL 1.09/+1966
#   扣 0.5/笔：3Y +864；ALL(20y) −3837 → 全样本仅作体制参照，实盘参考 3Y。
#
# 状态：2026-11-09 上纸面（用户决定 M15+M30 都跑，观察一周）。
#       `paper_trading.enabled=true`，magic 662004，max_positions=1。
# ═══════════════════════════════════════════════════════════════════════

import logging

from core.bridge import MT4BridgeBase
from strategies.base import BaseStrategy
from strategies.nfw_v4_core import NFWV4Mixin

logger = logging.getLogger(__name__)

# ── 模块级版本纪律（池条目 magic 对齐 + 策略中心标签/回滚定位）──
STRATEGY_VERSION = "v4.1"
STRATEGY_MAGIC = 662004
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v4.1", "magic": 662004, "date": "2026-11-25",
     "desc": ("【仅观测增强 · 不升版本/不换 magic/不改文件名】进场决策面板 gates 修复：旧版 "
              "generate_signal 把评分位与因子位方向写反（做空单写 score_long=1、因子 label 放进 "
              "factors_long），而信号是 SELL → build_entry_context 只把字符串因子 promote 到 "
              "gates[信号方向]，SELL 单 entry.gates.short=[] → 决策面板「无门禁」（261124014 实证）。"
              "nfw_v4_core.generate_signal 改为按信号方向对齐 (score,factors)。交易逻辑/参数/止损几何零改动。")},
    {"version": "v4.1", "magic": 662004, "date": "2026-11-18",
     "desc": ("入场门禁升级：新增 DI_MAX=10 上限。全量 29 笔纸面交易显示 ADX 15-25+DI>10 "
              "区间 14 笔胜率仅 21%/均亏 -$4，而 ADX 20-25+DI≤10 区间 8 笔 100% 胜率/+205；"
              "此门槛可过滤掉 13/16 笔亏损，PF 1.28→2.75。逻辑在 nfw_v4_core.py，本文件只同步版本号。")},
    {"version": "v4", "magic": 662004, "date": "2026-11-09",
     "desc": "四层链路研发草稿，ADX 上限 30/可切 35；仅 2 个月 snapshot 回测，从未进池。"},
    {"version": "v2", "magic": 662002, "date": "2026-11-07",
     "desc": ("五层链路：① 高低点结构定性提为第 1 层独立 regime；② ADX[15,25)；"
              "③ EMA 相对位置降级为方向读法 + ±DI 同向；④ MFI 同向 + ATR 分位<0.90；"
              "⑤ SL 2.0ATR / 分批 2.0ATR 半仓+保本 / 余仓 1.5ATR trail / 时间止损 12h。"
              "未进池。2×2 交叉显示其短板在出场（2ATR 落袋一半 + 1.5ATR trail 跑得太紧）。")},
    {"version": "v4", "magic": 662004, "date": "2026-11-09",
     "desc": ("入场沿用 v2（E2 五层，回测最大资产），出场整段换成 v3 的 X3："
              "收盘离开轨道后连续3根反向/平移 + 未创新高/低 + 带宽收缩 → 平半仓，"
              "余半仓下一根已闭合 K 线收盘平；**移除 2ATR 分批/保本/1.5ATR trail/12h 时间止损**。"
              "新增 3.0×ATR(14) 硬止损（服务器侧 + 策略侧双道）补尾部："
              "1.0/1.5 倍扫描显示止损率 61%/44%、利润剩不到四成，淘汰；3.0 倍仅损失 11% 净利。"
              "M15 3Y PF 1.15→1.22、净利 +1188→+1684、最差单笔 −143.5→−99.7、MDD 491→382。"
              "共用逻辑抽到 strategies/nfw_v4_core.py，M15/M30 同一份代码。")},
]


class new_follow_wave_m15(NFWV4Mixin, BaseStrategy):
    """new_follow_wave v4 M15 — 结构趋势跟随（E2 入 / X3 出 / 3ATR 止损）"""

    name = "new_follow_wave_m15"
    default_timeframe = "M15"
    legacy_magics: list[int] = []

    STRATEGY_VERSION = STRATEGY_VERSION
    STRATEGY_MAGIC = STRATEGY_MAGIC
    STRATEGY_LEGACY_MAGICS = STRATEGY_LEGACY_MAGICS
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe or self.default_timeframe)
        self._nfw_init()

    # ── 契约入口（显式转发到共用逻辑层：契约校验按 AST 只看本类，
    #    不认 mixin 里的实现，故此处必须逐个显式声明；逻辑仍只有一份）──
    def generate_signal(self):
        return NFWV4Mixin.generate_signal(self)

    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry"):
        return NFWV4Mixin.get_dynamic_sl_tp(self, direction, entry_price, atr_val, position_type)

    def mark_extreme_entry(self, ticket, entry_signal=None):
        return NFWV4Mixin.mark_extreme_entry(self, ticket, entry_signal)

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        return NFWV4Mixin.check_partial_exit(self, position, bid, ask)

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        return NFWV4Mixin.check_ema20_exit(self, position, bid, ask)

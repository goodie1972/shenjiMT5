# ═══════════════════════════════════════════════════════════════════════
# new_follow_wave v4 · M30 — E2 入场 + X3 结构出场 + 3.0×ATR 硬止损
#
# 与 M15 版共用 strategies/nfw_v4_core.py 的同一份逻辑（NFWV4Mixin），
# 两周期只差结构窗 SWING_BARS（M15=5 / M30=15）与 magic，避免代码漂移。
#
# 为什么 M30 必须配 3.0×ATR 止损（不能裸用 X3）：
#   修正 2×2 重复记账后，M30 上「只换出场→X3」是 −375 / +12 / −19 / −259，
#   即裸 X3 在 M30 等于白换（与 X2 打平）。加 3.0×ATR 后：
#   3Y 1.30→1.36、净利 +1323→+1563、最差单笔 −197.6→−72.3 —— 反超 X2。
#   机制不是止损本身盈利，而是单仓下提前离场把仓位腾给后续信号
#   （止损触发率 18.3%，对成本敏感：扣 0.5/笔后 3Y 仍 +1230，ALL −162）。
#
# 回测基准（单仓 / bar1 只读 / 价格 round 2 位 / 分批全记账 / 不扣成本）
#   M30 SL3.0：1Y 1.31/+771  3Y 1.36/+1563  5Y 1.28/+1518  ALL 1.16/+2015
#   FollowAve 铁律：M15/M30 双周期同向（3Y/5Y 双正），实盘参考 3Y、风控看 5Y。
#
# 状态：2026-11-09 上纸面（用户决定 M15+M30 都跑，观察一周）。
#       `paper_trading.enabled=true`，magic 662005，max_positions=1。
# ═══════════════════════════════════════════════════════════════════════

import logging

from core.bridge import MT4BridgeBase
from strategies.base import BaseStrategy
from strategies.nfw_v4_core import NFWV4Mixin

logger = logging.getLogger(__name__)

# ── 模块级版本纪律（池条目 magic 对齐 + 策略中心标签/回滚定位）──
STRATEGY_VERSION = "v4.1"
STRATEGY_MAGIC = 662005
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v4.1", "magic": 662005, "date": "2026-11-25",
     "desc": ("【仅观测增强 · 不升版本/不换 magic/不改文件名】进场决策面板 gates 修复（与 M15 版同步）："
              "旧版 generate_signal 把评分位与因子位方向写反（做空单 score_long=1、因子 label 进 "
              "factors_long，而信号是 SELL）→ build_entry_context 只把字符串因子 promote 到 "
              "gates[信号方向]，SELL 单 entry.gates.short=[] → 决策面板「无门禁」（261124014 实证）。"
              "nfw_v4_core.generate_signal 改为按信号方向对齐 (score,factors)。交易逻辑/参数/止损几何零改动。")},
    {"version": "v4.1", "magic": 662005, "date": "2026-11-18",
     "desc": ("入场门禁升级：新增 DI_MAX=10 上限（与 M15 版同步）。nfw_v4_core.py 已更新，"
              "本文件只同步版本号。M30 当前样本少（7笔全亏），待观察；此变更不改变已有盈利交易的判定结果。")},
    {"version": "v4", "magic": 662005, "date": "2026-11-09",
     "desc": "四层链路研发草稿（M15），从未进池。"},
    {"version": "v2", "magic": 662002, "date": "2026-11-07",
     "desc": "五层链路（M15）。未进池。2×2 交叉显示短板在出场。"},
    {"version": "v4", "magic": 662005, "date": "2026-11-09",
     "desc": ("M30 首版：入场 E2（结构窗 SW=15）+ 出场 X3（连续3根离开轨道反向/平移 + "
              "未创新低 + 带宽收缩 → 平半仓，余仓次根收盘平）+ 3.0×ATR 硬止损。"
              "移除 v2 的 2ATR 分批/保本/1.5ATR trail/12h 时间止损。"
              "裸 X3 在 M30 与 X2 打平（3Y +12），加 3ATR 止损后 1.36/+1563 反超；"
              "最差单笔 −197.6→−72.3。与 M15 版共用 nfw_v4_core.py。")},
]


class new_follow_wave_m30(NFWV4Mixin, BaseStrategy):
    """new_follow_wave v4 M30 — 结构趋势跟随（E2 入 / X3 出 / 3ATR 止损）"""

    name = "new_follow_wave_m30"
    default_timeframe = "M30"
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

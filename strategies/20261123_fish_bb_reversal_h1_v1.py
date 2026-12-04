"""
fish BB 假突破反转（H1）—— 破轨回落 + 阴线实体 + 中轨 DI 收敛 + 到轨趋势续持
================================================================================
共享核心：strategies/fish_bb_core.py（与 M30 版同一份逻辑，仅参数不同）。

【规则】
入场：过去 1~3 根有 bar 收盘破 BB 上/下轨；首次回落根收盘回到「自己的轨道」内侧；
      回落根为阴线实体（做多也要求阴线——回测口径，未经对称形态单独验证）；
      ADX∈[20,25)。入场不看 DI。
中轨：价格触及中轨时，两 DI 相向收敛（近 3 根）且差值 ≤3 → 持有等另一轨，否则离场。
到轨：到另一轨后观察 2 根，ADX 较触轨根上升 ≥1 且中轨同向（|Δmid|/带宽 ≥0.3%）
      → 续持到反向穿越中轨 / ADX 连续 2 根回落 / 续持满 60 根；否则观察末离场。
风控：无时间止损；硬 SL = entry ∓ 3×ATR0（服务器侧，TP=0）；引擎保护层强制接管
      （BE 1×ATR0 / 分批 2×ATR0 平 50% / 分批后 trail 1.5 / 未分批 trail 2.5）。

【回测】DB H1 2026 数据，28 笔，信号层基线净 +921 / PF2.11；
硬 SL3 + 全套保护层后净 +892 / PF7.04（保本平局放大 PF，看净利/MDD）/ MDD−143。
详见 research/fish_bb_reversal_H1_strategy.md 与 fish_bb_reversal_entry_study.md。
"""
import threading

from core.bridge import MT4BridgeBase
from strategies.base import BaseStrategy
from strategies.fish_bb_core import FishBBCoreMixin

STRATEGY_VERSION = "v1"
STRATEGY_MAGIC = 880702
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 880702, "date": "2026-11-23",
     "desc": ("首版上线：BB 假突破反转 H1。破轨回落 + 阴线实体 + ADX[20,25) 入场；"
              "中轨 DI 收敛(差≤3)才持有；到轨观察2根 ADX 放大≥1 + 中轨同向才续持。"
              "硬 SL 3×ATR0（仅服务器侧 SL，不挂 TP）+ 引擎保护层全套强制接管，"
              "无时间止损。信号层基线 PF2.11；叠加风控后净+892 / MDD−143。"
              "新 magic 880702（价格回归类 PP88/NN07/VV02），不接管旧 fish_eaten_v5 持仓。")},
]


class fish_bb_reversal_h1(FishBBCoreMixin, BaseStrategy):
    """fish BB 假突破反转 H1：阴线实体 + ADX 边缘区 + 中轨 DI 过滤。"""

    name = "fish_bb_reversal_h1"
    default_timeframe = "H1"
    TIMEFRAME = "H1"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    STRATEGY_VERSION = STRATEGY_VERSION
    STRATEGY_MAGIC = STRATEGY_MAGIC
    STRATEGY_LEGACY_MAGICS = STRATEGY_LEGACY_MAGICS
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    # 信号层参数（与 backtest/fish_bb_reversal_final_v1.py 对齐）
    ENTRY_MODE = "yin"
    ADX_MIN = 20.0
    ADX_MAX = 25.0
    AMP = 1.0
    OBS_WIN = 2

    # 硬止损（入场冻结 ATR0）
    SL_ATR_MULT = 3.0

    # 引擎保护层（规范 §1.2.1：全套强制启用，禁止 PROTECTION_TICK=False）
    PARTIAL_TP_ATR = 2.0
    PARTIAL_TP_FRAC = 0.5
    PARTIAL_TP_MIN_LOTS = 2.0
    PARTIAL_TRAIL_ATR = 1.5
    TRAIL_ATR = 2.5
    PROTECTION_BE_TRIGGER_ATR = 1.0
    PROTECTION_TRAIL_ATR = 2.5
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe or self.default_timeframe)
        self._exit_state: dict = {}
        self._state_lock = threading.Lock()
        self._last_flush_ts: float = 0.0
        self._state_warned = False
        self._last_exit_detail: dict | None = None
        self._last_signal_bar_ts: int | None = None
        self._fish_load_state()

    # ── 契约钩子（AST 审核只看本类，显式转发）──
    def generate_signal(self):
        return self._fish_generate_signal()

    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry"):
        return self._fish_sl_tp(direction, entry_price, atr_val, position_type)

    def mark_extreme_entry(self, ticket, entry_signal=None):
        return FishBBCoreMixin.mark_extreme_entry(self, ticket, entry_signal)

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        return FishBBCoreMixin.check_partial_exit(self, position, bid, ask)

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        return FishBBCoreMixin.check_ema20_exit(self, position, bid, ask)

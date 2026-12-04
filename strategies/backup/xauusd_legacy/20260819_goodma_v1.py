"""
GoodMA v1 — 60MA 方向 + 回踩入场
====================================
来源: https://github.com/Yumerain/EA-MQL4  Experts/GoodMA.mq4
核心逻辑：
- 60 SMA 方向（当前均线 > 前一根 → up）
- 多头方向价格回踩 ≤ 60SMA 开多；空头方向价格反弹 ≥ 60SMA 开空
- 方向反转 K 线平仓，其余由 BaseStrategy 统一出场（trail/hard）
"""
import logging
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v2.2"
STRATEGY_MAGIC = 880401
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v2.2", "magic": 880401, "date": "2026-09-11",
     "desc": ("🔴 修第二层死因：_get_prev_sma 对 get_cache() 返回的 dict 调 getattr"
              "('_indicator_cache') 永远 None → 回退用当前值近似 → 间距永远 0 → 永远"
              "\"趋势强度不足\"跳过。v2.2 改跨轮次记忆：记录每根已闭合 bar1 的 SMA 值，"
              "换根时旧值即 prev（纯记忆非自算，不依赖 DB sma_60 历史积累；启动后首个"
              " H1 周期内方向判定不可用属正常）。")},
    {"version": "v2", "magic": 880401, "date": "2026-09-11",
     "desc": ("🔴 修上线 23 天零开仓：依赖的 DataFactory 动态键 sma_60 不在指标白名单，"
              "get_indicator 返回 None 后静默 return，入场逻辑从未执行。fail-loud：关键指标"
              "缺失打 warning（限一次）。配合 DataFactory v9（SMA 补 37/60）修复。")},
    {"version": "v1", "magic": 880401, "date": "2026-08-19",
     "desc": "初始移植：Yumerain/EA-MQL4 GoodMA.mq4 60MA 方向 + 回踩入场"},
]


class GoodMAStrategy(BaseStrategy):
    """GoodMA — 60MA 方向 + 回踩入场"""

    name = "goodma"
    default_timeframe = "H1"
    TIMEFRAME = "H1"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ── 参数 ──
    DIR_MA_PERIOD = 60        # 方向均线周期
    ENTRY_MA_PERIOD = 60      # 入场均线周期（与方向共用）
    MIN_TREND_STRENGTH = 0.5  # 最小均线间距（美元）
    MIN_ENTRY_DISTANCE = 0.3  # 最小入场距离（美元）

    # ── 风控 ──
    FIXED_LOTS = 0.01
    MAX_SLIPPAGE = 30

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._last_direction: Optional[str] = None
        self._indicator_warned = False
        self._sma_track: dict = {}   # period -> {bar1_time, cur, prev}（v2.2 跨轮次记忆）

    def _warn_indicator_missing(self, detail: str):
        """fail-loud：关键指标缺失只警告一次（v2 前是静默 return，导致 23 天零开仓）"""
        if not self._indicator_warned:
            self._indicator_warned = True
            logger.warning(f"[{self.name}] 关键指标缺失，入场判定无法进行: {detail} "
                           f"（检查 DataFactory 指标白名单，需 ≥v9）")

    # ─────────────── 辅助 ───────────────

    def _get_sma(self, period: int) -> Optional[float]:
        key = f"sma_{period}"
        return self.get_indicator(key)

    def _get_prev_sma(self, period: int, bar1_time, cur_val: float) -> Optional[float]:
        """获取上一根已闭合 bar1 的 SMA（v2.2：跨轮次记忆）。

        死因链：v1 对 get_cache() 返回的 dict 调 getattr 永远 None → 回退"用当前值
        近似"→ 间距永远 0；v2.1 改 get_indicator_series 但 sma_60 当天才进白名单，
        DB 历史要一小时一根积累，短期只有 1 根。v2.2 直接在策略内记忆每根已闭合
        bar1 的 SMA 值（换根时旧 cur 即 prev）——纯记忆非自算，不依赖 DB 积累。
        启动后首个 H1 周期内 prev 不可得（历史无 sma_60），此后完全自洽。
        """
        st = self._sma_track.get(period)
        if st is None or st.get("bar1_time") != bar1_time:
            prev = st.get("cur") if st else None
            self._sma_track[period] = {"bar1_time": bar1_time, "cur": cur_val, "prev": prev}
            return prev
        st["cur"] = cur_val
        return st.get("prev")

    # ─────────────── 入场逻辑 ───────────────

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < self.DIR_MA_PERIOD + 5:
            return None

        bar1 = candles[-2]   # 已闭合 K 线（确认性判定只看 bar1）
        price = bar1.close

        # 获取 60 SMA
        ma_dir = self._get_sma(self.DIR_MA_PERIOD)
        if ma_dir is None or ma_dir <= 0:
            self._warn_indicator_missing(f"sma_{self.DIR_MA_PERIOD} 不可用")
            return None

        # 判断方向：当前 SMA > 前一根 → UP（v2.2：跨轮次记忆取前一根已闭合值）
        ma_prev = self._get_prev_sma(self.DIR_MA_PERIOD, bar1.time, ma_dir)
        if ma_prev is None or ma_prev <= 0:
            self._warn_indicator_missing(
                f"sma_{self.DIR_MA_PERIOD} 前值未积累（启动后首个 H1 周期内正常，等待换根）")
            return None

        direction = "UP" if ma_dir > ma_prev else "DOWN"
        self._last_direction = direction

        gap = abs(ma_dir - ma_prev)
        logger.info(f"[{self.name}] SMA{self.DIR_MA_PERIOD}={ma_dir:.2f} 前SMA={ma_prev:.2f} 方向={direction} 间距={gap:.2f}")

        # 趋势强度不足
        if gap < self.MIN_TREND_STRENGTH:
            logger.info(f"[{self.name}] 趋势强度不足，跳过")
            return None

        if direction == "UP":
            # 多头：价格回踩 ≤ 60SMA 时入场
            if price <= ma_dir and price >= ma_dir - self.MIN_ENTRY_DISTANCE:
                logger.info(f"[{self.name}] 信号做多: 价格 {price:.2f} 回踩 SMA{ma_dir:.2f}")
                return (OrderType.BUY, 1, 0, ["GOODMA-LONG"], [], {})
            else:
                logger.debug(f"[{self.name}] 多头方向等待回踩: 价格 {price:.2f} > SMA {ma_dir:.2f}")
        else:
            # 空头：价格反弹 ≥ 60SMA 时入场
            if price >= ma_dir and price <= ma_dir + self.MIN_ENTRY_DISTANCE:
                logger.info(f"[{self.name}] 信号做空: 价格 {price:.2f} 反弹 SMA{ma_dir:.2f}")
                return (OrderType.SELL, 0, 1, [], ["GOODMA-SHORT"], {})
            else:
                logger.debug(f"[{self.name}] 空头方向等待反弹: 价格 {price:.2f} < SMA {ma_dir:.2f}")

        return None

    # ─────────────── SL/TP ───────────────

    def get_dynamic_sl_tp(self, direction: str, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        """ATR 倍数止损止盈"""
        if atr_val is None or atr_val <= 0:
            atr_val = 10.0
        # 原版：SL=200 点 (20美元), TP=500 点 (50美元)
        # 用 ATR 版本替代
        stop_dist = max(atr_val * 2.0, 15.0)
        take_dist = max(atr_val * 3.5, 35.0)
        if direction == OrderType.BUY:
            return entry_price - stop_dist, entry_price + take_dist
        else:
            return entry_price + stop_dist, entry_price - take_dist

    # ─────────────── 出场逻辑 ───────────────

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """由引擎依据固定 SL/TP 处理出场"""
        return False

    def mark_extreme_entry(self, ticket: int | str):
        pass
# -*- coding: utf-8 -*-
"""Trend Confluence M30 v2 — 4 因子 AND 门 · 严格顺势 · 紧出场
================================================================================
设计哲学（继承 6 月 gold_auto_research v5/v7 与 sanqing_h1 v7 的高胜共识逻辑）
--------------------------------------------------------------------------------
6 月胜率 86%+ 的三件套共同特征：
  (a) 入场 = **多因子 AND 门**（不是加法打分，是"每一层都要过"）
  (b) 出场 = **双重 ATR**（顺势放宽 / 逆势收紧）+ profit_drawdown 25%
  (c) 反向拦截 = BB+RSI 超买超卖 + 价格偏离 ×ATR + Position Gate

v2 变化（10-11 网格扫描 + 边界探测 + 双周期/3 年验证，20 年 30+ 参数组合）：
  - 移除 G5 HTF 门（H1 EMA50 方向过滤）：回测证实**负贡献**——它把黄金长牛中的
    多头利润全部滤掉（v1 多头 -85 → 移除后 +508）
  - G3 放宽：ADX_MIN 22→18、DI_DIFF_MIN 3.0→2.0
  - G4 放宽：RSI_HI 70→72、DEV_ATR_MAX 3.0→4.0
  - 出场收紧（**主要增益来源**）：trail 顺势 2.0→1.0 / 逆势 1.0→0.8；
    硬止损统一 2.0×ATR（顺势 4.0→2.0）
  - cooldown 1h→2h
  最优解处于平台区（tw0.8~1.0 × hw2.0~2.5 × cd4 结果相近），非孤点。

4 个 AND 门：
  G1 TREND   : EMA21 > EMA50 且 EMA50 斜率向上 2 根（趋势确立且未衰减）
  G2 MOMENTUM: MACD>signal 且 stoch_5_3_3 之 k>d（动能同向共振）
  G3 VOL     : ADX > 18 且 (PDI−NDI 同向 > 2)（波动活性 + DI 一致）
  G4 SAFETY  : RSI10 ∈ (35, 72) 且 价格偏离 EMA21 ≤ 4×ATR（不过度延伸）

4 门全过 → BUY；反向 → SELL。任一缺失即 NO TRADE。

出场（策略侧主动；SL 由服务器侧兜底）：
  ① 保本出场：走过 ≥0.3×ATR 盈利后回到成本附近 → breakeven
  ② profit_drawdown 25%：peak 后回撤 25% 即离场（继承自 base，可由运行时配置）
  ③ ATR trailing：顺势 1.0×ATR / 逆势 0.8×ATR（紧出场是本轮最大增益）
  ④ 硬止损兜底：统一 2.0×ATR

回测依据（backtest/new_strategies_grid.py / grid2.py / new_strategies_bt.py，data/kline 2006-2026）
--------------------------------------------------------------------------------
  v1→v2（20 年全样本，0.01 手、$0.30 点差/笔）：
    Sharpe 0.18→0.43、ExTop5 -181→+508（转正）、PnL +361→+1109、年度正 9/20→14/20、
    Period A/B 同向（+463/+627）、多空双正（+508/+600）。
  近 3 年（用户口径）：n=336、PF 1.44、Sharpe 0.70、Calmar 1.11、去Top5 +63；近 1 年 Sharpe 1.28。
  ⚠️ FollowAve 双周期（M30/M15/H1）验证 FAIL（7/9）——优势是 M30 专属出场时序，
     不可迁移其他周期；池内禁用，仅作设计参考/纸面观察候选。

版本纪律：本文件属 strategies/，任何参数改动须升 STRATEGY_VERSION 并追加 CHANGELOG。

作者: goodie1972  |  状态: 入库留档（策略池内 enabled=false）
"""
import logging
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v2"
STRATEGY_MAGIC = 661801
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v2", "magic": 661801, "date": "2026-10-11",
     "desc": ("网格回测优化版：ADX_MIN 22→18、DI_DIFF 3→2、移除 H1 EMA50 HTF 门（负贡献）、"
              "RSI_HI 70→72、DEV_ATR 3→4、出场收紧 trail 顺势 2.0→1.0 / 逆势 1.0→0.8、"
              "硬止损统一 2.0×ATR、cooldown 1h→2h。"
              "20年回测：Sharpe 0.18→0.43、ExTop5 -181→+508、PnL +361→+1109、14/20 年为正。"
              "回测脚本 backtest/new_strategies_grid.py / grid2.py。")},
    {"version": "v1", "magic": 661801, "date": "2026-10-10",
     "desc": ("首次入库：5 因子 AND 门（TREND/MOMENTUM/VOL/SAFETY/HTF 全部通过才触发），"
              "H1 EMA50 方向过滤 + Position Gate + 极端偏离拦截。"
              "出场=保本 + profit_drawdown 25% + ATR trailing 顺势 2.0 / 逆势 1.0 + 硬止损 4.0 / 2.0。"
              "设计目标=复现 6 月 gold_auto_research 高胜逻辑（90% WR）；未跑 FollowAve，池内禁用留档。")},
]


class TrendConfluenceM30Strategy(BaseStrategy):
    """Trend Confluence M30 v2 — 4 因子 AND 门严格顺势 + 紧出场"""

    name = "trend_confluence_m30"
    default_timeframe = "M30"
    TIMEFRAME = "M30"

    # ── G3 波动门（v2 放宽） ──
    ADX_MIN = 18            # ADX 下限（v1: 22）
    DI_DIFF_MIN = 2.0       # PDI-NDI 同向差值下限（v1: 3.0）

    # ── G4 安全阀（v2 略放宽） ──
    RSI_LO = 35.0           # 多头 RSI 下限（<35 允许做空反弹前不入场）
    RSI_HI = 72.0           # 多头 RSI 上限（v1: 70）
    DEV_ATR_MAX = 4.0       # 价格相对 EMA21 偏离上限（×ATR）（v1: 3.0）

    # ── G1 趋势确认（EMA50 斜率回看根数） ──
    EMA50_SLOPE_LOOK = 2

    # ── Position Gate（继承自 base，用 M30 40 根看价格位置） ──
    POSITION_GATE_BOTTOM = 0.10
    POSITION_GATE_TOP = 0.90

    # ── 出场（v2 全面收紧：紧 trailing 是主要增益来源） ──
    TRAIL_ATR_WITH = 1.0    # 顺势 trailing（v1: 2.0）
    HARD_ATR_WITH = 2.0     # 顺势硬止损（v1: 4.0）
    TRAIL_ATR_AGAINST = 0.8  # 逆势 trailing（v1: 1.0）
    HARD_ATR_AGAINST = 2.0  # 逆势硬止损（v1: 2.0，v2 与顺势统一）

    # 保本延迟：M30 一根 30 分钟，前 30 分钟不激活保本，让硬止损兜底
    BREAKEVEN_DELAY_SECONDS = 1800

    # 同向冷却（秒）：盈利出场后 2 小时（M30 4 根）再允许同向开仓（v1: 1h）
    COOLDOWN_SECONDS = 7200

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._trail_data: dict[int, dict] = {}
        self._last_exit_detail: Optional[dict] = None
        self._last_profit_exit_time: dict[str, float] = {"BUY": 0.0, "SELL": 0.0}
        self.breakeven_delay_seconds = self.BREAKEVEN_DELAY_SECONDS

    # ═══════════════ 辅助 ═══════════════

    def _warn_once(self, detail: str) -> None:
        """关键指标缺失：一次性警告（历史教训：静默 return 造成 23 天零开仓）"""
        if not getattr(self, "_indicator_warned", False):
            self._indicator_warned = True
            logger.warning(f"[{self.name}] 关键指标缺失: {detail}")

    def _check_cooldown(self, direction: str) -> bool:
        """同向冷却：盈利出场后 COOLDOWN_SECONDS 秒内不再同向入场"""
        if not self.COOLDOWN_SECONDS:
            return True
        last = self._last_profit_exit_time.get(direction, 0.0)
        if last <= 0:
            return True
        elapsed = time.time() - last
        if elapsed < self.COOLDOWN_SECONDS:
            logger.info(f"[{self.name}] {direction} 冷却中，剩余 {self.COOLDOWN_SECONDS - elapsed:.0f}s")
            return False
        return True

    # ═══════════════ Signal generation ═══════════════

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 60:
            return (None, 0, 0, [], [], {})

        closes = self.get_close_prices()
        close = closes[-1]
        n = len(closes)

        # ── 基础指标（bar1 已闭合 K 线；base.get_indicator 契约） ──
        ema21 = self.get_indicator("ema_21")
        ema50 = self.get_indicator("ema_50")
        atr_val = self.get_indicator("atr")
        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        rsi = self.get_indicator("rsi_10")
        bb = self.get_indicator("bb") or {}
        price_pos = self.get_indicator("price_position")
        macd_data = self.get_indicator("macd") or {}
        stoch_data = self.get_indicator("stoch_5_3_3") or {}

        # fail-loud：核心指标缺失即返回空信号，避免下游误判
        missing = []
        if ema21 is None: missing.append("ema_21")
        if ema50 is None: missing.append("ema_50")
        if atr_val is None or atr_val <= 0: missing.append("atr")
        if adx is None: missing.append("adx")
        if pdi is None or ndi is None: missing.append("pdi/ndi")
        if rsi is None: missing.append("rsi_10")
        if macd_data.get("macd") is None or macd_data.get("signal") is None: missing.append("macd")
        if stoch_data.get("k") is None or stoch_data.get("d") is None: missing.append("stoch")
        if missing:
            self._warn_once("missing: " + ",".join(missing))
            return (None, 0, 0, [], [], {"close": round(close, 2), "_missing": missing})

        # EMA50 斜率序列（用于 G1：连续向上/向下 2 根才算确立）
        ema50_series = self.get_indicator_series("ema_50", self.EMA50_SLOPE_LOOK + 1)
        if len(ema50_series) < 2:
            return (None, 0, 0, [], [], {"close": round(close, 2), "_ema50_series_short": True})
        ema50_slope_up = all(ema50_series[i] > ema50_series[i - 1] for i in range(1, len(ema50_series)))
        ema50_slope_dn = all(ema50_series[i] < ema50_series[i - 1] for i in range(1, len(ema50_series)))

        macd_val = macd_data.get("macd")
        macd_sig = macd_data.get("signal")
        stoch_k = stoch_data.get("k")
        stoch_d = stoch_data.get("d")

        # ── 4 因子 AND 门计算（v2：移除 G5 HTF 门） ──

        # G1 TREND：EMA21 > EMA50 且 EMA50 连续上行 N 根
        trend_up = (ema21 > ema50) and ema50_slope_up
        trend_dn = (ema21 < ema50) and ema50_slope_dn

        # G2 MOMENTUM：MACD 与 Stoch 同向共振
        macd_up = macd_val > macd_sig
        macd_dn = macd_val < macd_sig
        stoch_up = stoch_k > stoch_d
        stoch_dn = stoch_k < stoch_d
        momentum_up = macd_up and stoch_up
        momentum_dn = macd_dn and stoch_dn

        # G3 VOL：ADX > 18 且 PDI-NDI 差 > 2 同向（v2 放宽）
        vol_active = adx > self.ADX_MIN
        di_diff = pdi - ndi
        vol_up = vol_active and di_diff > self.DI_DIFF_MIN
        vol_dn = vol_active and di_diff < -self.DI_DIFF_MIN

        # G4 SAFETY：RSI 未极端 + 偏离不超过 4×ATR + 不在 BB 外沿极端（v2 放宽）
        dev = (close - ema21) / atr_val
        bb_up = bb.get("upper")
        bb_dn_val = bb.get("lower")

        safe_up = (rsi <= self.RSI_HI) and (dev <= self.DEV_ATR_MAX)
        safe_dn = (rsi >= (100 - self.RSI_HI)) and (dev >= -self.DEV_ATR_MAX)

        # RSI 极端反向拦截：RSI<=35 独立禁空；RSI>=65 独立禁多
        if rsi >= 65:
            safe_up = False
        if rsi <= 35:
            safe_dn = False

        # BB 上/下轨极端拦截（可选）
        if bb_up is not None and close > bb_up:
            safe_up = False
        if bb_dn_val is not None and close < bb_dn_val:
            safe_dn = False

        # ── Position Gate（继承 base 逻辑，此处仅诊断日志） ──
        lookback = min(40, n)
        price_pos = 0.5
        if n >= 40:
            recent_high = max(c.high for c in candles[-lookback:])
            recent_low = min(c.low for c in candles[-lookback:])
            pos_local = (close - recent_low) / (recent_high - recent_low) if recent_high > recent_low else 0.5
            # 极端位置反向禁入
            if pos_local < self.POSITION_GATE_BOTTOM:
                safe_dn = False
            if pos_local > self.POSITION_GATE_TOP:
                safe_up = False
            price_pos = pos_local

        # ── 综合判定（v2：无 HTF 门） ──
        buy_ok = trend_up and momentum_up and vol_up and safe_up
        sell_ok = trend_dn and momentum_dn and vol_dn and safe_dn

        signal = None
        long_factors = []
        short_factors = []

        if trend_up: long_factors.append("TREND-UP")
        if momentum_up: long_factors.append("MOM-UP")
        if vol_up: long_factors.append("VOL-UP")
        if safe_up: long_factors.append("SAFE-UP")

        if trend_dn: short_factors.append("TREND-DN")
        if momentum_dn: short_factors.append("MOM-DN")
        if vol_dn: short_factors.append("VOL-DN")
        if safe_dn: short_factors.append("SAFE-DN")

        if buy_ok:
            if not self._check_cooldown("BUY"):
                signal = None
            else:
                signal = OrderType.BUY
        elif sell_ok:
            if not self._check_cooldown("SELL"):
                signal = None
            else:
                signal = OrderType.SELL

        logger.info(
            f"[{self.name}] close={close:.2f} | T={'▲' if trend_up else '▼' if trend_dn else '-'}"
            f" M={'▲' if momentum_up else '▼' if momentum_dn else '-'}"
            f" V={'▲' if vol_up else '▼' if vol_dn else '-'}"
            f" S={'▲' if safe_up else '▼' if safe_dn else '-'}"
            f" | sig={signal if signal is None else signal.value}"
        )

        indicator_values = {
            "close": round(close, 2),
            "ema21": round(ema21, 2),
            "ema50": round(ema50, 2),
            "atr": round(atr_val, 2),
            "adx": round(adx, 1),
            "pdi": round(pdi, 1),
            "ndi": round(ndi, 1),
            "rsi": round(rsi, 1),
            "dev_atr": round(dev, 2),
            "price_position": round(price_pos, 3),
        }

        return (signal, len(long_factors), len(short_factors), long_factors, short_factors, indicator_values)

    # ═══════════════ SL/TP ═══════════════

    def _is_with_trend(self, is_buy: bool) -> bool:
        """当前 EMA21 vs EMA50 是否与持仓方向同向"""
        ema21 = self.get_indicator("ema_21")
        ema50 = self.get_indicator("ema_50")
        if ema21 is None or ema50 is None:
            return False
        return (ema21 > ema50) if is_buy else (ema21 < ema50)

    def get_dynamic_sl_tp(self, direction: OrderType, entry_price: float) -> tuple[float, float]:
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            # ATR 缺失：默认 5% 止损
            if direction == OrderType.BUY:
                return round(entry_price * 0.95, 2), 0
            return round(entry_price * 1.05, 2), 0

        is_buy = direction == OrderType.BUY
        with_trend = self._is_with_trend(is_buy)
        hard_atr = self.HARD_ATR_WITH if with_trend else self.HARD_ATR_AGAINST
        dist = atr_val * hard_atr

        # TP 交回策略侧管理（返回 0 表示不设服务器 TP，仅靠 check_ema20_exit 主动出场）
        if is_buy:
            return round(entry_price - dist, 2), 0
        return round(entry_price + dist, 2), 0

    # ═══════════════ 主动出场 ═══════════════

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """
        四层出场（顺序）：
          ① 保本（继承 base._check_breakeven_exit，含 breakeven_delay 支持）
          ② profit_drawdown 25%（继承 base 配置）
          ③ ATR trailing（v2：顺势 1.0×ATR / 逆势 0.8×ATR）
          ④ 硬止损兜底（统一 2.0×ATR）
        """
        ticket = position.ticket
        is_buy = position.order_type in ("OP_BUY", "BUY")

        # 初始化 trail 状态
        if ticket not in self._trail_data:
            with_trend = self._is_with_trend(is_buy)
            self._trail_data[ticket] = {
                "entry": position.open_price,
                "highest": position.open_price if is_buy else 0,
                "lowest": position.open_price if not is_buy else float("inf"),
                "peak_profit": 0.0,
                "entry_time": time.time(),
                "with_trend_init": with_trend,
            }

        td = self._trail_data[ticket]
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return False

        entry = td["entry"]
        if is_buy:
            td["highest"] = max(td["highest"], bid)
            current_profit = bid - entry
            loss = entry - bid
        else:
            td["lowest"] = min(td["lowest"], ask)
            current_profit = entry - ask
            loss = ask - entry

        # 更新 peak_profit（仅在未大幅跑远时才更新，避免噪声）
        if abs(current_profit) < atr_val * 10:
            td["peak_profit"] = max(td["peak_profit"], current_profit)

        # ① 保本出场
        if self._check_breakeven_exit(td, current_profit, atr_val, entry, is_buy):
            logger.info(f"[{self.name}] {'BUY' if is_buy else 'SELL'} Breakeven ticket={ticket}")
            self._last_exit_detail = {"exit_type": "breakeven", "profit": round(current_profit, 2)}
            self._last_profit_exit_time["BUY" if is_buy else "SELL"] = time.time()
            del self._trail_data[ticket]
            return True

        # ② Profit drawdown
        pdd = self.profit_drawdown_pct
        if self.profit_drawdown_enabled and td["peak_profit"] > atr_val * self.profit_drawdown_min_peak_atr:
            profit_ratio = current_profit / td["peak_profit"] if td["peak_profit"] > 0 else 0
            if profit_ratio < (1 - pdd):
                logger.info(f"[{self.name}] ProfitDD ticket={ticket} profit=${current_profit:.2f} peak=${td['peak_profit']:.2f}")
                self._last_exit_detail = {
                    "exit_type": "profit_drawdown",
                    "peak_profit": round(td["peak_profit"], 2),
                    "current_profit": round(current_profit, 2),
                }
                self._last_profit_exit_time["BUY" if is_buy else "SELL"] = time.time()
                del self._trail_data[ticket]
                return True

        # ③④ ATR trailing / 硬止损（顺逆势分开）
        with_trend_now = self._is_with_trend(is_buy)
        trail_atr = self.TRAIL_ATR_WITH if with_trend_now else self.TRAIL_ATR_AGAINST
        hard_atr = self.HARD_ATR_WITH if with_trend_now else self.HARD_ATR_AGAINST

        if is_buy:
            drawdown = td["highest"] - bid
            if drawdown > atr_val * trail_atr and current_profit > 0:
                self._last_exit_detail = {
                    "exit_type": "trail_stop", "profit": round(current_profit, 2),
                    "drawdown": round(drawdown, 2), "atr": round(atr_val, 2),
                    "trail_mult": trail_atr,
                }
                self._last_profit_exit_time["BUY"] = time.time()
                del self._trail_data[ticket]
                return True
            if current_profit <= 0 and loss > atr_val * hard_atr:
                self._last_exit_detail = {
                    "exit_type": "hard_stop", "loss": round(loss, 2),
                    "atr": round(atr_val, 2), "hard_mult": hard_atr,
                }
                del self._trail_data[ticket]
                return True
        else:
            rally = ask - td["lowest"]
            if rally > atr_val * trail_atr and current_profit > 0:
                self._last_exit_detail = {
                    "exit_type": "trail_stop", "profit": round(current_profit, 2),
                    "rally": round(rally, 2), "atr": round(atr_val, 2),
                    "trail_mult": trail_atr,
                }
                self._last_profit_exit_time["SELL"] = time.time()
                del self._trail_data[ticket]
                return True
            if current_profit <= 0 and loss > atr_val * hard_atr:
                self._last_exit_detail = {
                    "exit_type": "hard_stop", "loss": round(loss, 2),
                    "atr": round(atr_val, 2), "hard_mult": hard_atr,
                }
                del self._trail_data[ticket]
                return True

        self._last_exit_detail = None
        return False

    @staticmethod
    def _verify_entry(signal: dict, tick_price: float, latest: dict) -> bool:
        """运动员入场验证：tick 价格不能反向偏离 EMA21 超过 0.3×ATR"""
        direction = signal.get("direction", "BUY")
        ema21 = latest.get("ema_21") or signal.get("indicator_values", {}).get("ema21")
        atr = latest.get("atr") or signal.get("indicator_values", {}).get("atr")
        if ema21 is None or atr is None or atr <= 0:
            return True  # 数据缺失不阻断
        dev = tick_price - ema21
        threshold = atr * 0.3
        if direction == "BUY":
            return dev > -threshold
        return dev < threshold

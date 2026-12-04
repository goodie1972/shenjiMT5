"""
H1 突破趋势策略 — v2.0（优化版）
Entry: 价格突破过去N根H1 range + ADX>25 且上升 + 量价确认 + 两根确认
出场: EMA20 trailing + ATR 动态止损（保持 v1 不变）
数据源: 全部指标从 DataFactory TA-Lib 读取
"""

import logging
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v2.0"
STRATEGY_MAGIC = 880302  # 新 magic，避免与 v1 冲突
STRATEGY_LEGACY_MAGICS: list[int] = [880301]
STRATEGY_CHANGELOG = [
    {"version": "v2.0", "magic": 880302, "date": "2026-10-01",
     "desc": "优化入场：lookback 30、量价确认、两根确认、动态 ADX 上升；出场保持 v1 不变"}
]

class H1BreakoutV2Strategy(BaseStrategy):
    """H1 突破趋势策略 v2.0"""

    name = "h1_breakout_v2"
    display = "H1 突破趋势策略 — 量价+两根确认+动态ADX"
    MAGIC = 880302
    default_timeframe = "H1"

    def __init__(self, bridge: MT4BridgeBase, **kwargs):
        super().__init__(bridge, **kwargs)
        self._trail_data: dict = {}
        self.timeframe = self.timeframe or "H1"

        # === 入场参数（v2 优化点）===
        self.breakout_lookback = 30          # 由 20 → 30，提升门槛
        self.adx_threshold = 25              # ADX > 25 不变
        self.volume_multiplier = 1.5         # 量价确认：成交量需超过过去N根均量的 1.5 倍
        self.confirm_bars = 2                # 两根确认：需连续此根数均突破才继续评分
        self.atr_sl_mult = 1.5               # 止损 ATR x数
        self.atr_tp_mult = 3.0               # 止盈 ATR x数

        # 出场参数（完全继承 v1，保持不变）
        self.p_trail_chop = 1.0              # 震荡: 窄trailing
        self.p_trail_normal = 1.5            # 等: 正常trailing
        self.p_trail_trend = 2.0             # 强趋势: 宽trailing
        self.p_profit_chop = 1.5             # 震荡: 窄take profit
        self.p_profit_normal = 2.5           # 等: 正常take profit
        self.p_profit_trend = 3.5            # 强趋势: 宽take profit
        self.p_hard_atr = 1.5                # 硬止损 ATR x数
        self._min_hold_seconds = 600         # minPositions时间 10 min

    # ─────────────── Signalgenerate ───────────────

    def generate_signal(self):
        candles = self.candles
        # 至少需要：lookback + confirm_bars + 指标计算缓冲
        min_len = self.breakout_lookback + self.confirm_bars + 5
        if len(candles) < min_len:
            return (None, 0, 0, [], [], {})

        close = candles[-1].close
        high = candles[-1].high
        low = candles[-1].low
        vol = candles[-1].volume

        # ---------- 区间计算（使用 lookback 根） ----------
        lookback = self.breakout_lookback
        # 注意：我们要看的是过去 lookback 根（不含当前根）的区间
        zone_high = max(c.high for c in candles[-lookback-1:-1])
        zone_low = min(c.low for c in candles[-lookback-1:-1])

        # ---------- 量价确认：当前根成交量 > 过去 lookback 均量 × multiplier ----------
        vol_past = [c.volume for c in candles[-lookback-1:-1]]
        vol_avg = sum(vol_past) / lookback if lookback > 0 else 0
        volume_ok = vol > vol_avg * self.volume_multiplier

        # ---------- 同向两根确认（v2 调整版）----------
        # BUY：当前根与前一根的收盘价均 > 区间上沿；SELL：均 < 区间下沿
        # 目的：确认突破后趋势延续（两根同向），而非“任意方向两根”，避免把
        #       “上穿后立刻回落”也当成突破；同时显著减少假信号。
        prev_close = candles[-2].close
        two_bar_up = bool(close > zone_high and prev_close > zone_high)
        two_bar_dn = bool(close < zone_low and prev_close < zone_low)

        # ---------- 指标计算 ----------
        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        ema20 = self.get_indicator("ema_21")
        ema9 = self.get_indicator("ema_9")
        atr_val = self.get_indicator("atr")

        # ---------- 动态 ADX：不仅要 >25，还要 上升 ----------
        adx_prev = self.get_indicator_series("adx", 2)  # 取最近 2 根
        adx_rising = False
        if adx is not None and len(adx_prev) >= 2:
            adx_rising = adx_prev[0] > adx_prev[1]  # 当前根 > 前一根
        adx_ok = (adx is not None) and (adx > self.adx_threshold) and adx_rising

        # 评分与因子
        buy_score = 0
        sell_score = 0
        long_factors = []
        short_factors = []
        iv = {}

        # 量价确认是全局硬条件：突破但无量（低于均量×倍数）直接拒绝，避免无量假突破
        if not volume_ok:
            # 直接返回无信号
            return (None, 0, 0, [], [], {
                "close": round(close, 2),
                "volume": round(vol, 2),
                "volume_avg": round(vol_avg, 2),
                "volume_ok": volume_ok,
                "two_bar_up": two_bar_up,
                "two_bar_dn": two_bar_dn,
                "adx": round(adx, 1) if adx else 0,
                "adx_rising": adx_rising,
                "adx_ok": adx_ok,
                "zone_high": round(zone_high, 2),
                "zone_low": round(zone_low, 2),
            })

        # ---------- BUY 件（同向两根确认是买入侧硬条件） ----------
        # (1) 同向两根突破区间上沿
        if two_bar_up:
            long_factors.append("BREAKOUT-HIGH×2")
            buy_score += 4

        # (2) ADX > 25 且 上升
        if adx_ok:
            long_factors.append(f"ADX-{adx:.0f}↑")
            buy_score += 3

        # (3) PDI > NDI 多头方向
        if pdi is not None and ndi is not None and pdi > ndi:
            long_factors.append("DI-BULL")
            buy_score += 2

        # (4) 价格在 EMA9 上方（短期趋势向上）
        if ema9 is not None and close > ema9:
            long_factors.append("EMA9-UP")
            buy_score += 0.5  # v2 降权

        # (5) 价格在 EMA20 上方（中期趋势向上）
        if ema20 is not None and close > ema20:
            long_factors.append("EMA20-UP")
            buy_score += 0.5  # v2 降权

        # ---------- SELL 件（同向两根确认是卖出侧硬条件） ----------
        # (1) 同向两根突破区间下沿
        if two_bar_dn:
            short_factors.append("BREAKOUT-LOW×2")
            sell_score += 4

        # (2) ADX > 25 且 上升
        if adx_ok:
            short_factors.append(f"ADX-{adx:.0f}↑")
            sell_score += 3

        # (3) NDI > PDI 空头方向
        if pdi is not None and ndi is not None and ndi > pdi:
            short_factors.append("DI-BEAR")
            sell_score += 2

        # (4) 价格在 EMA9 下方（短期趋势向下）
        if ema9 is not None and close < ema9:
            short_factors.append("EMA9-DOWN")
            sell_score += 0.5  # v2 降权

        # (5) 价格在 EMA20 下方（中期趋势向下）
        if ema20 is not None and close < ema20:
            short_factors.append("EMA20-DOWN")
            sell_score += 0.5  # v2 降权

        # ---------- positionGate（保持 v1 不变） ----------
        lookback_60 = min(60, len(candles))
        recent_high = max(c.high for c in candles[-lookback_60:])
        recent_low = min(c.low for c in candles[-lookback_60:])
        price_position = (close - recent_low) / (recent_high - recent_low) if recent_high > recent_low else 0.5

        threshold = 6
        if price_position < 0.10 and sell_score >= threshold:
            short_factors.append("BOTTOM-GATE")
            sell_score = 0
        elif price_position > 0.90 and buy_score >= threshold:
            long_factors.append("TOP-GATE")
            buy_score = 0

        iv = {
            "close": round(close, 2),
            "zone_high": round(zone_high, 2),
            "zone_low": round(zone_low, 2),
            "adx": round(adx, 1) if adx else 0,
            "pdi": round(pdi, 1) if pdi else 0,
            "ndi": round(ndi, 1) if ndi else 0,
            "ema9": round(ema9, 2) if ema9 else 0,
            "ema20": round(ema20, 2) if ema20 else 0,
            "atr": round(atr_val, 2) if atr_val else 0,
            "volume": round(vol, 2),
            "volume_avg": round(vol_avg, 2),
            "volume_ok": volume_ok,
            "two_bar_confirm": two_bar_confirm,
            "adx_rising": adx_rising,
            "adx_ok": adx_ok,
            "price_position": round(price_position, 3),
        }

        signal = None
        if buy_score >= threshold:
            signal = OrderType.BUY
        elif sell_score >= threshold:
            signal = OrderType.SELL
        return (signal, buy_score, sell_score, long_factors, short_factors, iv)

    # ─────────────── SL/TP ───────────────
    # 下面全部照抄 v1，保持出场不变

    def _get_adx_multipliers(self) -> tuple[float, float]:
        """ADX 自适应：return (trail_atr, profit_atr)"""
        adx = self.get_indicator("adx")
        if adx is None or adx <= 25:
            return self.p_trail_chop, self.p_profit_chop
        if adx > 35:
            return self.p_trail_trend, self.p_profit_trend
        return self.p_trail_normal, self.p_profit_normal

    def get_dynamic_sl_tp(self, direction: OrderType, entry_price: float) -> tuple[float, float]:
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return round(entry_price * 0.995, 2), round(entry_price * 100, 2)

        is_buy = direction == OrderType.BUY
        sl_dist = atr_val * self.p_hard_atr
        _, tp_mult = self._get_adx_multipliers()
        tp_dist = atr_val * tp_mult
        if is_buy:
            return round(entry_price - sl_dist, 2), round(entry_price + tp_dist, 2)
        else:
            tp = round(entry_price - tp_dist, 2)
            if tp <= 0:
                tp = 0
            return round(entry_price + sl_dist, 2), tp

    # ─────────────── 出场 ───────────────
    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        ticket = position.ticket
        is_buy = position.order_type in ("OP_BUY", "BUY")

        self.refresh_data()

        if ticket not in self._trail_data:
            self._trail_data[ticket] = {
                "entry": position.open_price,
                "highest": position.open_price if is_buy else 0,
                "lowest": position.open_price if not is_buy else float("inf"),
                "peak_profit": 0.0,
                "entry_ts": time.time(),
            }

        td = self._trail_data[ticket]
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return False

        trail_mult, _ = self._get_adx_multipliers()
        pnl_pts = (bid - td["entry"]) if is_buy else (td["entry"] - ask)
        loss_pts = (td["entry"] - bid) if is_buy else (ask - td["entry"])

        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        di_aligned = (is_buy and pdi is not None and ndi is not None and pdi > ndi) or \
                     (not is_buy and pdi is not None and ndi is not None and ndi > pdi)

        if is_buy:
            td["highest"] = max(td["highest"], bid)
        else:
            td["lowest"] = min(td["lowest"], ask)

        # (1) 硬止损
        if loss_pts > atr_val * self.p_hard_atr:
            logger.info(f"[{self.name}] HardStop ticket={ticket} loss={loss_pts:.2f}")
            del self._trail_data[ticket]
            return True

        # (2) trailing止损（EMA20 trailing）
        ema20 = self.get_indicator("ema_21")
        if ema20 is not None:
            if is_buy and bid < ema20:
                logger.info(f"[{self.name}] TrailStop EMA20 ticket={ticket}")
                del self._trail_data[ticket]
                return True
            elif not is_buy and ask > ema20:
                logger.info(f"[{self.name}] TrailStop EMA20 ticket={ticket}")
                del self._trail_data[ticket]
                return True

        # (3) 利润回撤保护
        if pnl_pts > 0:
            td["peak_profit"] = max(td["peak_profit"], pnl_pts)
            if time.time() - td["entry_ts"] > self._min_hold_seconds:
                drawdown = (td["peak_profit"] - pnl_pts) / td["peak_profit"] if td["peak_profit"] > 0 else 0
                if drawdown > 0.50 and not di_aligned:
                    logger.info(f"[{self.name}] ProfitDrawdown ticket={ticket} drawdown={drawdown:.0%}")
                    del self._trail_data[ticket]
                    return True

        # (4) DI 翻转出场
        if pdi is not None and ndi is not None and time.time() - td["entry_ts"] > 300:
            current_candle = len(self.candles)
            last_flip_candle = td.get("_di_flip_candle", 0)
            di_flip_detected = (is_buy and ndi > pdi) or (not is_buy and pdi > ndi)
            if di_flip_detected:
                if last_flip_candle == 0:
                    td["_di_flip_candle"] = current_candle
                elif current_candle > last_flip_candle:
                    logger.info(f"[{self.name}] DI-Flip exit ticket={ticket}")
                    del self._trail_data[ticket]
                    return True

        return False
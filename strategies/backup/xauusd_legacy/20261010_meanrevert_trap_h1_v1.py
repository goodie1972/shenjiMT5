# -*- coding: utf-8 -*-
"""MeanRevertTrap H1 — 震荡极端反转策略（池内禁用留档）
================================================================================
设计：震荡市(ADX<20 且 |PDI-NDI|<8)中，4 因子(RSI/BB%/PricePos/CCI)至少 3 个
同向极端 → 反向入场，目标回归 SMA20；出场=目标到达 + profit_drawdown 30% +
ATR trailing 2.0 + 时间兜底 12h。
回测结论（backtest/new_strategies_grid.py 网格全家族）：均值回归极端反转在
XAUUSD 上无效（long_only 最好仅 41 笔无统计意义）→ 池内禁用归档，不升级。
详细文档：strategies/docs/strategies/20261010_meanrevert_trap_h1_v1_cn.md
（本文件 docstring 于 2026-10-13 批量损坏事故中重建，代码逻辑为原始 v1。）
"""
import logging
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v1"
STRATEGY_MAGIC = 661802
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 661802, "date": "2026-10-10",
     "desc": ("首次入库：震荡极端反转(4 因子 RSI/BB%/PricePos/CCI 至少 3 个同向极端),"
              "环境门 ADX<20 且 |PDI-NDI|<8 确认震荡。反向入场,目标回归 SMA20 中线。"
              "出场=目标回归 + 硬止损 2.5×ATR + profit_drawdown 30% + trail 2.0×ATR + 12h 时间兜底。"
              "与 TrendConfluence M30 互补(趋势 vs 震荡)。未跑 FollowAve,池内禁用留档。")},
]


class MeanRevertTrapH1Strategy(BaseStrategy):
    

    name = "meanrevert_trap_h1"
    default_timeframe = "H1"
    TIMEFRAME = "H1"

    # ── 环境门(确认震荡) ──
    ADX_MAX = 20.0            # ADX 上限
    DI_DIFF_MAX = 8.0         # PDI-NDI 绝对值上限

    # ── 4 因子极值阈值 ──
    RSI_OB = 85.0             # 极超买
    RSI_OS = 15.0             # 极超卖
    BB_PCT_HI = 0.95          # BB% 贴上轨
    BB_PCT_LO = 0.05          # BB% 贴下轨
    PRICE_POS_HI = 0.92       # 20 根内 top
    PRICE_POS_LO = 0.08       # 20 根内 bottom
    CCI_OB = 200.0            # CCI 极超买
    CCI_OS = -200.0           # CCI 极超卖
    FACTORS_REQUIRED = 3      # 4 因子中至少 3 个同向极端

    # ── 出场 ──
    HARD_ATR = 2.5            # 硬止损 ATR 倍数
    TRAIL_ATR = 2.0           # 移动止盈 ATR 倍数
    PROFIT_DD_PCT = 0.30      # profit drawdown 30%
    TIMEOUT_BARS = 12         # 持仓超时(H1 bar 数 = 小时数)

    LOOKBACK_PRICE_POS = 20   # 价格位置窗口

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._trail_data: dict[int, dict] = {}
        self._last_exit_detail: Optional[dict] = None

        # 覆盖 base 的 profit_drawdown_pct(策略侧使用)
        self.profit_drawdown_pct = self.PROFIT_DD_PCT

        # H1 一根 60 分钟,前 60 分钟不激活保本(本策略默认关闭保本,改用直接目标回归)
        self.breakeven_delay_seconds = 3600

    # ═══════════════ 辅助 ═══════════════

    def _compute_bb_pct(self, close: float, bb: dict) -> Optional[float]:
        
        lo = bb.get("lower")
        hi = bb.get("upper")
        if lo is None or hi is None or hi <= lo:
            return None
        return (close - lo) / (hi - lo)

    def _compute_price_position(self, candles, lookback: int = 20) -> Optional[float]:
        
        n = len(candles)
        if n < lookback:
            return None
        recent = candles[-lookback:]
        hi = max(c.high for c in recent)
        lo = min(c.low for c in recent)
        if hi <= lo:
            return None
        return (candles[-1].close - lo) / (hi - lo)

    # ═══════════════ Signal generation ═══════════════

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 60:
            return (None, 0, 0, [], [], {})

        closes = self.get_close_prices()
        close = closes[-1]
        n = len(closes)

        # ── 基础指标 ──
        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        rsi = self.get_indicator("rsi")   # 默认 RSI14
        bb = self.get_indicator("bb") or {}
        atr_val = self.get_indicator("atr")
        cci = self.get_indicator("cci")
        sma20 = self.get_indicator("sma_20")
        ma20 = sma20 if sma20 is not None else self.get_indicator("ema_21")  # fallback

        # fail-loud
        missing = []
        if adx is None: missing.append("adx")
        if pdi is None or ndi is None: missing.append("pdi/ndi")
        if rsi is None: missing.append("rsi")
        if atr_val is None or atr_val <= 0: missing.append("atr")
        if ma20 is None: missing.append("sma_20/ema_21")
        if not bb.get("upper") or not bb.get("lower"): missing.append("bb")
        if missing:
            self._warn_missing(missing)
            return (None, 0, 0, [], [], {"close": round(close, 2), "_missing": missing})

        # ── E1/E2 环境门：确认震荡 ──
        di_diff = abs(pdi - ndi)
        is_range = (adx < self.ADX_MAX) and (di_diff < self.DI_DIFF_MAX)
        if not is_range:
            logger.debug(f"[{self.name}] 非震荡环境 (ADX={adx:.1f} diff={di_diff:.1f}) → 无信号")
            return (None, 0, 0, [], [], {
                "close": round(close, 2), "adx": round(adx, 1),
                "di_diff": round(di_diff, 1), "state": "not_range",
            })

        # ── 4 因子计算 ──
        bb_pct = self._compute_bb_pct(close, bb)
        price_pos = self._compute_price_position(candles, self.LOOKBACK_PRICE_POS)

        # 极超卖(做多反弹)计数
        long_extreme = 0
        long_details = []
        # 极超买(做空回落)计数
        short_extreme = 0
        short_details = []

        if rsi < self.RSI_OS:
            long_extreme += 1
            long_details.append(f"RSI<OS({rsi:.1f})")
        elif rsi > self.RSI_OB:
            short_extreme += 1
            short_details.append(f"RSI>OB({rsi:.1f})")

        if bb_pct is not None:
            if bb_pct < self.BB_PCT_LO:
                long_extreme += 1
                long_details.append(f"BB%<LO({bb_pct:.3f})")
            elif bb_pct > self.BB_PCT_HI:
                short_extreme += 1
                short_details.append(f"BB%>HI({bb_pct:.3f})")

        if price_pos is not None:
            if price_pos < self.PRICE_POS_LO:
                long_extreme += 1
                long_details.append(f"PP<LO({price_pos:.3f})")
            elif price_pos > self.PRICE_POS_HI:
                short_extreme += 1
                short_details.append(f"PP>HI({price_pos:.3f})")

        if cci is not None:
            if cci < self.CCI_OS:
                long_extreme += 1
                long_details.append(f"CCI<OS({cci:.1f})")
            elif cci > self.CCI_OB:
                short_extreme += 1
                short_details.append(f"CCI>OB({cci:.1f})")

        # ── 决策 ──
        signal = None
        long_factors = list(long_details)
        short_factors = list(short_details)

        if long_extreme >= self.FACTORS_REQUIRED and short_extreme == 0:
            # 全部 4 因子同向极超卖 → BUY(反向反弹)
            signal = OrderType.BUY
        elif short_extreme >= self.FACTORS_REQUIRED and long_extreme == 0:
            # 全部 4 因子同向极超买 → SELL(反向回落)
            signal = OrderType.SELL
        else:
            # 因子不一致(多空同时极端)或不足 3 → NO TRADE
            logger.debug(
                f"[{self.name}] 因子不足或不一致 (L={long_extreme} S={short_extreme}) → 无信号"
            )

        logger.info(
            f"[{self.name}] close={close:.2f} ADX={adx:.1f} diff={di_diff:.1f} | "
            f"L={long_extreme} S={short_extreme} | sig={signal if signal is None else signal.value}"
            f" | {' '.join(long_factors + short_factors) if (long_factors or short_factors) else 'no extremes'}"
        )

        indicator_values = {
            "close": round(close, 2),
            "adx": round(adx, 1),
            "pdi": round(pdi, 1),
            "ndi": round(ndi, 1),
            "di_diff": round(di_diff, 1),
            "rsi": round(rsi, 1),
            "bb_pct": round(bb_pct, 3) if bb_pct is not None else None,
            "price_position": round(price_pos, 3) if price_pos is not None else None,
            "cci": round(cci, 1) if cci is not None else None,
            "atr": round(atr_val, 2),
            "target": round(ma20, 2),  # SMA20/EMA21 中线目标
            "long_extreme": long_extreme,
            "short_extreme": short_extreme,
        }

        return (signal, long_extreme, short_extreme, long_factors, short_factors, indicator_values)

    def _warn_missing(self, missing: list) -> None:
        if not getattr(self, "_indicator_warned", False):
            self._indicator_warned = True
            logger.warning(f"[{self.name}] 关键指标缺失: {missing}")

    # ═══════════════ SL/TP ═══════════════

    def get_dynamic_sl_tp(self, direction: OrderType, entry_price: float) -> tuple[float, float]:
        
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            if direction == OrderType.BUY:
                return round(entry_price * 0.97, 2), 0
            return round(entry_price * 1.03, 2), 0
        dist = atr_val * self.HARD_ATR
        if direction == OrderType.BUY:
            return round(entry_price - dist, 2), 0
        return round(entry_price + dist, 2), 0

    # ═══════════════ 主动出场 ═══════════════

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        
        ticket = position.ticket
        is_buy = position.order_type in ("OP_BUY", "BUY")

        if ticket not in self._trail_data:
            self._trail_data[ticket] = {
                "entry": position.open_price,
                "highest": position.open_price if is_buy else 0,
                "lowest": position.open_price if not is_buy else float("inf"),
                "peak_profit": 0.0,
                "entry_time": time.time(),
                "open_time_sec": getattr(position, "open_time", None) or time.time(),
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
            # 目标价 = SMA20(做多反弹至中线)
            target = self.get_indicator("sma_20") or self.get_indicator("ema_21")
        else:
            td["lowest"] = min(td["lowest"], ask)
            current_profit = entry - ask
            loss = ask - entry
            target = self.get_indicator("sma_20") or self.get_indicator("ema_21")

        # 更新 peak_profit
        if abs(current_profit) < atr_val * 10:
            td["peak_profit"] = max(td["peak_profit"], current_profit)

        # ① 目标回归(SMA20 中线)
        if target is not None:
            reached = (bid >= target) if is_buy else (ask <= target)
            if reached:
                logger.info(f"[{self.name}] {'BUY' if is_buy else 'SELL'} TargetReached ticket={ticket} target={target:.2f}")
                self._last_exit_detail = {
                    "exit_type": "target_reached",
                    "profit": round(current_profit, 2),
                    "target": round(target, 2),
                }
                del self._trail_data[ticket]
                return True

        # ② Profit drawdown 30%
        if self.profit_drawdown_enabled and td["peak_profit"] > atr_val * self.profit_drawdown_min_peak_atr:
            profit_ratio = current_profit / td["peak_profit"] if td["peak_profit"] > 0 else 0
            if profit_ratio < (1 - self.profit_drawdown_pct):
                logger.info(f"[{self.name}] ProfitDD ticket={ticket} profit=${current_profit:.2f} peak=${td['peak_profit']:.2f}")
                self._last_exit_detail = {
                    "exit_type": "profit_drawdown",
                    "peak_profit": round(td["peak_profit"], 2),
                    "current_profit": round(current_profit, 2),
                }
                del self._trail_data[ticket]
                return True

        # ③ ATR trailing(保护大盈利；仅在 profit > 0 时激活)
        if current_profit > 0:
            if is_buy:
                drawdown = td["highest"] - bid
                if drawdown > atr_val * self.TRAIL_ATR:
                    self._last_exit_detail = {
                        "exit_type": "trail_stop", "profit": round(current_profit, 2),
                        "drawdown": round(drawdown, 2), "atr": round(atr_val, 2),
                        "trail_mult": self.TRAIL_ATR,
                    }
                    del self._trail_data[ticket]
                    return True
            else:
                rally = ask - td["lowest"]
                if rally > atr_val * self.TRAIL_ATR:
                    self._last_exit_detail = {
                        "exit_type": "trail_stop", "profit": round(current_profit, 2),
                        "rally": round(rally, 2), "atr": round(atr_val, 2),
                        "trail_mult": self.TRAIL_ATR,
                    }
                    del self._trail_data[ticket]
                    return True

        # ④ 时间兜底(持仓 > TIMEOUT_BARS 根 H1 = 12 小时)
        elapsed_sec = time.time() - td["open_time_sec"]
        timeout_sec = self.TIMEOUT_BARS * 3600
        if elapsed_sec > timeout_sec:
            logger.info(f"[{self.name}] Timeout ticket={ticket} elapsed={elapsed_sec / 3600:.1f}h profit=${current_profit:.2f}")
            self._last_exit_detail = {
                "exit_type": "timeout",
                "profit": round(current_profit, 2),
                "elapsed_h": round(elapsed_sec / 3600, 1),
            }
            del self._trail_data[ticket]
            return True

        self._last_exit_detail = None
        return False

    @staticmethod
    def _verify_entry(signal: dict, tick_price: float, latest: dict) -> bool:
        direction = signal.get("direction", "BUY")
        target = latest.get("target") or latest.get("sma_20") or latest.get("ema_21")
        atr = latest.get("atr")
        if target is None or atr is None or atr <= 0:
            return True
        # 目标价方向
        if direction == "BUY":
            # 反弹策略：tick 不应超过目标价(否则可能已经到目标)
            return tick_price <= target + atr * 0.5
        return tick_price >= target - atr * 0.5

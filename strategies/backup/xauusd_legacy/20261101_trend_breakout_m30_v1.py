# -*- coding: utf-8 -*-
"""Trend Breakout M30 v1 — 趋势启动捕捉策略
================================================================================
设计目标：在 EMA20/60 金叉/死叉的**当根或紧随几根**入场，捕捉趋势第一波。
与 ema_regime（回踩加仓型）互补：ema_regime 等回踩，本策略抓突破瞬间。

入场逻辑：
  做空：EMA20 下穿 EMA60（3 根内发生）+ ADX >= 20 且上升 + 价格创 20 根新低
  做多：EMA20 上穿 EMA60（3 根内发生）+ ADX >= 20 且上升 + 价格创 20 根新高

出场逻辑：
  Chandelier 跟踪止损 2.5×ATR（从极值）
  EMA 反向交叉 → 全平
  时间止损 48 小时
  引擎侧 BE/trail 关闭，策略自管

作者: goodie1972 | 日期: 2026-11-01
"""
import json
import logging
import os
import threading
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v1"
STRATEGY_MAGIC = 661801
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 661801, "date": "2026-11-01",
     "desc": "初始版本：EMA 交叉 + ADX 上升 + 极值突破，捕捉趋势第一波。"},
]


class TrendBreakoutM30V1Strategy(BaseStrategy):
    """EMA20/60 交叉突破 + ADX 趋势确认 · M30 · v1"""

    name = "trend_breakout_m30"
    default_timeframe = "M30"
    TIMEFRAME = "M30"

    # ── 入场参数 ──
    CROSS_LOOKBACK = 3        # 交叉在最近 N 根内发生
    ADX_MIN = 20.0            # ADX 最低门限
    ADX_RISING_BARS = 2       # ADX 连续上升 N 根
    EXTREME_LOOKBACK = 20     # 价格创 N 根极值

    # ── 出场参数 ──
    CHANDELIER_MULT = 2.5
    TIME_STOP_HOURS = 48

    # ── 指标键 ──
    EMA_FAST_KEY = "ema_20"
    EMA_SLOW_KEY = "ema_60"
    ATR_KEY = "atr"
    ADX_KEY = "adx"

    M30_SECONDS = 1800

    # 引擎侧保护层关闭
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    # 状态持久化
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 72 * 3600
    STATE_MAX_TICKETS = 30

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._indicator_warned = False
        self._exit_state: dict = {}
        self._last_exit_detail: Optional[dict] = None
        self._state_lock = threading.Lock()
        self._last_flush_ts: float = 0.0
        self._state_warned = False
        self._last_signal_bar_ts = None
        self._load_state()

    # ══════════════════════════════════════════════════════════════════════
    # 状态持久化
    # ══════════════════════════════════════════════════════════════════════
    def _state_path(self) -> str:
        return os.path.join(self.STATE_DIR, f"{self.name}_exit_state.json")

    def _load_state(self) -> None:
        try:
            path = self._state_path()
            if not os.path.exists(path):
                return
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            tickets = data.get("tickets") or {}
            now = time.time()
            for t, st in tickets.items():
                try:
                    if now - float(st.get("saved_at", 0)) > self.STATE_MAX_AGE:
                        continue
                    self._exit_state[str(t)] = {
                        "peak": (float(st["peak"]) if st.get("peak") is not None else None),
                        "atr0": float(st["atr0"]),
                        "entry_bar_ts": st.get("entry_bar_ts"),
                        "saved_at": float(st.get("saved_at", now)),
                    }
                except (KeyError, TypeError, ValueError):
                    continue
            self._last_signal_bar_ts = data.get("last_signal_bar_ts")
        except Exception as e:
            if not self._state_warned:
                self._state_warned = True
                logger.warning(f"[{self.name}] 状态读取失败: {e}")

    def _flush_state(self, force: bool = False) -> None:
        try:
            now = time.time()
            with self._state_lock:
                if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                    return
                self._last_flush_ts = now
                cutoff = now - self.STATE_MAX_AGE
                stale = [t for t, st in self._exit_state.items()
                         if float(st.get("saved_at", 0)) < cutoff]
                for t in stale:
                    self._exit_state.pop(t, None)
                if len(self._exit_state) > self.STATE_MAX_TICKETS:
                    keep = sorted(self._exit_state.items(),
                                  key=lambda kv: float(kv[1].get("saved_at", 0)),
                                  reverse=True)[: self.STATE_MAX_TICKETS]
                    self._exit_state = dict(keep)
                payload = {
                    "strategy": self.name,
                    "state_version": 1,
                    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "tickets": self._exit_state,
                    "last_signal_bar_ts": self._last_signal_bar_ts,
                }
                path = self._state_path()
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False)
                os.replace(tmp, path)
        except Exception as e:
            if not self._state_warned:
                self._state_warned = True
                logger.warning(f"[{self.name}] 状态落盘失败: {e}")

    # ══════════════════════════════════════════════════════════════════════
    # 辅助
    # ══════════════════════════════════════════════════════════════════════
    def _warn_missing(self, detail: str) -> None:
        if not self._indicator_warned:
            self._indicator_warned = True
            logger.warning(f"[{self.name}] {detail}")

    def _bar1_ts(self) -> Optional[int]:
        if len(self.candles) < 2:
            return None
        try:
            return int(self.candles[-2].time)
        except (ValueError, TypeError):
            return None

    # ══════════════════════════════════════════════════════════════════════
    # 入场
    # ══════════════════════════════════════════════════════════════════════
    def generate_signal(self) -> Optional[tuple]:
        if len(self.candles) < 65:
            return None

        bar_ts = self.candles[-2].time if len(self.candles) >= 2 else None
        if bar_ts is not None and bar_ts == self._last_signal_bar_ts:
            return None

        ema20 = self.get_indicator(self.EMA_FAST_KEY)
        ema60 = self.get_indicator(self.EMA_SLOW_KEY)
        atr_val = self.get_indicator(self.ATR_KEY)
        adx_val = self.get_indicator(self.ADX_KEY)

        if any(v is None for v in [ema20, ema60, atr_val, adx_val]):
            self._warn_missing("关键指标缺失")
            return None
        if atr_val <= 0:
            return None

        # ── 条件 1：EMA 交叉在最近 CROSS_LOOKBACK 根内发生 ──
        ema20_series = self.get_indicator_series(self.EMA_FAST_KEY, self.CROSS_LOOKBACK + 1)
        ema60_series = self.get_indicator_series(self.EMA_SLOW_KEY, self.CROSS_LOOKBACK + 1)
        if len(ema20_series) < self.CROSS_LOOKBACK + 1 or len(ema60_series) < self.CROSS_LOOKBACK + 1:
            return None

        # 检测交叉：前一根的差值符号 vs 当前根差值符号
        def _detect_cross(s_fast, s_slow, lookback):
            """返回 'DEATH'(下穿) / 'GOLDEN'(上穿) / None，在最近 lookback 根内"""
            n = len(s_fast)
            for i in range(n - 1, max(n - 1 - lookback, 0), -1):
                diff_now = float(s_fast[i]) - float(s_slow[i])
                diff_prev = float(s_fast[i - 1]) - float(s_slow[i - 1])
                if diff_prev > 0 and diff_now <= 0:
                    return "DEATH"
                if diff_prev < 0 and diff_now >= 0:
                    return "GOLDEN"
            return None

        cross_type = _detect_cross(ema20_series, ema60_series, self.CROSS_LOOKBACK)
        if cross_type is None:
            return None

        # ── 条件 2：ADX >= 门限 且 正在上升 ──
        if adx_val < self.ADX_MIN:
            return None
        adx_series = self.get_indicator_series(self.ADX_KEY, self.ADX_RISING_BARS + 1)
        if len(adx_series) < self.ADX_RISING_BARS + 1:
            return None
        adx_rising = all(
            float(adx_series[-(i + 1)]) >= float(adx_series[-(i + 2)])
            for i in range(self.ADX_RISING_BARS)
        )
        if not adx_rising:
            return None

        # ── 条件 3：价格创极值突破 ──
        bar1 = self.candles[-2]
        lows = self.get_bar1_series("low", self.EXTREME_LOOKBACK)
        highs = self.get_bar1_series("high", self.EXTREME_LOOKBACK)

        if cross_type == "DEATH":
            # 做空：价格创 N 根新低
            if len(lows) < self.EXTREME_LOOKBACK:
                return None
            if bar1.low > min(lows[:-1]):
                return None
            order_type = OrderType.SELL
            direction_label = "做空"
        else:
            # 做多：价格创 N 根新高
            if len(highs) < self.EXTREME_LOOKBACK:
                return None
            if bar1.high < max(highs[:-1]):
                return None
            order_type = OrderType.BUY
            direction_label = "做多"

        iv = {
            "atr0": round(atr_val, 4),
            "entry_bar_ts": self._bar1_ts(),
            "adx": round(adx_val, 2),
            "cross_type": cross_type,
            "ema_20": round(ema20, 2), "ema_60": round(ema60, 2),
        }

        self._last_signal_bar_ts = bar_ts
        self._flush_state(force=True)

        logger.info(f"[{self.name}] {direction_label}: cross={cross_type} "
                    f"adx={adx_val:.1f} ema20={ema20:.2f} ema60={ema60:.2f} "
                    f"close={bar1.close:.2f}")
        return (order_type, 1, 0, ["TREND-BREAKOUT"], [], iv)

    # ══════════════════════════════════════════════════════════════════════
    # SL/TP
    # ══════════════════════════════════════════════════════════════════════
    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        if atr_val is None:
            atr_val = self.get_indicator(self.ATR_KEY) or 10.0
        if not atr_val or atr_val <= 0:
            atr_val = 10.0
        stop_dist = self.CHANDELIER_MULT * atr_val
        if direction == OrderType.BUY:
            return round(entry_price - stop_dist, 2), 0
        return round(entry_price + stop_dist, 2), 0

    # ══════════════════════════════════════════════════════════════════════
    # 出场
    # ══════════════════════════════════════════════════════════════════════
    def _init_exit_state(self, ticket: str, entry_signal: dict | None = None) -> None:
        if ticket in self._exit_state:
            return
        iv = (entry_signal or {}).get("indicator_values") or {}
        atr0 = iv.get("atr0") or self.get_indicator(self.ATR_KEY) or 10.0
        entry_bar_ts = iv.get("entry_bar_ts") or self._bar1_ts()
        self._exit_state[ticket] = {
            "peak": None,
            "atr0": float(atr0),
            "entry_bar_ts": entry_bar_ts,
            "saved_at": time.time(),
        }
        self._flush_state(force=True)

    def mark_extreme_entry(self, ticket: int | str, entry_signal: dict | None = None):
        self._last_exit_detail = None
        self._init_exit_state(str(ticket), entry_signal)

    def _get_exit_state(self, position) -> Optional[dict]:
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is None:
            self._init_exit_state(t)
            st = self._exit_state.get(t)
        return st

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """全平出场：Chandelier / EMA 反向交叉 / 时间止损"""
        st = self._get_exit_state(position)
        if st is None:
            return False

        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY")
        price = bid if is_buy else ask
        entry = float(getattr(position, "open_price", price) or price)
        side = "LONG" if is_buy else "SHORT"

        # 更新 Chandelier 极值
        if st["peak"] is None:
            st["peak"] = entry
        if is_buy:
            st["peak"] = max(st["peak"], price)
        else:
            st["peak"] = min(st["peak"], price)

        # ① Chandelier 止损
        stop_dist = self.CHANDELIER_MULT * st["atr0"]
        if is_buy and price <= st["peak"] - stop_dist:
            logger.info(f"[{self.name}] Chandelier {side}: price={price:.2f} "
                        f"peak={st['peak']:.2f} dist={stop_dist:.2f}")
            self._last_exit_detail = {"exit_type": "chandelier", "side": side,
                                      "close": round(price, 2), "peak": round(st["peak"], 2)}
            self._flush_state(force=True)
            return True
        if (not is_buy) and price >= st["peak"] + stop_dist:
            logger.info(f"[{self.name}] Chandelier {side}: price={price:.2f} "
                        f"peak={st['peak']:.2f} dist={stop_dist:.2f}")
            self._last_exit_detail = {"exit_type": "chandelier", "side": side,
                                      "close": round(price, 2), "peak": round(st["peak"], 2)}
            self._flush_state(force=True)
            return True

        # ② EMA 反向交叉（趋势结束信号）
        ema20 = self.get_indicator(self.EMA_FAST_KEY)
        ema60 = self.get_indicator(self.EMA_SLOW_KEY)
        if ema20 is not None and ema60 is not None:
            if is_buy and ema20 < ema60:
                logger.info(f"[{self.name}] EMA 死叉离场 {side}")
                self._last_exit_detail = {"exit_type": "ema_death_cross", "side": side}
                self._flush_state(force=True)
                return True
            if (not is_buy) and ema20 > ema60:
                logger.info(f"[{self.name}] EMA 金叉离场 {side}")
                self._last_exit_detail = {"exit_type": "ema_golden_cross", "side": side}
                self._flush_state(force=True)
                return True

        # ③ 时间止损
        entry_bar_ts = st.get("entry_bar_ts")
        cur_bar_ts = self._bar1_ts()
        if entry_bar_ts is not None and cur_bar_ts is not None:
            try:
                held_sec = cur_bar_ts - int(entry_bar_ts)
            except (ValueError, TypeError):
                held_sec = None
            if held_sec is not None and held_sec >= self.TIME_STOP_HOURS * 3600:
                logger.info(f"[{self.name}] 时间止损 {side}: 持仓 {held_sec // 3600}h")
                self._last_exit_detail = {"exit_type": "time_stop", "side": side,
                                          "held_hours": round(held_sec / 3600, 1)}
                self._flush_state(force=True)
                return True

        self._flush_state()
        return False

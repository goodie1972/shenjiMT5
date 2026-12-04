"""组合指标策略（由回测中心「一键变策略」自动生成）

组合逻辑：VOTE（最少 1 票）
条件：
  - rsi（period=14, oversold=30, overbought=70）
  - ma_cross（fast=20, slow=60）
"""
import numpy as np
import talib
from core.bridge import Candle, MT4BridgeBase, OrderType
from strategies.base import BaseStrategy


STRATEGY_VERSION = "v1"
STRATEGY_CHANGELOG = {
    "v1": "由回测中心组合指标一键生成（基线）",
}


class ComboRsiMaTest(BaseStrategy):
    name = "combo_rsi_ma_test"
    magic = 0
    default_timeframe = "M30"
    TIMEFRAME = "M30"

    LOGIC = "VOTE"
    MIN_VOTES = 1
    CONDS = [{'indicator': 'rsi', 'params': {'period': 14, 'oversold': 30, 'overbought': 70}, 'enabled': True}, {'indicator': 'ma_cross', 'params': {'fast': 20, 'slow': 60}, 'enabled': True}]

    def generate_signal(self):
        candles = self.candles
        if len(candles) < 200:
            return None
        # 只用已闭合 K 线（bar1 纪律），剔除正在形成的 bar0
        used = candles[:-1] if len(candles) > 1 else candles
        close = np.array([c.close for c in used], dtype=float)
        high = np.array([c.high for c in used], dtype=float)
        low = np.array([c.low for c in used], dtype=float)
        votes_long = 0
        votes_short = 0
        for cond in self.CONDS:
            key = cond.get("indicator")
            p = cond.get("params", {})
            try:
                lo, sh = self._eval(key, p, close, high, low)
            except Exception:
                continue
            if lo:
                votes_long += 1
            if sh:
                votes_short += 1
        k = len(self.CONDS)
        if self.LOGIC == "AND":
            long_ok, short_ok = votes_long == k, votes_short == k
        elif self.LOGIC == "OR":
            long_ok, short_ok = votes_long >= 1, votes_short >= 1
        else:
            long_ok, short_ok = votes_long >= self.MIN_VOTES, votes_short >= self.MIN_VOTES
        if long_ok and not short_ok:
            return (OrderType.BUY, votes_long, votes_short, ["COMBO-LONG"], [], {})
        if short_ok and not long_ok:
            return (OrderType.SELL, votes_long, votes_short, [], ["COMBO-SHORT"], {})
        return None

    @staticmethod
    def _eval(key, p, close, high, low):
        """返回 (long_hit, short_hit)：当前最新已闭合 bar 是否触发。"""
        if key == "rsi":
            r = talib.RSI(close, timeperiod=int(p.get("period", 14)))
            v = r[-1]
            return v < float(p.get("oversold", 30)), v > float(p.get("overbought", 70))
        if key == "mfi":
            m = talib.MFI(high, low, close, np.ones(len(close)), timeperiod=int(p.get("period", 14)))
            v = m[-1]
            return v < float(p.get("oversold", 20)), v > float(p.get("overbought", 80))
        if key in ("sma", "ema"):
            fn = talib.SMA if key == "sma" else talib.EMA
            ma = fn(close, timeperiod=int(p.get("period", 20)))
            return close[-1] > ma[-1], close[-1] < ma[-1]
        if key == "ma_cross":
            f = talib.EMA(close, timeperiod=int(p.get("fast", 20)))
            s = talib.EMA(close, timeperiod=int(p.get("slow", 60)))
            return f[-1] > s[-1], f[-1] < s[-1]
        if key == "bb":
            nb = float(p.get("std", 2.0))
            up, mid, dn = talib.BBANDS(close, timeperiod=int(p.get("period", 20)), nbdevup=nb, nbdevdn=nb)
            return close[-1] < dn[-1], close[-1] > up[-1]
        if key == "macd":
            macd, sig, _ = talib.MACD(close, fastperiod=int(p.get("fast", 12)),
                                      slowperiod=int(p.get("slow", 26)), signalperiod=int(p.get("signal", 9)))
            return macd[-1] > sig[-1], macd[-1] < sig[-1]
        if key == "atr":
            a = talib.ATR(high, low, close, timeperiod=int(p.get("period", 14)))
            m = float(p.get("mult", 1.5))
            return close[-1] > close[-2] + m * a[-2], close[-1] < close[-2] - m * a[-2]
        if key == "adx":
            a = talib.ADX(high, low, close, timeperiod=int(p.get("period", 14)))
            ok = a[-1] > float(p.get("threshold", 25))
            return ok, ok
        return False, False

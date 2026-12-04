"""L1 闭合棒 -> 分析帧（Bar / Frame）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import numpy as np

from data.database import get_candles


@dataclass
class Bar:
    seq: int
    ts_open: int
    ohlcv: Tuple[float, float, float, float]
    closed: bool


@dataclass
class Frame:
    candles: int
    ema20: float
    atr14: float
    ohlcv: Tuple[Tuple[float, float, float, float], ...] = ()


class InsufficientData(RuntimeError):
    pass


def _wilder_ema(values, period):
    if len(values) < period:
        return float("nan")
    s = sum(values[:period]) / period
    for v in values[period:]:
        s = s * (period - 1) / period + v / period
    return s


def _calc_atr(candles, period):
    if len(candles) < 2:
        return float("nan")
    trs = []
    for i, (o, h, l, c) in enumerate(candles):
        if i == 0:
            trs.append(h - l)
        else:
            pc = candles[i - 1][3]
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return _wilder_ema(trs, period)


def build_frame(tf="M15", count=100):
    raw = get_candles(tf, count + 1)
    if len(raw) < count:
        raise InsufficientData(f"need {count} bars, got {len(raw)}")
    ohlcv = [(float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"])) for c in raw[-count:]]
    closes = [c[3] for c in ohlcv]
    ema20 = _wilder_ema(closes, 20)
    if np.isnan(ema20):
        raise InsufficientData("EMA20 nan")
    atr14 = _calc_atr(ohlcv, 14)
    if np.isnan(atr14):
        raise InsufficientData("ATR14 nan")
    return Frame(candles=len(ohlcv), ema20=float(ema20), atr14=float(atr14), ohlcv=tuple(ohlcv))

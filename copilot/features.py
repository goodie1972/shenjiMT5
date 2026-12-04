"""程序预计算特征。"""
from __future__ import annotations
from typing import List, Dict, Any

def build_features(frame, bars):
    """返回 bar_types, regime, candles。"""
    if not bars:
        return {"bar_types": [], "regime": "undefined", "candles": 0}
    bar_types = []
    regimes = []
    for b in bars:
        o, h, l, c = b  # b is now a tuple (open, high, low, close)
        body = abs(c - o)
        rang = h - l
        if rang == 0:
            bt = "doji"
        elif body / rang > 0.6:
            bt = "trend_bull" if c > o else "trend_bear"
        elif body / rang > 0.3:
            bt = "inside"
        else:
            bt = "flat"
        bar_types.append(bt)
        regimes.append("bullish" if c > o else ("bearish" if c < o else "undefined"))
    bull = sum(1 for r in regimes if r == "bullish")
    bear = sum(1 for r in regimes if r == "bearish")
    regime = "bullish" if bull > bear else ("bearish" if bear > bull else "undefined")
    return {"bar_types": bar_types, "regime": regime, "candles": len(bars)}

# -*- coding: utf-8 -*-
"""EMA 对 regime 策略 · AB 合并（A 回踩顺势 + B 压缩突破）· M30 —— **MT5 版**
================================================================================
移植血统：MT4 版 `strategies/20261009_ema_regime_m30_v1.py` v1（2026-10-09）。
**逻辑与参数零改动**；MT4 版仍是策略唯一准源，参数改动必须先发生在 MT4 版并记
changelog，再 rebase 过来。

设计（不用金叉/死叉）：EMA20/60 只当「状态轴」——
  sp/nsp = (ema20−ema60) / ÷ATR    方向 + 归一化带宽
  sf/ss  = 双线 K=3 根斜率
  z      = (bar1.close − ema20)/ATR  位置感
入场 A（回踩顺势）优先于 B（压缩突破）；出场三层：带宽衰减 / 快线斜率反向 / chandelier。

接口适配点（换血，非逻辑改动）：
1. BaseStrategy 构造签名 __init__(magic, timeframe, data_provider)；信号方向用
   "BUY"/"SELL" 字符串（旧库 OrderType 枚举等价）。
2. 指标本地计算（engine/indicators.py；**v1.1 起含 ema_20/ema_60**），白名单同名同义，
   Wilder/MT4 标准公式。get_indicator_series 读 indicator_snapshots 窄表
   （data/database.get_recent_indicators，本版新增）。
3. mark_extreme_entry(ticket) **不传 entry_signal** → nsp0/atr0 依次取自
   _last_signal.indicator_values → 当前轴（自行回退）。
4. **无 H4 通道**：MT4 版参数为 F0 档（H4_GATE=False），跨周期过滤本就关闭，故不实现。
5. position 为属性式视图（ticket/order_type/open_price），order_type ∈ {BUY, SELL}。

回测依据（与 MT4 版同源）：data/kline 2006-2026 / M30 / AB 合并 / F0 无过滤档
  全样本 2007-2026：4834 笔 +$2791 最大回撤 −$306 夏普 0.91 索提诺 1.18 PF 1.31
  近五年 2021-2026：1207 笔 +$1865 最大回撤 −$306 夏普 1.40 索提诺 1.81 PF 1.46
  🔴 局限：20 年夏普 <1、年均约 $140（0.01 手）；利润集中于最后两年；
     **未达上线门槛 → 入库留档，策略池内禁用**。

⚠️ 部署前置：需 indicator_snapshots 有 ema_20/ema_60 历史（本键自 MT5 v1.1 起写入），
   策略需 EXPAND_LOOK+1 = 7 根（M30 ≈ 3.5 小时）才能判定，期间不开仓（打印一次性警告）。
"""
from __future__ import annotations

import logging
from typing import Optional

from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v1.0"
STRATEGY_MAGIC = 661701          # 与 MT4 版同号，便于跨系统对账
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1.0", "magic": 661701, "date": "2026-10-09",
     "desc": ("MT5 版首发：逐行移植 MT4 版 v1（EMA20/60 regime，AB 合并，M30），"
              "逻辑与参数零改动。接口适配 5 条见文件头注；指标键 ema_20/ema_60 需 MT5 "
              "v1.1（engine/indicators + 白名单 + get_indicator_series 实现）。"
              "未达上线门槛，策略池内禁用留档。")},
]


class EmaRegimeM30Strategy(BaseStrategy):
    """EMA20/60 regime · AB 合并 · M30（MT5 版）"""

    name = "ema_regime_m30"
    TIMEFRAME = "M30"

    # ── 周期键（engine/indicators v1.1 起提供）──
    EMA_FAST_KEY = "ema_20"
    EMA_SLOW_KEY = "ema_60"

    # ── regime 轴参数（对齐 MT4 版 = 回测 Params 默认值 + F0 覆盖）──
    K = 3               # 斜率回看根数
    T_TREND = 0.0       # 趋势态门槛（F0 无过滤档 = 0）
    T_FLAT = 0.2        # 压缩态阈值
    EXPAND_LOOK = 6     # 压缩→扩张回看根数
    Z_MAX = 0.3         # A 模式 |z| 上限
    BODY_ATR = 0.5      # B 模式当前 bar1 实体下限（×ATR）
    SL_ATR = 0.5        # SL 距 EMA60 的 ATR 倍数
    H4_GATE = False     # F0：跨周期方向过滤关闭

    # ── 三层出场 ──
    EXIT_RETAIN = 0.35  # 带宽衰减保留比例
    SLOPE_REV = 2       # 快线斜率连续反向根数
    CHAND = 2.5         # chandelier 回吐 ATR 倍数

    FIXED_LOTS = 0.01
    MAX_SLIPPAGE = 30

    def __init__(self, magic: int, timeframe: str, data_provider=None):
        super().__init__(magic, timeframe, data_provider)
        self._indicator_warned = False
        self._exit_state: dict = {}
        self._last_exit_detail: Optional[dict] = None

    # ═══════════════ 辅助 ═══════════════

    def _warn_missing(self, detail: str) -> None:
        """fail-loud：关键指标缺失只警告一次（历史教训：静默 return → 23 天零开仓）"""
        if not self._indicator_warned:
            self._indicator_warned = True
            logger.warning(f"[{self.name}] 关键指标缺失，判定无法进行: {detail}")

    def _need_bars(self) -> int:
        return max(self.K + 1, self.EXPAND_LOOK + 1)

    def _axis(self) -> Optional[dict]:
        """读 bar1 四轴：nsp / sf,ss / z / body，外加 B 模式的压缩量 lo_nsp。"""
        n = self._need_bars()
        ef = self.get_indicator(self.EMA_FAST_KEY)
        es = self.get_indicator(self.EMA_SLOW_KEY)
        atr = self.get_indicator("atr")
        if ef is None or es is None or atr is None or atr <= 0:
            self._warn_missing(f"{self.EMA_FAST_KEY}/{self.EMA_SLOW_KEY}/atr 不可用")
            return None

        s_f = self.get_indicator_series(self.EMA_FAST_KEY, n)
        s_s = self.get_indicator_series(self.EMA_SLOW_KEY, n)
        s_a = self.get_indicator_series("atr", n)
        if min(len(s_f), len(s_s), len(s_a)) < n:
            self._warn_missing(
                f"序列不足（需 {n} 根，实得 {min(len(s_f), len(s_s), len(s_a))}）"
                "——新键无 DB 历史时不判定")
            return None

        bar1 = self.candles[-2] if len(self.candles) >= 2 else None
        if bar1 is None:
            return None
        try:
            ef, es, atr = float(ef), float(es), float(atr)
            sf = float(s_f[-1]) - float(s_f[-1 - self.K])
            ss = float(s_s[-1]) - float(s_s[-1 - self.K])
            # 压缩量：近 EXPAND_LOOK 根（不含当前 bar1），逐根用该根自己的 ATR
            lo_nsp = min(abs(float(s_f[i]) - float(s_s[i])) / float(s_a[i])
                         for i in range(n - 1))
        except (TypeError, ValueError, ZeroDivisionError):
            return None

        return {
            "ef": ef, "es": es, "atr": atr, "sf": sf, "ss": ss,
            "nsp": (ef - es) / atr,
            "z": (bar1.close - ef) / atr,
            "body": abs(bar1.close - bar1.open),
            "lo_nsp": lo_nsp,
            "bar1": bar1,
        }

    # ═══════════════ 入场 ═══════════════

    def _match_a(self, ax: dict, dirn: int) -> bool:
        """A 回踩顺势：趋势态 + 双线斜率同向 + bar1 回踩 EMA20 且收盘站回（|z| 受限）。"""
        if abs(ax["nsp"]) < self.T_TREND:
            return False
        if not (ax["sf"] * dirn > 0 and ax["ss"] * dirn > 0):
            return False
        b = ax["bar1"]
        if dirn > 0:
            return (b.low <= ax["ef"]) and (b.close > ax["ef"]) and (ax["z"] <= self.Z_MAX)
        return (b.high >= ax["ef"]) and (b.close < ax["ef"]) and (ax["z"] >= -self.Z_MAX)

    def _match_b(self, ax: dict, dirn: int) -> bool:
        """B 压缩突破：近 EXPAND_LOOK 根曾压缩 + 当前 bar1 实体扩张。"""
        if abs(ax["nsp"]) < self.T_TREND:
            return False
        if ax["lo_nsp"] > self.T_FLAT:
            return False
        return ax["body"] > self.BODY_ATR * ax["atr"]

    def generate_signal(self) -> Optional[tuple]:
        if len(self.candles) < 30:
            return None
        ax = self._axis()
        if ax is None:
            return None

        dirn = 1 if ax["nsp"] > 0 else -1

        # A 优先于 B（与回测 signal_at 判定顺序一致）
        if self._match_a(ax, dirn):
            mode = "A"
        elif self._match_b(ax, dirn):
            mode = "B"
        else:
            return None

        iv = {"mode": mode, "nsp0": round(ax["nsp"], 4), "atr0": round(ax["atr"], 4),
              "sf": round(ax["sf"], 4), "ss": round(ax["ss"], 4), "z": round(ax["z"], 4),
              "lo_nsp": round(ax["lo_nsp"], 4),
              "ema_fast": round(ax["ef"], 2), "ema_slow": round(ax["es"], 2)}
        tag = f"EMAREGIME-{mode}"
        if dirn > 0:
            logger.info(f"[{self.name}] 做多 {mode}: nsp={ax['nsp']:.3f} "
                        f"ema20={ax['ef']:.2f} ema60={ax['es']:.2f} z={ax['z']:.2f}")
            return ("BUY", 1, 0, [tag], [], iv)
        logger.info(f"[{self.name}] 做空 {mode}: nsp={ax['nsp']:.3f} "
                    f"ema20={ax['ef']:.2f} ema60={ax['es']:.2f} z={ax['z']:.2f}")
        return ("SELL", 0, 1, [], [tag], iv)

    # ═══════════════ SL/TP ═══════════════

    def get_dynamic_sl_tp(self, direction: str, entry_price: float,
                          atr_val: float = None) -> tuple:
        """SL 放 EMA60 外 SL_ATR×ATR（对齐回测 sl = es_j ∓ sl_atr×atr_j）；
        TP 返回 0 = 无止盈，出场完全交给三层出场。"""
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if not atr_val or atr_val <= 0:
            atr_val = 10.0
        es = self.get_indicator(self.EMA_SLOW_KEY)
        base = float(es) if es is not None else entry_price
        dist = self.SL_ATR * atr_val
        if direction == "BUY":
            return base - dist, 0
        return base + dist, 0

    # ═══════════════ 出场 ═══════════════

    def _init_exit_state(self, ticket: str) -> None:
        """初始化出场状态（幂等）。nsp0/atr0 依次取自：最近一次信号 → 当前轴。"""
        if ticket in self._exit_state:
            return
        iv = (getattr(self, "_last_signal", None) or {}).get("indicator_values") or {}
        nsp0, atr0 = iv.get("nsp0"), iv.get("atr0")
        if nsp0 is None or atr0 is None:
            ax = self._axis()
            if ax is None:
                return
            nsp0, atr0 = ax["nsp"], ax["atr"]
        self._exit_state[ticket] = {"nsp0": float(nsp0), "atr0": float(atr0),
                                    "peak": None, "rev": 0, "last_rev_bar": None}

    def mark_extreme_entry(self, ticket) -> None:
        """引擎告知入场已成交（**无 entry_signal**）：冻结 nsp0 / atr0。"""
        self._last_exit_detail = None       # 新仓出生即清空，防上一笔归因串到本笔
        self._init_exit_state(str(ticket))

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """三层出场：① 带宽衰减 ② 快线斜率连续反向 ③ chandelier。"""
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is None:
            # 惰性兜底：mark_extreme_entry 未被调用（或未取到 nsp0）时补初始化
            self._init_exit_state(t)
            st = self._exit_state.get(t)
            if st is None:
                return False

        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY")
        price = bid if is_buy else ask

        ax = self._axis()
        if ax is None:
            return False

        # ③ chandelier（tick 级，最灵敏，先判）
        if st["peak"] is None:
            st["peak"] = float(getattr(position, "open_price", price))
        if is_buy:
            st["peak"] = max(st["peak"], price)
            if price < st["peak"] - self.CHAND * st["atr0"]:
                self._last_exit_detail = {"exit_type": "chandelier", "side": "LONG",
                                          "price": round(price, 2),
                                          "peak": round(st["peak"], 2)}
                logger.info(f"[{self.name}] 出场 chandelier {price:.2f} peak={st['peak']:.2f}")
                return True
        else:
            st["peak"] = min(st["peak"], price)
            if price > st["peak"] + self.CHAND * st["atr0"]:
                self._last_exit_detail = {"exit_type": "chandelier", "side": "SHORT",
                                          "price": round(price, 2),
                                          "peak": round(st["peak"], 2)}
                logger.info(f"[{self.name}] 出场 chandelier {price:.2f} peak={st['peak']:.2f}")
                return True

        # ① 带宽衰减
        if abs(ax["nsp"]) < self.EXIT_RETAIN * abs(st["nsp0"]):
            self._last_exit_detail = {"exit_type": "band_decay",
                                      "nsp": round(ax["nsp"], 4),
                                      "nsp0": round(st["nsp0"], 4)}
            logger.info(f"[{self.name}] 出场 带宽衰减 nsp={ax['nsp']:.3f} (入场 {st['nsp0']:.3f})")
            return True

        # ② 快线斜率连续反向（**按 bar1 去重**：同一闭合 bar 只计一次，对齐回测逐 bar 口径）
        dirn = 1 if st["nsp0"] > 0 else -1
        bar_ts = self.candles[-2].time if len(self.candles) >= 2 else None
        if ax["sf"] * dirn < 0:
            if st.get("last_rev_bar") != bar_ts:
                st["rev"] += 1
                st["last_rev_bar"] = bar_ts
            if st["rev"] >= self.SLOPE_REV:
                self._last_exit_detail = {"exit_type": "slope_reversal",
                                          "sf": round(ax["sf"], 4), "count": st["rev"]}
                logger.info(f"[{self.name}] 出场 斜率翻转 sf={ax['sf']:.3f} ×{st['rev']}")
                return True
        else:
            st["rev"] = 0
            st["last_rev_bar"] = None
        return False

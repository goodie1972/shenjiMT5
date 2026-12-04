# -*- coding: utf-8 -*-
"""Trend Breakout BUY M30 v2 — 趋势启动捕捉（仅做多）
================================================================================
v1（magic 661801，2026-11-01）判负后按五阶段改造路线重做。v1 的病不是「逻辑错」，
是出场尺度撑不住：2.5×ATR 的 Chandelier 把趋势第一波的正常回抽当成趋势结束。

v2 相对 v1 的四项改动（每项都有等重口径回测支撑，见「回测读数」）：
  ① 入场加 CCI(14) ≥ 150 强度门（多单）；
  ② 出场宽度 2.5×ATR → 12×ATR（Chandelier 与订单硬止损同宽），时间止损 48h → 192h；
  ③ EMA 死叉出场需连续 3 根 M30 确认（CROSS_GRACE_BARS=3，按 bar 计数）；
  ④ 做空侧冻结：generate_signal 只产 BUY。

回测读数（1 oz 等重、含点差 0.41$/oz 来回 + 0.5$ 固定费；3Y=2023-11~2026-10 /
5Y=2021-11~ / 10Y=2016-11~；引擎保护档已声明，与实盘同构）：
  PF      2.735 / 2.183 / 2.134      Σ$/oz  758.9 / 911.2 / 1332.2
  年正     4/4 / 6/6 / 8/11           最大回撤 162.9$/oz（同结构无保护档 253.5）
  中位持仓 73 根 M30（≈36h）
10Y 年正 8/11 = 72.7%，未过立项时定的 75% 年度一致性线（负年 2016/2018/2021）——
按实盘口径照实记录，不靠换窗口或删格凑通过。

为什么空单冻结（不是「先写着以后用」）：
  同一套 EMA 死叉 + ADX + 创新低入场，空单 PF 在 3Y/5Y/10Y 为 0.153/0.175/0.179
  （V0 原尺度），把出场放宽到 8×ATR 并叠加 CCI 门禁后仍只有 0.372/0.458/0.553；
  20 年全历史 −$2,794.8/oz、2018~2023 熊市段 −$533.8/oz。四个独立年代全负 =
  无边际，不是尺度或门禁能救的。空单侧要重新立项（H4/D1 下行结构下的反弹做空），
  属于 Phase 5 假设，不进本文件。

grace=3 的选法（斜坡，不是最优解）：g1→g3→g4→g5→g6→无交叉的 PF 阶梯为
10Y 1.975→2.107→2.086→2.107→2.371→2.474，三窗口都不存在内部极值 → 说明死叉出场
本身就是净损害。g5 起仓位集开始缩小（10Y n 172→171→169，年正 5Y 掉到 5/6）= 换样本
比较，拒绝；g4 在 10Y 劣于 g3 → 按「更宽/更激进档必须三窗同时不劣才取」退回 g3。
彻底删掉死叉出场的那一格（10Y PF 2.474、9/11 年正、Σ +84%）中位持仓 70→239 根、
>72h 持仓占比 21%→73%，那是另一条策略，不是本策略的一个旋钮。

实盘专属缺陷（回测看不见，本次一并修）：
  v1 的 STATE_MAX_AGE=72h 且 saved_at 只在入场写一次、清理时不判断仓位是否还活着，
  而实测 19~22% 的仓位持仓超过 72h（最长 274 根 ≈137h）→ 这些仓的 peak/atr0 会在
  持仓中被清掉，Chandelier 极值重置、192h 时间止损失守（重启后必现）。
  v2 改为：saved_at 每次出场检查心跳续期 + STATE_MAX_AGE 提到 168h（>192h 时间止损
  对应的墙钟跨度含周末），并在 _load_state 里恢复 cross_n/cross_bar_ts（v1 的白名单
  会把新增状态键静默丢弃 → 重启后 grace 计数归零）。

作者: goodie1972 | 日期: 2026-11-02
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

STRATEGY_VERSION = "v2"
STRATEGY_MAGIC = 661802
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 661801, "date": "2026-11-01",
     "desc": "初始版本：EMA 交叉 + ADX 上升 + 极值突破。判负禁用"
             "（2.5×ATR 出场尺度撑不住趋势回抽，多单 PF 3Y 0.797）。"},
    {"version": "v2", "magic": 661802, "date": "2026-11-02",
     "desc": "仅做多 + CCI≥150 门禁；出场 12×ATR、时间止损 192h、死叉需连续 3 根确认；"
             "声明引擎保护档（分批 12×ATR / 25%，关 BE 与 trail）；"
             "STATE_MAX_AGE 72h→168h 并改心跳续期，_load_state 恢复 grace 计数。"},
]


class TrendBreakoutBuyM30V2Strategy(BaseStrategy):
    """EMA20/60 金叉突破 + ADX 上升 + CCI 强度门 · M30 · 仅做多 · v2"""

    name = "trend_breakout_buy_m30"
    default_timeframe = "M30"
    TIMEFRAME = "M30"

    # ── 入场参数 ──
    CROSS_LOOKBACK = 3        # 交叉在最近 N 根内发生
    ADX_MIN = 20.0            # ADX 最低门限
    ADX_RISING_BARS = 2       # ADX 连续上升 N 根
    EXTREME_LOOKBACK = 20     # 价格创 N 根极值
    CCI_MIN_LONG = 150.0      # 多单强度门（TA-Lib CCI(14) 与 MT4 iCCI 走查：3159 根差 3 根）

    # ── 出场参数 ──
    CHANDELIER_MULT = 12.0    # Chandelier 与订单硬止损同宽
    TIME_STOP_HOURS = 192
    CROSS_GRACE_BARS = 3      # EMA 反向交叉需连续 N 根 M30 才离场（按 bar 计数）

    # ── 引擎保护档（2026-10-28 起分批不可关闭，故显式声明为已回测的那一档）──
    # 不声明会落到全局默认 2.0×ATR / 50%，实测把 PF 从 2.1 打到 0.31（中位持仓 8 根）。
    PARTIAL_TP_ATR = 12.0
    PARTIAL_TP_FRAC = 0.25
    PARTIAL_TRAIL_ATR = 12.0
    PROTECTION_BE_TRIGGER_ATR = 0.0
    PROTECTION_TRAIL_ATR = 0.0

    # ── 指标键 ──
    EMA_FAST_KEY = "ema_20"
    EMA_SLOW_KEY = "ema_60"
    ATR_KEY = "atr"
    ADX_KEY = "adx"
    CCI_KEY = "cci"

    M30_SECONDS = 1800

    # 状态持久化
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 168 * 3600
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
                    # grace 计数必须一起恢复：漏一个键 = 重启后确认根数归零
                    self._exit_state[str(t)] = {
                        "peak": (float(st["peak"]) if st.get("peak") is not None else None),
                        "atr0": float(st["atr0"]),
                        "entry_bar_ts": st.get("entry_bar_ts"),
                        "cross_n": int(st.get("cross_n") or 0),
                        "cross_bar_ts": st.get("cross_bar_ts"),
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
                # saved_at 由出场检查心跳续期，因此这里只会清掉已离场的票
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
                    "state_version": 2,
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
        cci = self.get_indicator(self.CCI_KEY)

        if any(v is None for v in [ema20, ema60, atr_val, adx_val, cci]):
            self._warn_missing("关键指标缺失")
            return None
        if atr_val <= 0:
            return None

        # ── 条件 1：EMA 交叉在最近 CROSS_LOOKBACK 根内发生 ──
        ema20_series = self.get_indicator_series(self.EMA_FAST_KEY, self.CROSS_LOOKBACK + 1)
        ema60_series = self.get_indicator_series(self.EMA_SLOW_KEY, self.CROSS_LOOKBACK + 1)
        if len(ema20_series) < self.CROSS_LOOKBACK + 1 or len(ema60_series) < self.CROSS_LOOKBACK + 1:
            return None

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
        adx_pass = adx_val >= self.ADX_MIN
        adx_series = self.get_indicator_series(self.ADX_KEY, self.ADX_RISING_BARS + 1)
        adx_rising = (len(adx_series) >= self.ADX_RISING_BARS + 1
                      and all(float(adx_series[-(i + 1)]) >= float(adx_series[-(i + 2)])
                              for i in range(self.ADX_RISING_BARS)))
        if not (adx_pass and adx_rising):
            return None

        # ── 条件 3：价格创极值突破 ──
        bar1 = self.candles[-2]
        lows = self.get_bar1_series("low", self.EXTREME_LOOKBACK)
        highs = self.get_bar1_series("high", self.EXTREME_LOOKBACK)

        if cross_type == "DEATH":
            # 空单冻结：四年代实测无边际（3Y/5Y/10Y PF 0.153/0.175/0.179，
            # 放宽出场+门禁仍 0.372/0.458/0.553，20Y −$2,794.8/oz）。
            # 保留检测分支是为了让「出现过死叉但被冻结」在日志里可见，不是留待启用。
            if len(lows) < self.EXTREME_LOOKBACK or bar1.low > min(lows[:-1]):
                return None
            logger.debug(f"[{self.name}] 死叉信号已冻结（空单关闭）bar1={bar1.time}")
            return None

        if len(highs) < self.EXTREME_LOOKBACK or bar1.high < max(highs[:-1]):
            return None
        prev_high = float(max(highs[:-1]))

        # ── 条件 4：CCI 强度门（多单）──
        cci_pass = cci >= self.CCI_MIN_LONG
        if not cci_pass:
            return None

        gates = [
            self.gate("ema_cross", "EMA20 上穿 EMA60", value=cross_type,
                      threshold="GOLDEN", pass_=True,
                      desc=f"最近 {self.CROSS_LOOKBACK} 根内发生"),
            self.gate("adx", "ADX 强度", value=round(adx_val, 2),
                      threshold=self.ADX_MIN),
            self.gate("adx_rising", "ADX 连续上升", value=self.ADX_RISING_BARS,
                      threshold=f">={self.ADX_RISING_BARS} 根"),
            self.gate("extreme_high", f"{self.EXTREME_LOOKBACK} 根新高",
                      value=round(bar1.high, 2), threshold=round(prev_high, 2)),
            self.gate("cci", "CCI 强度门", value=round(cci, 2),
                      threshold=self.CCI_MIN_LONG),
        ]

        iv = {
            "atr0": round(atr_val, 4),
            "entry_bar_ts": self._bar1_ts(),
            "adx": round(adx_val, 2),
            "cci": round(cci, 2),
            "cross_type": cross_type,
            "ema_20": round(ema20, 2), "ema_60": round(ema60, 2),
        }

        self._last_signal_bar_ts = bar_ts
        self._flush_state(force=True)

        logger.info(f"[{self.name}] 做多: cross={cross_type} adx={adx_val:.1f} "
                    f"cci={cci:.1f} ema20={ema20:.2f} ema60={ema60:.2f} "
                    f"high={bar1.high:.2f}")
        return (OrderType.BUY, 1, 0, ["TREND-BREAKOUT-BUY"], [], iv, 1,
                {"long": gates, "short": []})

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
            "cross_n": 0,
            "cross_bar_ts": None,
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
        if st is not None:
            # 心跳：仓位还在被检查就不会被 STATE_MAX_AGE 清掉（v1 缺这一步）
            st["saved_at"] = time.time()
        return st

    def _cross_confirm(self, st: dict, crossed: bool) -> int:
        """反向交叉按 bar 计数：同一根 M30 内的多个 tick 只算 1 根确认。

        v1/p2cg 曾按 tick 计数，指标在一根 bar 内不变 → grace=N 只是挑了根内第几个
        tick 出场，读数与 tick 顺序同构（已作废）。
        """
        bar_ts = self._bar1_ts()
        if not crossed:
            st["cross_n"] = 0
            st["cross_bar_ts"] = None
        elif bar_ts is not None and bar_ts != st.get("cross_bar_ts"):
            st["cross_n"] = int(st.get("cross_n", 0)) + 1
            st["cross_bar_ts"] = bar_ts
        return int(st.get("cross_n", 0))

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """全平出场：Chandelier / EMA 反向交叉（连续 N 根）/ 时间止损"""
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
        if ((is_buy and price <= st["peak"] - stop_dist)
                or ((not is_buy) and price >= st["peak"] + stop_dist)):
            logger.info(f"[{self.name}] Chandelier {side}: price={price:.2f} "
                        f"peak={st['peak']:.2f} dist={stop_dist:.2f}")
            self._last_exit_detail = {"exit_type": "chandelier", "side": side,
                                      "close": round(price, 2), "peak": round(st["peak"], 2)}
            self._flush_state(force=True)
            return True

        # ② EMA 反向交叉：需连续 CROSS_GRACE_BARS 根成立
        ema20 = self.get_indicator(self.EMA_FAST_KEY)
        ema60 = self.get_indicator(self.EMA_SLOW_KEY)
        crossed = (ema20 is not None and ema60 is not None
                   and ((is_buy and ema20 < ema60) or ((not is_buy) and ema20 > ema60)))
        n_cross = self._cross_confirm(st, crossed)
        if crossed and n_cross >= self.CROSS_GRACE_BARS:
            logger.info(f"[{self.name}] EMA 反向交叉离场 {side}（连续 {n_cross} 根）")
            self._last_exit_detail = {
                "exit_type": "ema_death_cross" if is_buy else "ema_golden_cross",
                "side": side, "cross_bars": n_cross}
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

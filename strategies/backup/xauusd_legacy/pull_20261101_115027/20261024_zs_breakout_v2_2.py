# -*- coding: utf-8 -*-
"""缠论「中枢突破」策略 · M30 · magic 661803 · v2.2（2026-10-29 保护层接管版）

基于 70 组参数网格扫描 + MAE 死亡带分析 + Walk-forward 验证得出的最优参数。

优化依据（详见回测 backtest/zs_breakout_param_grid.json）：
  1. 细网格扫描 hold(24~60 step4) × sl(2.0~5.0 step0.5) = 70 组：
     Sharpe 高原区位于 hold 28~44 × sl 2.5~4.0（全部 Sharpe>4.0），
     曲面平滑（相邻参数跳变<1.0）→ 非过拟合尖刺而是真实高原。
     全局最优 hold=32/sl=3.0 Sharpe=4.32。
  2. MAE 死亡带分析：SL=3.0 被扫的 4950 笔放到 SL=4.0 中，
     73% 仍被 SL 扫掉，仅 8% 翻正 → SL=3.0 是赢家/输家天然分界。
  3. Walk-forward（IS 2006-2020 → OOS 2021-2026）：
     hold=32/sl=3.0 IS Sharpe=3.29, OOS Sharpe=3.14, 保留率 95.4%。

v2.0 vs v1.2 参数差异：
  - hold_bars:     24 → 32  （高原中心，trend 利润空间充足）
  - sl_atr_mult:   2.0 → 3.0 （MAE 死亡带分析确认 3.0 为最优止损位）
  - partial_atr:   1.0 → 关闭（第一轮回测发现分批止盈是最大杀手，
                   关闭后 PnL -5016→+6127，Sharpe -2.43→1.96）
  - use_trend_filter: True → False （趋势门关掉略好，H4 门已足够过滤）
  - use_h4_gate:   True → True（保留，关掉灾难性 -9373）

v1.2 → v2.0 回测对比（M30 全量 243595 根，2006-2026，mp5）：
  v1.2 原参:  17929笔  59.6%  PnL=-5016  DD=6908  Sharpe=-2.43
  v2.0 优化: 12073笔  43.9%  PnL=+17422  DD=2822  Sharpe=+4.32
  提升: PnL +22438, Sharpe +6.75, DD -59%, 近1年PnL 251→11154
  分年仅 7 个亏损年（06/07/12/14/16/17/18），亏损均在 -600 以内
"""

import json
import logging
import os
import threading
import time
from typing import Optional

from core.bridge import OrderType
from core.runtime_config import RuntimeConfig as _RuntimeConfig
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v2.2"
STRATEGY_MAGIC = 661803
STRATEGY_LEGACY_MAGICS: list[int] = [661803]
STRATEGY_CHANGELOG = [
    {"version": "v2.2", "magic": 661803, "date": "2026-10-29",
     "desc": ("接入引擎保护层：PROTECTION_TICK=True、PARTIAL_TP_ATR=2.0（v2.0 曾关闭分批，"
              "2026-10-29 按『所有策略必须分批』决策恢复）、TRAIL_ATR=3.0；保本由引擎 1.0×ATR 执行；"
              "未换 magic")},
    {"version": "v2.1", "magic": 661803, "date": "2026-10-24",
     "desc": ("P0 归因修复（交易行为零变化）：入场补结构化 gates（中枢突破/中枢方向/"
              "EMA20-60 趋势门/H4 斜率/ATR），出场补 _last_exit_detail（hold_bars / "
              "mid_cross / partial_tp），供 trades.context_json 记录真实入场/出场逻辑与"
              "当时指标；参数、magic、信号条件完全不变。")},
    {"version": "v2.0", "magic": 661803, "date": "2026-10-20",
     "desc": ("参数优化版：基于 70 组网格扫描 + MAE 死亡带 + Walk-forward 验证。"
              "hold_bars 24→32（高原中心）、sl_atr_mult 2.0→3.0（MAE 死亡带确认）、"
              "partial_atr 1.0→关闭（分批止盈是最大杀手，关闭 PnL -5016→+6127）、"
              "use_trend_filter True→False（H4 门已足够）。"
              "回测(全量 mp5): 12073笔/43.9%/+17422/Sharpe4.32/DD2822。"
              "Walk-forward: IS 3.29 → OOS 3.14 保留率 95.4%。")},
    {"version": "v1.2", "magic": 661803, "date": "2026-10-13",
     "desc": ("彻底重写：原文件损坏无法 import（Ellipsis 占位 reload_config 每次热重载"
              "抛 'ellipsis' 异常打崩引擎主循环 → K线 halt；5 份重复 check_partial_exit；"
              "缺 import；每 tick 绝对路径 import tmp 回测脚本 + 全量读 20 年 parquet）。"
              "现逻辑自包含：纯 Python 缠论 inclusion/分型/中枢（与 chan_zs_breakout 回测"
              "同一因果口径，600 根窗口、每换一根 bar1 增量重算）；逐 bar 去重；中枢/触发态/"
              "出场态持久化 data/strategy_state/（重启不重复开仓）；出场=hold_bars 时间 + "
              "回穿中枢中轴(盈利≥0.5ATR) + 分批止盈 1.0ATR + 服务器 2.0ATR 硬止损。"
              "参数与回测一致：margin=0.25 / hold=24 / 双门默认开。")},
    {"version": "v1.1", "magic": 661803, "date": "2026-10-13",
     "desc": ("修复 reload_config 崩溃（Ellipsis 占位符）。注：该次修复后文件仍因 5 份"
              "重复 check_partial_exit 缩进错乱无法编译，最终由 v1.2 整体重写取代。")},
    {"version": "v1", "magic": 661803, "date": "2026-10-12",
     "desc": ("中枢突破策略首次入库：M30 周期、magic 661803、EMA20/60 趋势门、"
              "ATR 0.25margin 突破阈值、hold_bars 参数控制离场、use_h4 门控开关。"
              "回测(2 年窗口 margin=0.25 · 成本 0.02%)配置 hold24+h4 夏普 1.68,"
              "总回报 +106.05%,年化 43.79%。信号契约：on_tick 存 signal.value,"
              "引擎判 direction==BUY 后传 OrderType 给 get_dynamic_sl_tp。")},
]


# ─────────────── 缠论纯函数（移植自 v1.2，严格因果口径）───────────────

def _inclusion_stream(candles: list) -> list:
    """K线包含关系合并（greedy）。每个元素在下一元素加入时定稿。
    输入 Candle 列表（旧→新）；末根未闭合 bar0 允许参与合并，但分型确认
    条件（需 j+2 存在）保证未定稿结构不会产生信号。"""
    kl = []
    for i, c in enumerate(candles):
        ch, cl = c.high, c.low
        if not kl:
            kl.append({"high": ch, "low": cl, "created": i, "time": c.time})
            continue
        ph, pl = kl[-1]["high"], kl[-1]["low"]
        inc = (ph <= ch and pl >= cl) or (ph >= ch and pl <= cl)
        if inc:
            if len(kl) >= 2:
                up = kl[-2]["high"] < ph
            else:
                up = ch >= ph
            if up:
                if ch >= ph:
                    kl[-1]["high"] = ch
                kl[-1]["low"] = max(pl, cl)
            else:
                if ch <= ph:
                    kl[-1]["low"] = cl
                kl[-1]["high"] = min(ph, ch)
        else:
            kl.append({"high": ch, "low": cl, "created": i, "time": c.time})
    return kl


def _fractals_with_confirm(kl: list) -> list:
    """分型：kl[j] 的分型需 kl[j+2] 加入（kl[j+1] 定稿）才可确认。
    confirm = 可知时刻对应的 K 线索引（严格因果，无未来函数）。"""
    out = []
    for j in range(1, len(kl) - 2):
        p, c, n = kl[j - 1], kl[j], kl[j + 1]
        cf = kl[j + 2]["created"]
        if c["high"] > p["high"] and c["high"] > n["high"] and c["low"] > p["low"] and c["low"] > n["low"]:
            out.append({"type": "top", "j": j, "price": c["high"], "confirm": cf, "time": c["time"]})
        elif c["high"] < p["high"] and c["high"] < n["high"] and c["low"] < p["low"] and c["low"] < n["low"]:
            out.append({"type": "bottom", "j": j, "price": c["low"], "confirm": cf, "time": c["time"]})
    return out


def _zhongshu_events(fr: list, n_candles: int, min_gap: int = 4) -> list:
    """流式中枢：连续 4 个异向分型端点定稿 → 三笔区间交集即中枢。
    确认时刻 = 使第 4 端点定稿的分型 confirm。返回按确认升序：
    {'t','low','high','dir3','mid','time'}（time=确认时刻的 K 线时间，作触发去重键）。"""
    evs = []
    pend = None
    ends = []
    for f in fr:
        if pend is None:
            pend = f
            continue
        if f["type"] == pend["type"]:
            if (f["type"] == "top" and f["price"] > pend["price"]) or \
               (f["type"] == "bottom" and f["price"] < pend["price"]):
                pend = f
            continue
        if abs(f["j"] - pend["j"]) >= min_gap:
            ends.append(pend)
            if len(ends) >= 4:
                e1, e2, e3, e4 = ends[-4], ends[-3], ends[-2], ends[-1]
                r1 = (min(e1["price"], e2["price"]), max(e1["price"], e2["price"]))
                r2 = (min(e2["price"], e3["price"]), max(e2["price"], e3["price"]))
                r3 = (min(e3["price"], e4["price"]), max(e3["price"], e4["price"]))
                lo = max(r1[0], r2[0], r3[0])
                hi = min(r1[1], r2[1], r3[1])
                if lo < hi:
                    t = int(min(f["confirm"], n_candles - 1))
                    dir3 = "up" if e4["price"] > e3["price"] else "down"
                    evs.append({"t": t, "low": lo, "high": hi, "dir3": dir3,
                                "mid": (lo + hi) / 2, "time": f["time"]})
            pend = f
    return evs


class ZSBreakoutStrategy(BaseStrategy):
    """缠论中枢突破 · M30 · v2.0（优化参数版，严格因果、状态持久化）"""

    name = "zs_breakout"
    default_timeframe = "M30"
    TIMEFRAME = "M30"

    # ── 核心参数（v2.0 优化，基于 70 组网格扫描）──────────
    hold_bars: int = 32                 # 最大持仓根数（M30 32 根 = 16h）高原中心
    atr_margin: float = 0.25            # 突破阈值 = 中枢区间 ± 0.25×ATR
    use_h4_gate: bool = True            # H4 EMA20 斜率门（必须开）
    use_trend_filter: bool = False       # M30 ema20 vs ema60 趋势门（v2.0 关闭）
    sl_atr_mult: float = 3.0             # 服务器硬止损 = 3.0×ATR（MAE 死亡带确认）
    exit_cross_atr_min: float = 0.5      # 回穿中轴离场要求的最小盈利（×ATR）
    partial_atr: float = 0.0             # 分批止盈触发距离（v2.0 关闭=0.0）
    partial_frac: float = 0.0            # 分批平仓比例（v2.0 关闭）
    partial_min_lots: int = 2            # 手数不足 2 个最小手 → 不分批

    # ── tick 级保护层（2026-10-28 接入：分批 + 保本 + 移动止损）────────
    # 显式 opt-in：引擎看到 PROTECTION_TICK=True 即接管（含分批）。
    # 历史结论备查：v2.0 回测中关闭分批曾让 PnL -5016 → +6127，当时用的是 1.0×ATR；
    # 2026-10-28 按"所有策略一律分批"的决策改为 2.0×ATR —— 14 笔历史回放中分批仅触发
    # 1 次、合计 -529.61 → -526.39，与该结论不是同一量级。
    # 保本沿用全局 1.5×ATR：反事实回放显示 BE≤1.2 会把唯一大赢家(+19.80)打成 -12.74。
    PROTECTION_TICK = True
    PARTIAL_TP_ATR = 2.0                 # 分批触发：距入场 2.0×ATR（入场冻结）
    PARTIAL_TP_MIN_LOTS = 1              # 保护层强制 ≥0.02 手才分批（0.01 手不分批，由保本+trail 管理）
    TRAIL_ATR = 3.0                      # 移动止损带宽（= 服务器 SL 的 3.0×ATR）

    # ── 算法参数 ─────────────────────────────────────────────────
    LOOKBACK = 600                      # 中枢扫描窗口（M30 600 根 ≈ 12 天）
    BAR_SECONDS = 1800                  # M30 一根 = 1800s
    STATE_DIR = "data/strategy_state"
    STATE_TTL_HOURS = 48

    def __init__(self, bridge, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic=magic, timeframe=timeframe)
        self._kl_cache: list = []
        self._fr_cache: list = []
        self._zs_cache: list = []
        self._zs_built_for_bar: Optional[str] = None   # 已按哪根 bar1 构建
        self._triggered: dict = {}                     # {中枢确认时刻str: 'long'/'short'}
        self._last_signal_bar_ts: Optional[str] = None  # 逐 bar 去重键
        self._last_signal_dirn: int = 0
        self._exit_state: dict = {}                    # {ticket: {...}}
        self._last_exit_detail: Optional[dict] = None  # 出场归因（引擎写入 trades.context_json）
        # 持久化基础设施（同 v1.2 范式）
        self._state_lock = threading.Lock()
        self._last_flush_ts: float = 0.0
        self._state_warned = False
        self._load_state()

    # ═══════════════ 状态持久化（重启不重复开仓 / 不丢已触发中枢）═══════════════

    def _state_path(self) -> str:
        return os.path.join(self.STATE_DIR, f"{self.name}_exit_state.json")

    def _load_state(self) -> None:
        try:
            p = self._state_path()
            if not os.path.exists(p):
                return
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = time.time()
            if now - float(data.get("saved_at", 0)) > self.STATE_TTL_HOURS * 3600:
                logger.info(f"[{self.name}] 状态文件过期(>{self.STATE_TTL_HOURS}h)，忽略")
                return
            self._triggered = {str(k): v for k, v in (data.get("triggered") or {}).items()}
            self._last_signal_bar_ts = data.get("last_signal_bar_ts")
            self._last_signal_dirn = int(data.get("last_signal_dirn") or 0)
            for tk, st in (data.get("exit_state") or {}).items():
                if isinstance(st, dict) and not st.get("partial_done"):
                    try:
                        self._exit_state[str(tk)] = {
                            "entry": float(st["entry"]),
                            "entry_time": float(st.get("entry_time", 0)),
                            "peak": float(st.get("peak", st["entry"])),
                            "partial_atr": st.get("partial_atr"),
                            "partial_done": False,
                        }
                    except (KeyError, TypeError, ValueError):
                        continue
            if self._triggered or self._exit_state:
                logger.info(f"[{self.name}] 恢复状态: 已触发中枢 {len(self._triggered)} 个, "
                            f"出场状态 {len(self._exit_state)} 票")
        except Exception as e:  # noqa: BLE001 —— 状态恢复失败不阻塞交易
            if not self._state_warned:
                logger.warning(f"[{self.name}] 状态恢复失败: {e}")
                self._state_warned = True

    def _flush_state(self) -> None:
        now = time.time()
        if now - self._last_flush_ts < 15:   # 15s 节流
            return
        self._last_flush_ts = now
        try:
            with self._state_lock:
                d = os.path.dirname(self._state_path())
                if d:
                    os.makedirs(d, exist_ok=True)
                payload = {
                    "triggered": self._triggered,
                    "last_signal_bar_ts": self._last_signal_bar_ts,
                    "last_signal_dirn": self._last_signal_dirn,
                    "exit_state": self._exit_state,
                    "saved_at": now,
                }
                tmp = self._state_path() + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False)
                os.replace(tmp, self._state_path())
        except Exception as e:  # noqa: BLE001
            if not self._state_warned:
                logger.warning(f"[{self.name}] 状态落盘失败: {e}")
                self._state_warned = True

    # ═══════════════ 中枢结构（每换一根 bar1 才重算一次）═══════════════

    def _rebuild_zhongshu(self, candles: list) -> None:
        if len(candles) < 3:
            return
        bar1 = candles[-2]
        bar1_key = f"{bar1.time}:{len(candles)}"
        if bar1_key == self._zs_built_for_bar:
            return
        window = candles[-self.LOOKBACK:]
        kl = _inclusion_stream(window)
        fr = _fractals_with_confirm(kl)
        zs = _zhongshu_events(fr, len(window))
        self._kl_cache, self._fr_cache, self._zs_cache = kl, fr, zs
        self._zs_built_for_bar = bar1_key

    # ═══════════════ H4 门控（只用已闭合 H4 bar，无未来函数）═══════════════

    def _h4_slope_gate(self) -> Optional[str]:
        """H4 近段斜率方向：最近 4 根已闭合 H4 的 4 根均值 vs 前 4 根均值。
        返回 'UP'/'DOWN'/None（数据不足 → 不拦，与回测口径一致）。"""
        try:
            self._load_h4_data()
            hs = self._h4_candles
            # 末根 H4 可能未闭合（时间戳 ≠ 当前 H4 桶起点已无法区分时保守剔除）
            closed = list(hs)
            if len(closed) >= 2:
                # 用 bar1(M30) 时间判断：H4 末根 time > bar1 time 则必然未闭合
                try:
                    if int(closed[-1].time) > int(self.candles[-2].time):
                        closed = closed[:-1]
                except (ValueError, TypeError):
                    pass
            if len(closed) < 8:
                return None
            closes = [c.close for c in closed]
            recent4 = sum(closes[-4:]) / 4
            prev4 = sum(closes[-8:-4]) / 4
            base = closes[-1] or 1.0
            slope = (recent4 - prev4) / base
            if slope > 0:
                return "UP"
            if slope < 0:
                return "DOWN"
            return None
        except Exception as e:  # noqa: BLE001 —— 门控失败视为无门（放行），与回测缺数据口径一致
            logger.debug(f"[{self.name}] H4 斜率计算失败: {e}")
            return None

    # ═══════════════ Signal generation（严格因果：只用 bar1 及更早）═══════════════

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 120:
            return (None, 0, 0, [], [], {"note": f"candles={len(candles)}<120"})

        bar1 = candles[-2]
        # ── 逐 bar 去重：同一根 bar1 至多发一次信号 ──
        if self._last_signal_bar_ts == bar1.time:
            return (None, 0, 0, [], [], {"note": "same_bar_dedup"})

        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            self._last_signal_bar_ts = bar1.time
            return (None, 0, 0, [], [], {"note": "atr_missing"})

        # v2.0: use_trend_filter=False → 不读 ema20/60 做趋势门
        # 但仍需 ema20/ema60 用于其他用途（如 future 扩展），暂保留读取
        ema20 = self.get_indicator("ema_20")
        ema60 = self.get_indicator("ema_60")
        trend_ok_long, trend_ok_short = True, True  # v2.0 默认放行
        if self.use_trend_filter:
            if ema20 is None or ema60 is None:
                self._last_signal_bar_ts = bar1.time
                return (None, 0, 0, [], [], {"note": "ema_missing"})
            trend_ok_long = ema20 > ema60
            trend_ok_short = ema20 < ema60

        # ── 中枢结构（换根才重算，O(600) 而非每 tick 全量）──
        self._rebuild_zhongshu(candles)
        zs = self._zs_cache
        if not zs:
            self._last_signal_bar_ts = bar1.time
            return (None, 0, 0, [], [], {"note": "no_zhongshu"})

        z = zs[-1]                     # 最近一个已确认中枢
        z_key = str(z["time"])
        direction = None
        factors = []
        h4s = None

        if z_key not in self._triggered:
            hi = z["high"] + self.atr_margin * atr_val
            lo = z["low"] - self.atr_margin * atr_val
            close1 = bar1.close
            if close1 > hi:
                cand, side = OrderType.BUY, "long"
            elif close1 < lo:
                cand, side = OrderType.SELL, "short"
            else:
                cand, side = None, None
            if cand is not None:
                factors.append(f"ZS-BREAKOUT-{side.upper()}")
                # 趋势门（v2.0 默认关闭）
                if self.use_trend_filter:
                    if (side == "long" and not trend_ok_long) or \
                       (side == "short" and not trend_ok_short):
                        cand = None
                        factors.append("BLOCKED-TREND")
                # H4 门（数据不足 → 放行，与回测口径一致）
                if cand is not None and self.use_h4_gate:
                    h4s = self._h4_slope_gate()
                    if h4s is not None:
                        if (side == "long" and h4s != "UP") or (side == "short" and h4s != "DOWN"):
                            cand = None
                            factors.append("BLOCKED-H4")
                        else:
                            factors.append(f"H4-{h4s}")
                if cand is not None:
                    direction = cand
                    self._triggered[z_key] = side
                    self._flush_state()
                    factors.append("TREND" if self.use_trend_filter else "NO-TREND")
                    factors.append("H4GATE" if self.use_h4_gate else "NO-H4GATE")

        if direction is None:
            self._last_signal_bar_ts = bar1.time
            self._last_signal_dirn = 0
            return (None, 0, 0, [], [],
                    {"atr": round(atr_val, 2), "z_lo": round(z["low"], 2),
                     "z_hi": round(z["high"], 2), "z_dir": z["dir3"],
                     "triggered": len(self._triggered)})

        self._last_signal_bar_ts = bar1.time
        self._last_signal_dirn = 1 if direction == OrderType.BUY else -1
        if direction == OrderType.BUY:
            fl, fs, s1, s2 = factors, [], 1, 0
        else:
            fl, fs, s1, s2 = [], factors, 0, 1

        side_key = "long" if direction == OrderType.BUY else "short"
        breakout_level = hi if direction == OrderType.BUY else lo
        gates = {"long": [], "short": []}
        gates[side_key] = [
            self.gate(
                "zs_breakout", "收盘突破中枢边界",
                round(close1, 2), round(breakout_level, 2), True,
                desc=f"中枢 [{z['low']:.2f}, {z['high']:.2f}] + ATR缓冲 {self.atr_margin}×ATR",
            ),
            self.gate(
                "z_dir", "中枢方向", z.get("dir3"), None, True,
                desc="v2.0 仅记录方向，不作过滤",
            ),
            self.gate(
                "trend", "EMA20/60 趋势门",
                {"ema20": round(ema20, 2) if ema20 is not None else None,
                 "ema60": round(ema60, 2) if ema60 is not None else None},
                None, True, enabled=bool(self.use_trend_filter),
            ),
            self.gate(
                "h4", "H4 斜率门", h4s, None, True,
                enabled=bool(self.use_h4_gate),
                desc="数据不足时放行" if h4s is None else "",
            ),
            self.gate("atr", "ATR(14)", round(atr_val, 2), None, True),
        ]
        return (direction, s1, s2, fl, fs,
                {"atr": round(atr_val, 2), "z_lo": round(z["low"], 2),
                 "z_hi": round(z["high"], 2), "z_dir": z["dir3"],
                 "entry_bar": str(bar1.time)},
                None, gates)

    # ═══════════════ SL/TP ═══════════════

    def get_dynamic_sl_tp(self, direction, entry_price: float) -> tuple[float, float]:
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            # ATR 缺失 → 固定 3% 兜底，不设 TP（由 check_ema20_exit 主动管理）
            if direction == OrderType.BUY:
                return round(entry_price * 0.97, 2), 0
            return round(entry_price * 1.03, 2), 0
        dist = atr_val * self.sl_atr_mult  # v2.0: 3.0×ATR
        if direction == OrderType.BUY:
            return round(entry_price - dist, 2), 0
        return round(entry_price + dist, 2), 0

    # ═══════════════ 持仓状态登记 ═══════════════

    def mark_extreme_entry(self, ticket: int | str, entry_signal: Optional[dict] = None) -> None:
        """开仓（含引擎重启恢复）时登记出场状态；已有则不动。
        新签名（带 entry_signal）——引擎 _mark_extreme_entry_compat 会按
        inspect 探测签名调用，兼容两种。"""
        try:
            tk = str(ticket)
            if tk in self._exit_state:
                return
            price, entry_time = 0.0, 0.0
            try:
                for p in self.bridge.get_positions(self.symbol):
                    if str(p.ticket) == tk:
                        price = float(p.open_price)
                        try:
                            entry_time = float(p.open_time)
                        except (ValueError, TypeError):
                            entry_time = 0.0
                        break
            except Exception:  # noqa: BLE001
                pass
            if price <= 0:
                return
            atr0 = self.get_indicator("atr")
            self._last_exit_detail = None  # 新仓出生即清空，防止上一笔归因串到本笔
            self._exit_state[tk] = {
                "entry": price,
                "entry_time": entry_time,
                "peak": price,
                "partial_atr": float(atr0) if atr0 and atr0 > 0 else None,
                "partial_done": False,
            }
            self._flush_state()
        except Exception as e:  # noqa: BLE001
            logger.debug(f"[{self.name}] mark_extreme_entry({ticket}) 失败: {e}")

    # ═══════════════ 出场 ═══════════════

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """主动离场：① 持仓满 hold_bars（M30×1800s）；② bar1 收盘回穿最近
        中枢中轴（要求盈利 ≥ 0.5×ATR，防震荡擦边）。硬止损由服务器 SL 兜底。
        v2.0: hold_bars=32, sl_atr_mult=3.0。任何异常只告警不抛出。"""
        try:
            tk = str(position.ticket)
            st = self._exit_state.get(tk)
            if st is None:
                return False
            is_buy = position.order_type in ("OP_BUY", "BUY")
            price = bid if is_buy else ask
            # peak 跟踪（chandelier 预留，纯价格）
            if is_buy:
                if price > st.get("peak", 0):
                    st["peak"] = price
            else:
                if price < st.get("peak", 1e18):
                    st["peak"] = price

            candles = self.candles
            if len(candles) < 3:
                return False
            bar1 = candles[-2]
            close = bar1.close
            entry = st.get("entry", 0)
            if entry <= 0:
                return False
            atr = self.get_indicator("atr")
            if atr is None or atr <= 0:
                atr = st.get("partial_atr") or 0.0

            # ── ① hold_bars 时间离场 ──
            exit_by_time = False
            if st.get("entry_time"):
                try:
                    if time.time() - st["entry_time"] >= self.hold_bars * self.BAR_SECONDS:
                        exit_by_time = True
                except (ValueError, TypeError, OSError):
                    pass

            # ── ② 回穿中枢中轴离场 ──
            exit_by_cross = False
            mid = None
            profit = None
            if self._zs_cache and atr > 0:
                z = self._zs_cache[-1]
                mid = z["mid"]
                profit = (close - entry) if is_buy else (entry - close)
                if profit >= self.exit_cross_atr_min * atr:
                    if (is_buy and close < mid) or (not is_buy and close > mid):
                        exit_by_cross = True

            if exit_by_time or exit_by_cross:
                reason = "hold_bars" if exit_by_time else "mid_cross"
                logger.info(f"[{self.name}] 主动离场 ticket={position.ticket} "
                            f"{'BUY' if is_buy else 'SELL'} reason={reason} "
                            f"entry={entry:.2f} close={close:.2f}")
                self._last_exit_detail = {
                    "exit_type": reason,
                    "close": round(close, 2),
                    "entry": round(entry, 2),
                    "atr": round(float(atr), 2) if atr else None,
                    "hold_bars": self.hold_bars if reason == "hold_bars" else None,
                    "mid": round(float(mid), 2) if mid is not None else None,
                    "profit": round(float(profit), 2) if profit is not None else None,
                    "profit_atr": round(float(profit) / atr, 2)
                    if (profit is not None and atr and atr > 0) else None,
                    "entry_time": st.get("entry_time"),
                }
                self._exit_state.pop(tk, None)
                self._flush_state()
                return True
            return False
        except Exception as e:  # noqa: BLE001 —— 出场异常绝不影响服务器 SL 兜底
            logger.warning(f"[{self.name}] check_ema20_exit 异常 "
                           f"ticket={getattr(position, 'ticket', '?')}: {e}")
            return False

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """分批止盈：bar1 收盘距入场 ≥ partial_atr×ATR → 平 partial_frac 比例
        （每票一次，partial_done 守卫）。v2.0: partial_atr=0.0 → 永不触发。"""
        # v2.0: 分批止盈已关闭（partial_atr=0.0, partial_frac=0.0）
        if self.partial_atr <= 0 or self.partial_frac <= 0:
            return 0.0
        try:
            tk = str(position.ticket)
            st = self._exit_state.get(tk)
            if st is None or st.get("partial_done"):
                return 0.0
            if float(getattr(position, "volume", 0) or 0) < 0.01 * self.partial_min_lots:
                return 0.0
            atr = st.get("partial_atr")
            if atr is None or atr <= 0:
                a = self.get_indicator("atr")
                if a is None or a <= 0:
                    return 0.0
                atr = a
                st["partial_atr"] = a
            candles = self.candles
            if len(candles) < 3:
                return 0.0
            close = candles[-2].close   # 已闭合 bar1，无重绘
            entry = st.get("entry", 0)
            if entry <= 0:
                return 0.0
            is_buy = position.order_type in ("OP_BUY", "BUY")
            dist = self.partial_atr * atr
            reached = (close - entry) >= dist if is_buy else (entry - close) >= dist
            if not reached:
                return 0.0
            st["partial_done"] = True
            self._last_exit_detail = {
                "exit_type": "partial_tp",
                "close": round(close, 2),
                "entry": round(entry, 2),
                "atr": round(float(atr), 2),
                "partial_atr": self.partial_atr,
                "partial_frac": self.partial_frac,
                "distance": round((close - entry) if is_buy else (entry - close), 2),
                "entry_time": st.get("entry_time"),
            }
            self._flush_state()
            logger.info(f"[{self.name}] 分批止盈触发 ticket={position.ticket} "
                        f"frac={self.partial_frac}")
            return self.partial_frac
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[{self.name}] check_partial_exit 异常 "
                           f"ticket={getattr(position, 'ticket', '?')}: {e}")
            return 0.0

    # ═══════════════ 配置热重载 ═══════════════

    def reload_config(self):
        super().reload_config()
        _coord = _RuntimeConfig().get_coordinator_config()
        self.hold_bars = int(_coord.get("zs_hold_bars", self.hold_bars))
        self.atr_margin = float(_coord.get("zs_atr_margin", self.atr_margin))
        self.use_h4_gate = bool(_coord.get("zs_use_h4_gate", self.use_h4_gate))
        self.use_trend_filter = bool(_coord.get("zs_use_trend_filter", self.use_trend_filter))
        self.sl_atr_mult = float(_coord.get("zs_sl_atr_mult", self.sl_atr_mult))
        self.partial_atr = float(_coord.get("zs_partial_atr", self.partial_atr))
        self.partial_frac = float(_coord.get("zs_partial_frac", self.partial_frac))
        logger.info(f"[{self.name}] v2.0 config reloaded: hold={self.hold_bars}, "
                    f"margin={self.atr_margin}, h4_gate={self.use_h4_gate}, "
                    f"trend={self.use_trend_filter}, sl={self.sl_atr_mult}, "
                    f"partial_atr={self.partial_atr}")

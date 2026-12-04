"""
Entry Score PRO v3 — 5因子加权Score + B档优化参数 + full出场体系
========================================================
来源: v2 (20261002_entry_score_pro_v2.py) + B档sweep结果 (tmp/entry_score_sweep_report.md)
v3 变更（对应 B档sweep最优组合，2026-10-02）:
- B3/B4 出场体系补齐：check_ema20_exit 实现 full 模式（保本→回吐止盈→分层trail→硬止损），
  修正 v2 trail 数学缺陷（报告 §1.6 N1：peak∈0.95-1.65ATR 才触发、出场位恒在-0.55+0.15ATR）。
  ① 保本：peak≥0.3A 且 0≤cur≤0.05A → breakeven
  ② 回吐止盈：cur>0 且 peak>0.5A，cur/peak < (1-dd) → profit_drawdown
     dd=0.35(peak>$10) / 0.40(peak≤$10)（runtime profit_drawdown_* 同款语义）
  ③ 分层trail：peak>1.0A → trail收紧至0.8A（修 N1：trail真能锁利润）
  ④ 硬止损：loss>0.8A（B4：SL 0.55→0.8，84%单根波幅≥0.55A 噪声级 → 0.8A 抗噪）
- B1 阈值上调：score_entry 75→80（sweep 全样本 PF 1.09→1.29，近3月 0.78→0.89）
- 出场结构根本性改善：hard_stop主导(49%)→profit_drawdown主导(53%)
  M30 全样本 PF 1.09→1.35 / 近3月 PF 0.78→1.20 / WR 28.8%→68.1%
- M15 同逻辑复刻结构性不可行（全参数域 PF≤0.80），策略定位 M30-native
data源: all指标从 DataFactory TA-Lib read（bar1 口径）
"""

import logging
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v3"
STRATEGY_MAGIC = 661501          # 存量策略 magic 不变（STRATEGY_VERSIONING.md 存量规则）
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 661501, "date": "2026-06-30",
     "desc": "初版：5因子加权评分，bar0 打分（含 repaint 缺陷）、中点极值弱摆动、贴轨 verify"},
    {"version": "v2", "magic": 661501, "date": "2026-10-02",
     "desc": "A档修复（tmp/entry_score_opt_analysis.md）：全部判定改 bar1 修 repaint；摆动改"
             "标准分形 K=2 单侧生效；verify 增加 band 模式与打分方向对齐（bb 缺失放行+一次性告警）；"
             "死代码与失真文档清理；补 score_threshold；_trail_data seen-TTL 自管清理"},
    {"version": "v3", "magic": 661501, "date": "2026-10-02",
     "desc": "B档sweep最优参数（tmp/entry_score_sweep_report.md）：score_entry 75→80；"
             "sl_atr 0.55→0.8；check_ema20_exit 实现 full 出场体系（保本+回吐止盈+分层trail），"
             "修正 v2 trail 数学缺陷 N1。M30 PF 1.09→1.35/WR 28.8%→68.1%。"
             "M15 同逻辑复刻 FAIL（PF≤0.80），策略定位 M30-native"},
]


class EntryScoreProV3Strategy(BaseStrategy):
    """Entry Score PRO v3 — 5因子加权Score（B档优化参数+full出场体系）"""

    name = "entry_score_pro_v3"   # scanner 按名注册，新旧并存时同名旧文件会顶掉新策略
    default_timeframe = "M30"

    # ── 验票参数（v2 不变，classmethod 读取）──
    verify_mode: str = "band"
    verify_tol_mid: float = 0.001
    verify_tol_band: float = 0.005
    _bb_missing_warned: bool = False

    # 引擎记 signals.threshold 用 getattr(strategy,'score_threshold',0)
    score_threshold: int = 80     # B1：75→80

    # ── 摆动检测参数（v2 不变）──
    SWING_K: int = 2
    SWING_LOOKBACK: int = 60

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._trail_data: dict[int, dict] = {}
        self._last_exit_detail: Optional[dict] = None

        # 权重（v2 不变，B 档未调权重）
        self.w_structure = 30
        self.w_proximity = 25
        self.w_momentum = 15
        self.w_volatility = 10
        self.w_trend = 20

        self.score_entry = 80     # B1：75→80（sweep 全样本 PF +20pp）
        self.score_prime = 80     # PRIME 等级标注（= score_entry，仅两档）
        self.score_threshold = 80  # 引擎 signals.threshold（= score_entry）

        # ── 出场参数（B3/B4 sweep 最优）──
        self.sl_atr = 0.8         # B4：0.55→0.8（84%单根波幅≥0.55A 噪声级 → 0.8A 抗噪）
        self.trail_atr = 1.5      # 基础 trail（peak≤1.0A 时用此）
        self.tp_mult = 3.0        # 订单级 TP = 3×SL（固定盈亏比）

        # full 出场体系参数（对应 backtest/entry_score_backtest.py Params）
        # 保本：peak≥0.3A 且 0≤cur≤0.05A → breakeven
        self.be_min_peak_atr = 0.3    # 保本激活的最小峰值（ATR 倍数）
        self.be_max_cur_atr = 0.05    # 保本触发的当前盈利上界（ATR 倍数）
        # 回吐止盈：cur>0 且 peak>0.5A，cur/peak < (1-dd) → profit_drawdown
        self.pdd_pct = 0.4            # 回吐比例（peak≤$10 时）
        self.pdd_min_peak_atr = 0.5   # 回吐止盈激活的最小峰值（ATR 倍数）
        self.pdd_tight_pct = 0.35     # 回吐比例（peak>$10 时收紧）
        self.pdd_tight_peak = 10.0    # 收紧阈值（价格单位 $，MULT=1.0）
        # 分层 trail：peak>1.0A → trail 收紧至 0.8A（修 N1：trail 真能锁利润）
        self.full_trail_atr = 0.8     # peak>1.0A 时的收紧 trail 距离
        self.full_trail_peak_atr = 1.0  # trail 收紧激活的峰值阈值

    # ─────────────── Indicator helpers ───────────────

    def get_adx_data(self) -> Optional[dict]:
        _adx = self.get_indicator("adx")
        _pdi = self.get_indicator("pdi")
        _ndi = self.get_indicator("ndi")
        if _adx is not None:
            return {"adx": _adx, "pdi": _pdi, "ndi": _ndi}
        return None

    @classmethod
    def _last_fractal(cls, values: list[float], k: int, is_high: bool) -> Optional[float]:
        """最近一根已确认分形极值（A2，v2 不变）。"""
        n = len(values)
        for i in range(n - 1 - k, k - 1, -1):
            center = values[i]
            left = values[i - k:i]
            right = values[i + 1:i + k + 1]
            if is_high:
                if all(center >= v for v in left) and all(center >= v for v in right):
                    return center
            else:
                if all(center <= v for v in left) and all(center <= v for v in right):
                    return center
        return None

    def _find_swings(self) -> dict:
        """A2 摆动（v2 不变）：bar1 序列上的标准分形，high/low 单侧独立返回。"""
        highs = self.get_bar1_series("high", self.SWING_LOOKBACK)
        lows = self.get_bar1_series("low", self.SWING_LOOKBACK)
        return {
            "high": self._last_fractal(highs, self.SWING_K, is_high=True),
            "low": self._last_fractal(lows, self.SWING_K, is_high=False),
        }

    # ─────────────── Signal generation（v2 不变，仅 score_entry=80）───────────────

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 60:
            return (None, 0, 0, [], [], {})

        closes = self.get_close_prices()
        bar1 = candles[-2]
        close = closes[-2]
        atr_val = self.get_indicator("atr")
        if atr_val is None:
            return (None, 0, 0, [], [], {})

        # ① 结构(30%)
        ema50 = self.get_indicator("ema_50")
        struct_long = 50
        struct_short = 50
        if ema50 is not None:
            if close > ema50:
                struct_long += 25
            else:
                struct_short += 25
        _adx = self.get_indicator("adx")
        _pdi = self.get_indicator("pdi")
        _ndi = self.get_indicator("ndi")
        adx_data = {"adx": _adx, "pdi": _pdi, "ndi": _ndi} if _adx is not None else None
        if adx_data and adx_data["adx"] > 25:
            if adx_data["pdi"] > adx_data["ndi"]:
                struct_long += 25
            else:
                struct_short += 25

        # ② 临近(25%)
        swing = self._find_swings()
        prox_long = 50
        prox_short = 50
        if swing["low"] is not None:
            dist_to_low = (close - swing["low"]) / atr_val if atr_val > 0 else 99
            if dist_to_low < 1.0:
                prox_long = 80
            elif dist_to_low < 2.0:
                prox_long = 65
        if swing["high"] is not None:
            dist_to_high = (swing["high"] - close) / atr_val if atr_val > 0 else 99
            if dist_to_high < 1.0:
                prox_short = 80
            elif dist_to_high < 2.0:
                prox_short = 65

        # ③ 动量(15%)
        candle_range = bar1.high - bar1.low
        body = abs(bar1.close - bar1.open)
        body_ratio = body / candle_range if candle_range > 0 else 0.5
        mom_long = (50 + body_ratio * 50) if bar1.close > bar1.open else (50 - body_ratio * 50)

        # ④ 波动(10%)
        vol_score = 50
        atr_ratio_30 = self.get_indicator("atr_ratio_30")
        if atr_ratio_30 is not None:
            if 0.8 <= atr_ratio_30 <= 1.3:
                vol_score = 70
            elif atr_ratio_30 > 1.6 or atr_ratio_30 < 0.5:
                vol_score = 30

        # ⑤ 趋势(20%)
        ma14 = self.get_indicator("sma_14") or close
        trend_long = 50
        trend_short = 50
        if close > ma14:
            trend_long += 30
        else:
            trend_short += 30
        rsi_val = self.get_indicator("rsi")
        if rsi_val is not None:
            if rsi_val > 50:
                trend_long += 20
            else:
                trend_short += 20

        # 综合 Score
        total_w = (self.w_structure + self.w_proximity + self.w_momentum
                   + self.w_volatility + self.w_trend)
        score_long = int((
            struct_long * self.w_structure +
            prox_long * self.w_proximity +
            mom_long * self.w_momentum +
            vol_score * self.w_volatility +
            trend_long * self.w_trend
        ) / total_w)
        score_short = int((
            struct_short * self.w_structure +
            prox_short * self.w_proximity +
            (100 - mom_long) * self.w_momentum +
            vol_score * self.w_volatility +
            trend_short * self.w_trend
        ) / total_w)

        long_detail = []
        short_detail = []

        signal = None
        signal_str = "No signal"
        if score_long >= self.score_prime:
            long_detail.append(f"PRIME({score_long})")
        elif score_long >= self.score_entry:
            long_detail.append(f"ENTRY({score_long})")

        if score_short >= self.score_prime:
            short_detail.append(f"PRIME({score_short})")
        elif score_short >= self.score_entry:
            short_detail.append(f"ENTRY({score_short})")

        if score_long >= self.score_entry and score_long > score_short:
            signal = OrderType.BUY
            signal_str = "BUY"
        elif score_short >= self.score_entry and score_short > score_long:
            signal = OrderType.SELL
            signal_str = "SELL"

        detail_parts = []
        if long_detail:
            detail_parts.append("LONG: " + " ".join(long_detail))
        if short_detail:
            detail_parts.append("SHORT: " + " ".join(short_detail))
        logger.info(
            f"[{self.name}] Score: {score_long}/{score_short}  {signal_str}  "
            f"明细: {' | '.join(detail_parts) if detail_parts else '无'}"
        )

        indicator_values = {
            "close": round(close, 2),
            "atr": round(atr_val, 2),
            "rsi": round(rsi_val, 1) if rsi_val is not None else 0,
            "struct": struct_long, "prox": prox_long, "prox_short": prox_short,
            "momentum": round(mom_long, 1),
            "trend": trend_long,
            "swing_high": round(swing["high"], 2) if swing["high"] is not None else None,
            "swing_low": round(swing["low"], 2) if swing["low"] is not None else None,
            "verify_mode": self.verify_mode,
            "score_long": score_long, "score_short": score_short,
        }
        return (signal, score_long, score_short, long_detail, short_detail, indicator_values)

    # ─────────────── 出场（B3 full 模式：保本→回吐止盈→分层trail→硬止损）───────────────

    def get_dynamic_sl_tp(self, direction: OrderType, entry_price: float) -> tuple[float, float]:
        """SL=±0.8ATR（B4），TP=3×SL（固定盈亏比 1:3）。"""
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return (0, 0)
        sl_dist = atr_val * self.sl_atr
        tp_dist = sl_dist * self.tp_mult
        if direction == OrderType.BUY:
            return round(entry_price - sl_dist, 2), round(entry_price + tp_dist, 2)
        else:
            return round(entry_price + sl_dist, 2), round(entry_price - tp_dist, 2)

    def _prune_trail_data(self) -> None:
        """A5/N2：_trail_data 自管清理（v2 不变）。"""
        if not self._trail_data:
            return
        now = time.time()
        stale = [t for t, td in self._trail_data.items()
                 if now - td.get("seen", 0.0) > 900.0]
        for t in stale:
            del self._trail_data[t]
        if len(self._trail_data) > 32:
            for t in sorted(self._trail_data,
                            key=lambda x: self._trail_data[x].get("seen", 0.0))[:len(self._trail_data) - 32]:
                del self._trail_data[t]

    def on_tick(self) -> Optional[str]:
        """主循环入口——先做 trail_data 卫生剪枝。"""
        self._prune_trail_data()
        return super().on_tick()

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """B3 full 出场体系（判定顺序：保本→回吐止盈→分层trail→硬止损）。

        修正 v2 trail 数学缺陷 N1（报告 §1.6）：
        - v2 trail 在 peak-1.5A 触发，需 peak>0.95A 才抢在 SL 前 → trail 永远近保本
        - v3 分层 trail：peak>1.0A → trail 收紧至 0.8A → 真能锁住利润
        - v3 新增保本（peak≥0.3A 回吐到 0~0.05A）+ 回吐止盈（peak>0.5A 回吐 35-40%）

        出场顺序与 backtest/entry_score_backtest.py::check_exit 逐条同构。
        订单级 SL/TP 由服务器触发（mt4_sl/tp），本方法只处理策略级出场。
        """
        ticket = position.ticket
        is_buy = position.order_type in ("OP_BUY", "BUY")
        entry = position.open_price

        if ticket not in self._trail_data:
            self._trail_data[ticket] = {
                "highest": entry if is_buy else 0,
                "lowest": entry if not is_buy else float("inf"),
                "entry": entry,
                "entry_ts": time.time(),
                "seen": time.time(),
            }

        td = self._trail_data[ticket]
        td["seen"] = time.time()
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return False

        # 峰值与当前盈亏（价格单位 $/oz，MULT=1.0 → PnL=价差）
        if is_buy:
            td["highest"] = max(td["highest"], bid)
            peak = td["highest"] - entry       # 最大浮盈
            cur = bid - entry                   # 当前浮盈
        else:
            td["lowest"] = min(td["lowest"], ask)
            peak = entry - td["lowest"]
            cur = entry - ask

        # ① 保本（breakeven）：peak≥0.3A 且 0≤cur≤0.05A → 落袋保本
        #    防止小利单回吐到止损（v2 无保本 = 报告 §1.6 缺陷）
        if peak >= atr_val * self.be_min_peak_atr and 0 <= cur <= atr_val * self.be_max_cur_atr:
            self._last_exit_detail = {
                "exit_type": "breakeven",
                "peak": round(peak, 2), "cur": round(cur, 2),
            }
            del self._trail_data[ticket]
            return True

        # ② 回吐止盈（profit_drawdown）：cur>0 且 peak>0.5A，cur/peak < (1-dd)
        #    dd=0.35(peak>$10 收紧) / 0.40(peak≤$10)
        #    runtime profit_drawdown_* 同款语义（deepreturn :466-470 动态条款）
        if cur > 0 and peak > atr_val * self.pdd_min_peak_atr:
            dd = self.pdd_tight_pct if peak > self.pdd_tight_peak else self.pdd_pct
            if cur / peak < (1 - dd):
                self._last_exit_detail = {
                    "exit_type": "profit_drawdown",
                    "peak": round(peak, 2), "cur": round(cur, 2),
                    "dd_pct": dd,
                }
                del self._trail_data[ticket]
                return True

        # ③ 分层 trail：peak>1.0A → trail 收紧至 0.8A（修 N1：trail 真能锁利润）
        #    peak≤1.0A → 基础 trail 1.5A（v2 原值）
        eff_trail = self.trail_atr
        if peak > atr_val * self.full_trail_peak_atr:
            eff_trail = self.full_trail_atr

        if is_buy:
            drawdown = td["highest"] - bid
            if drawdown > eff_trail * atr_val:
                self._last_exit_detail = {
                    "exit_type": "trail_stop",
                    "drawdown": round(drawdown, 2),
                    "peak": round(peak, 2), "eff_trail": eff_trail,
                }
                del self._trail_data[ticket]
                return True
            # ④ 硬止损（策略，atr=bar1 口径，B4: 0.55→0.8）
            loss = entry - bid
            if loss > self.sl_atr * atr_val:
                self._last_exit_detail = {
                    "exit_type": "hard_stop",
                    "loss": round(loss, 2),
                }
                del self._trail_data[ticket]
                return True
        else:
            rally = ask - td["lowest"]
            if rally > eff_trail * atr_val:
                self._last_exit_detail = {
                    "exit_type": "trail_stop",
                    "rally": round(rally, 2),
                    "peak": round(peak, 2), "eff_trail": eff_trail,
                }
                del self._trail_data[ticket]
                return True
            loss = ask - entry
            if loss > self.sl_atr * atr_val:
                self._last_exit_detail = {
                    "exit_type": "hard_stop",
                    "loss": round(loss, 2),
                }
                del self._trail_data[ticket]
                return True

        self._last_exit_detail = None
        return False

    # ─────────────── 入场验票（v2 不变）───────────────

    @classmethod
    def _verify_entry(cls, signal: dict, tick_price: float, latest: dict,
                      item: dict = None) -> bool:
        """运动员 tick 验票（v2 band 模式不变）。"""
        direction = signal.get("direction", "BUY")
        bb = (latest or {}).get("bb") or signal.get("indicator_values", {}).get("bb") or {}
        if not (bb.get("lower") and bb.get("upper") and bb.get("mid")):
            if not cls._bb_missing_warned:
                cls._bb_missing_warned = True
                logger.warning(
                    f"[{cls.name}] _verify_entry: bb 缺失（latest={type(latest).__name__}），"
                    f"放行入场以保持 v1 兼容 —— 本告警仅打一次")
            return True

        if cls.verify_mode == "strict":
            if direction == "BUY":
                return tick_price <= bb["lower"] * 1.005
            return tick_price >= bb["upper"] * 0.995

        # band 模式（默认）
        if direction == "BUY":
            lo = bb["lower"] * (1.0 + cls.verify_tol_band)
            hi = bb["mid"] * (1.0 + cls.verify_tol_mid)
            return lo <= tick_price <= hi
        lo = bb["mid"] * (1.0 - cls.verify_tol_mid)
        hi = bb["upper"] * (1.0 - cls.verify_tol_band)
        return lo <= tick_price <= hi

"""
Entry Score PRO v2 — 5因子加权Score + A档修复（repaint/摆动/验票/卫生）
========================================================
来源: TradingView No-Repaint Entry Score Multi-Factor Confluence [LunqFX]（v1 引入）
v2 变更（对应 tmp/entry_score_opt_analysis.md A1-A5，2026-10-02）:
- A1 repaint 修正：全部判定改用 bar1 = candles[-2]（结构/趋势比较价、动量实体、摆动窗口），
  本文件无任何 candles[-1]/closes[-1] 判定性引用（探针静态断言守护）。
- A2 摆动重做：标准分形（K=2 左右各 2 根确认，只用已闭合 bar1 及更早 K 线，单侧命中即
  给对应方向 proximity 分）。不依赖 DataFactory fractal_upper/lower —— 该键存在
  （services/data_factory.py:217）但为 EA-only、无 TA-Lib 兜底（:1146），EA 离线/回测恒 None，
  且 EA 分形值依赖右侧未成型 K 线有重绘风险，故本地实现保证实盘/回测同口径。
- A3 死代码/文档清理：删 _prime_bars/ema200/atr_now/rsi_period/atr_period；
  docstring 不再宣称 STRONG/SUSTAINED（仅 ENTRY≥75 / PRIME≥80 两档，SUSTAINED 列入 B 档）；
  TP 注释改为实况 3×SL（v1 :8/:222 误写「下一摆动 points」）。
- A4 verify 对齐：新增 verify_mode="band"（默认，v1 行为保留为 "strict" 供回测 A/B）。
  band：BUY 要求 tick ∈ [lower×1.005, mid×(1+0.001)]（中轨与下轨之间的回调带），
  SELL 镜像 ∈ [mid×(1-0.001), upper×0.995]；bb 缺失放行并一次性 WARNING。
- A5 卫生：score_threshold=75 类属性（引擎 insert_signal 读它，v1 缺失致 signals.threshold 恒 0，
  报告 N3）；_trail_data 用 seen-TTL 自管清理（服务端 SL/TP 出场引擎不回调策略，报告 N2）。
data源: all指标从 DataFactory TA-Lib read（bar1 口径）
"""

import logging
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v2"
STRATEGY_MAGIC = 661501          # 存量策略 magic 不变（STRATEGY_VERSIONING.md 存量规则）
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 661501, "date": "2026-06-30",
     "desc": "初版：5因子加权评分，bar0 打分（含 repaint 缺陷）、中点极值弱摆动、贴轨 verify"},
    {"version": "v2", "magic": 661501, "date": "2026-10-02",
     "desc": "A档修复（tmp/entry_score_opt_analysis.md）：全部判定改 bar1 修 repaint；摆动改"
             "标准分形 K=2 单侧生效；verify 增加 band 模式与打分方向对齐（bb 缺失放行+一次性告警）；"
             "死代码与失真文档清理；补 score_threshold；_trail_data seen-TTL 自管清理"},
]


class EntryScoreProV2Strategy(BaseStrategy):
    """Entry Score PRO v2 — 5因子加权Score（A档修复版）"""

    name = "entry_score_pro_v2"   # 与 v1（entry_score_pro）不同名：scanner 按名注册，
    #                              新旧文件并存时同名旧文件会顶掉新策略（STRATEGY_VERSIONING.md:90/105）
    default_timeframe = "M30"

    # ── 验票参数（classmethod 读取，回测 Params 同值镜像）──
    verify_mode: str = "band"       # "band"=v2默认（与打分方向对齐）/ "strict"=v1原行为（A/B用）
    verify_tol_mid: float = 0.001   # 中轨容差 ±0.1%
    verify_tol_band: float = 0.005  # 带缘容差 ±0.5%（band: lower×1.005 / upper×0.995）
    _bb_missing_warned: bool = False  # bb 缺失告警一次性（A4）

    # 引擎记 signals.threshold 用 getattr(strategy,'score_threshold',0)
    # （engine_standalone/main.py:2546）——类属性兜底 + __init__ 实例同值（报告 N3）
    score_threshold: int = 75

    # ── 摆动检测参数（A2）──
    SWING_K: int = 2            # 标准分形：左右各 K 根确认
    SWING_LOOKBACK: int = 60    # bar1 序列扫描窗口

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._trail_data: dict[int, dict] = {}
        self._last_exit_detail: Optional[dict] = None

        # 权重（与 v1 :38-42 一致，调参属 B 档）
        self.w_structure = 30
        self.w_proximity = 25
        self.w_momentum = 15
        self.w_volatility = 10
        self.w_trend = 20

        self.score_entry = 75     # ENTRY WINDOW（仅两档：75/80，无 STRONG/SUSTAINED，见 A3）
        self.score_prime = 80     # PRIME 等级标注
        # 引擎记 signals.threshold 用 getattr(strategy,'score_threshold',0)
        # （engine_standalone/main.py:2546）——与 score_entry 同值，修复 v1 恒记 0（报告 N3）
        self.score_threshold = 75

        # 出场参数（v2 不改出场，B 档再动）
        self.sl_atr = 0.55    # ±0.55ATR（订单级 SL + 策略硬止损同值）
        self.trail_atr = 1.5  # 峰值回撤 trailing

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
        """最近一根**已确认**分形极值（A2）。

        分形定义（MT4 标准 K=2）：中心值 ≥（高分形）窗口内左右各 k 根；右侧 k 根必须
        存在于已闭合序列内才算确认 —— 序列本身只含 bar1 及更早（get_bar1_series），
        因此 i ≤ len-1-k 天然保证「右侧已闭合」，无重绘。
        从最新可确认位置往回扫，返回最近一根的极值；找不到返回 None（单侧独立生效）。
        """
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
        """A2 摆动重做：bar1 序列上的标准分形，high/low 单侧独立返回。

        取代 v1 的 _find_swing（:65-78，仅检查窗口正中间一根、且要求高低同时命中 ——
        回放全样本命中率 0.0%，25% 权重因子整体失效，见报告 §1.4）。
        """
        highs = self.get_bar1_series("high", self.SWING_LOOKBACK)
        lows = self.get_bar1_series("low", self.SWING_LOOKBACK)
        return {
            "high": self._last_fractal(highs, self.SWING_K, is_high=True),
            "low": self._last_fractal(lows, self.SWING_K, is_high=False),
        }

    # ─────────────── Signal generation ───────────────

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 60:
            return (None, 0, 0, [], [], {})

        closes = self.get_close_prices()
        # ── A1 repaint 修正：判定性价格一律 bar1 = candles[-2] ──
        # 依据：organized_docs/05_规范/CODE_REVIEW_STANDARD.md:85（买卖判定/风控指标只能取
        # 上闭合 K 线；形成中 candles[-1] 仅可用于「价格触达某价位」的触发）、
        # strategies/base.py:106-109。v1 :87/:99/:132-135/:151 用 bar0 即 repaint 根源。
        # 本方法不含任何 candles[-1]/closes[-1] 引用（tmp/_es_probe_score.py 静态断言）。
        bar1 = candles[-2]
        close = closes[-2]
        atr_val = self.get_indicator("atr")   # get_indicator = bar1 口径（base.py:118-122）
        if atr_val is None:
            return (None, 0, 0, [], [], {})

        # ── calc 5因子（每项 0-100，公式与 v1 逐项一致，仅取数改 bar1）──

        # ① 结构(30%): bar1 收盘 vs EMA50 + ADX/DI（v1 :96-112）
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

        # ② 临近(25%): A2 标准分形，单侧命中即给分（不再要求高低同时存在）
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

        # ③ 动量(15%): bar1 实体/range 比（v1 :132-135 用 bar0 = repaint，A1 修正）
        candle_range = bar1.high - bar1.low
        body = abs(bar1.close - bar1.open)
        body_ratio = body / candle_range if candle_range > 0 else 0.5
        mom_long = (50 + body_ratio * 50) if bar1.close > bar1.open else (50 - body_ratio * 50)

        # ④ 波动(10%): atr_ratio_30 由 DataFactory 在已闭合 K 线预算（多空同分，中性因子）
        vol_score = 50  # 数据不足时中性
        atr_ratio_30 = self.get_indicator("atr_ratio_30")
        if atr_ratio_30 is not None:
            if 0.8 <= atr_ratio_30 <= 1.3:
                vol_score = 70
            elif atr_ratio_30 > 1.6 or atr_ratio_30 < 0.5:
                vol_score = 30

        # ⑤ 趋势(20%): bar1 收盘 vs SMA14 + RSI（v1 :147-160）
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

        # ── 综合 Score（加权，与 v1 :163-177 一致）──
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

        # ── 等级判定（仅两档：ENTRY≥75 / PRIME≥80；STRONG/SUSTAINED 未实现，A3）──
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

    # ─────────────── 出场（v2 不改逻辑，复刻 v1 :221-277）───────────────

    def get_dynamic_sl_tp(self, direction: OrderType, entry_price: float) -> tuple[float, float]:
        """SL=±0.55ATR，TP=3×SL（固定盈亏比 1:3）。

        注：v1 :8/:222 注释误写「TP=下一摆动 points」，实现一直是 3×SL（A3 文档修正）。
        """
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return (0, 0)  # ATR 缺失时 return (0,0) 让 engine 走 fallback
        sl_dist = atr_val * self.sl_atr
        tp_dist = sl_dist * 3
        if direction == OrderType.BUY:
            return round(entry_price - sl_dist, 2), round(entry_price + tp_dist, 2)
        else:
            return round(entry_price + sl_dist, 2), round(entry_price - tp_dist, 2)

    def _prune_trail_data(self) -> None:
        """A5/N2：_trail_data 自管清理。

        服务端 SL/TP 触发的平仓引擎不会回调策略（v1 只在本策略出场路径 del，ticket 永久
        驻留 = 泄漏，报告 §1.8 N2）。策略对每个被检查的持仓盖 seen 戳；持仓消失后
        check_ema20_exit 不再被调用 → seen 冻结 → 在 on_tick（每轮扫描必经）按 TTL 剪除。
        """
        if not self._trail_data:
            return
        now = time.time()
        stale = [t for t, td in self._trail_data.items()
                 if now - td.get("seen", 0.0) > 900.0]  # 15min 无出场评估 = 持仓已消失
        for t in stale:
            del self._trail_data[t]
        # 兜底限容（防极端场景无界增长）
        if len(self._trail_data) > 32:
            for t in sorted(self._trail_data,
                            key=lambda x: self._trail_data[x].get("seen", 0.0))[:len(self._trail_data) - 32]:
                del self._trail_data[t]

    def on_tick(self) -> Optional[str]:
        """主循环入口（base.on_tick）——先做 trail_data 卫生剪枝（A5）。"""
        self._prune_trail_data()
        return super().on_tick()

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """移动 trailing 止损（判定顺序与 v1 :234-277 逐条一致：先 trail 后硬止损）。"""
        ticket = position.ticket
        is_buy = position.order_type in ("OP_BUY", "BUY")

        if ticket not in self._trail_data:
            self._trail_data[ticket] = {
                "highest": position.open_price if is_buy else 0,
                "lowest": position.open_price if not is_buy else float("inf"),
                "entry": position.open_price,
                "seen": time.time(),
            }

        td = self._trail_data[ticket]
        td["seen"] = time.time()   # A5：持仓仍活跃的盖戳（供 _prune_trail_data TTL）
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return False

        if is_buy:
            td["highest"] = max(td["highest"], bid)
            drawdown = td["highest"] - bid
            if drawdown > atr_val * self.trail_atr:
                self._last_exit_detail = {"exit_type": "trail_stop", "drawdown": round(drawdown, 2)}
                del self._trail_data[ticket]
                return True
            loss = td["entry"] - bid
            if loss > atr_val * self.sl_atr:
                self._last_exit_detail = {"exit_type": "hard_stop", "loss": round(loss, 2)}
                del self._trail_data[ticket]
                return True
        else:
            td["lowest"] = min(td["lowest"], ask)
            rally = ask - td["lowest"]
            if rally > atr_val * self.trail_atr:
                self._last_exit_detail = {"exit_type": "trail_stop", "rally": round(rally, 2)}
                del self._trail_data[ticket]
                return True
            loss = ask - td["entry"]
            if loss > atr_val * self.sl_atr:
                self._last_exit_detail = {"exit_type": "hard_stop", "loss": round(loss, 2)}
                del self._trail_data[ticket]
                return True

        self._last_exit_detail = None
        return False

    # ─────────────── 入场验票（A4）───────────────

    @classmethod
    def _verify_entry(cls, signal: dict, tick_price: float, latest: dict,
                      item: dict = None) -> bool:
        """运动员 tick 验票（athlete.py:80-84 以 cls 方式调用，支持 3/4 参）。

        verify_mode="band"（v2 默认，A4 方案a）——与打分方向对齐的「回调带」准入：
          BUY : lower×(1+0.005) ≤ tick ≤ mid×(1+0.001)   （中轨~下轨之间，深跌破带拒绝）
          SELL: mid×(1-0.001) ≤ tick ≤ upper×(1-0.005)    （镜像）
          容差语义：±0.5% 带缘（复用 v1 的 1.005 系数）+ ±0.1% 中轨。
        verify_mode="strict" —— v1 原行为（20260630_entry_score_pro_v1.py:279-290）：
          BUY : tick ≤ lower×1.005；SELL: tick ≥ upper×0.995。保留供回测 A/B 对比。
        bb 缺失：放行 + 一次性 WARNING（v1 :283 静默放行 = 门槛不确定性，报告 N4）。
        """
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

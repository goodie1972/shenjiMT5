"""
SanQing EA v13 — H1 实盘策略升级版（新6分制 + OR门禁 + 半仓出场默认开）
============================================================
- EMA9/21 趋势 + ATR14（保留原出场体系）
- v13 入场：新 6 分制打分（趋势±2 + 触EMA9±2 + 大实体分阴阳±1 + SteepMA±1）
  阈值：ADX>25 → ≥3（强趋势），否则 ≥4（震荡）；双边过线同分不开、不同分取高分侧
  门禁 OR（从打分中移出的放量/吞没降级为过滤项）：量 > 0.8×20均量 或
  吞没原条件（实体≥1.5×中位 且 ≥1.5×前根 且 占幅≥0.5），通过率 66.5%（目标≥60%）
- 运动员等回抽 EMA9 Entry（引擎 _verify_entry，不变）
- 出场五件套保留（订单SL/TP→追踪→TP钩→利润回撤→DI反转）+ 同向冷却 60min + 归因
- v13 半仓出场（选项 i，默认开）：pdd/pdd_forced 首触平 50%，余仓按原五件套续跑；
  partial 后 pdd 分支冷却 3600s（与回测「次根 H1 bar 再判 pdd」粒度对齐）
data源: all指标从 DataFactory TA-Lib read
"""
import logging
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v13"
STRATEGY_MAGIC = 880108
STRATEGY_LEGACY_MAGICS: list[int] = [880102, 880103, 880104, 880105, 880106]
STRATEGY_CHANGELOG = [
    {"version": "v13", "magic": 880108, "date": "2026-09-29",
     "desc": "新6分制入场（趋势±2/触EMA9±2/大实体分阴阳±1/SteepMA±1=满分6，"
             "阈值 ADX>25→≥3 否则≥4，双边过线同分不开、不同分取高分侧，"
             "修 v12 BUY-first 平局错向——v12 实盘 3/3 硬止损均为该病）+ "
             "放量/吞没降级为 OR 门禁（量>0.8×20均量 或 吞没原条件1.5/1.5/0.5，"
             "扫描通过 66.5%≥60% 目标）+ 半仓出场默认开（选项 i：pdd/pdd_forced "
             "首触平 50%，余仓续跑，partial 后 pdd 冷却 3600s 对齐回测次根 bar "
             "再判粒度）。依据 backtest/sanqing_v13_bt.py（H1 四变体+M30 跨周期，"
             "回归锚 v11窗口 158笔+1749.2/PF3.01 PASS）：V13 全样本 H1 +7696/"
             "PF2.12/回撤2.92% vs 基线 +5161/PF1.83/回撤4.56%，Δ+2535；"
             "M30 跨周期四窗 Δ 全正（+1113/+165/+614/+43）同向通过"},
    {"version": "v12", "magic": 880108, "date": "2026-09-27",
     "desc": "EA口径回测定稿（backtest/sanqing_h1_backtest.py，H1 EA序列3017根100%覆盖，"
             "v11窗口对齐 158笔+1749 vs 实盘498笔+1711）：硬止损1.2→1.5×ATR（全样本+236/"
             "v11窗口+106，pf1.67→1.84/2.44→3.01）；新增同向开仓冷却60s*60（max=开仓与钩子"
             "出场取晚者，拦同bar出场即再入循环）；出场五分支补写_last_exit_detail"
             "（修95.6%出场归因缺失，引擎main.py:2129读取）；顺带修正STRATEGY_VERSION"
             "停在v9_upgraded但changelog已有v11的纪律违规"},
    {"version": "v11_dynamic_dd", "magic": 880108, "date": "2026-08-11",
     "desc": "趋势保护下强制止盈改为动态阈值：盈利>10时回撤35%止盈（原50%），保护大盈利；≤10保持50%；不满足趋势保护时保持原逻辑不变"},
    {"version": "v10_optimized", "magic": 880108, "date": "2026-08-08",
     "desc": "optimize版: Scorethreshold3→5, ADXthreshold20→25, 硬止损1.5→1.2ATR"},
    {"version": "v9_upgraded", "magic": 880108, "date": "2026-07-21",
     "desc": "ADX自适应出场: 强趋-trend放宽trailing/take profit让profit跑, 震荡收紧, 新增trailing止损"},
]


class SanQingH1Upgraded(BaseStrategy):
    """SanQing v13 — 新6分制+OR门禁入场 + ADX自适应出场 + 半仓默认开"""

    name = "sanqing_h1_upgraded"
    legacy_magics = STRATEGY_LEGACY_MAGICS
    default_timeframe = "H1"

    # ── v13 门禁（OR 二选一过即放行；backtest/sanqing_gate_scan.py 扫描定稿）──
    GATE_VOL_MULT = 0.8                       # 量 > 0.8×20均量
    GATE_ENGULF = (1.5, 1.5, 0.5)             # 吞没原条件（实体三元组）

    # ── v13 半仓出场（选项 i，默认开）──
    PARTIAL_ENABLED = True                    # 半仓总开关（默认开）
    PARTIAL_FRAC = 0.5                        # 首触平 50%
    PARTIAL_PDD_COOLDOWN = 3600               # partial 后 pdd 分支冷却（秒，对齐回测次根 H1 bar）

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._trail_data: dict[int, dict] = {}
        self._partial: dict[int, dict] = {}    # v13 半仓状态 {ticket: {done, ts}}
        self._last_exit_detail: Optional[dict] = None

        # v13 新6分制阈值：强趋势(ADX>25) ≥3 / 震荡 ≥4（大于等于语义）
        self.score_threshold = 4               # 震荡线
        self.score_threshold_trend = 3         # 强趋势线
        self.adx_threshold = 25

        # Exit params
        # profit_drawdown_pct 继承自 BaseStrategy（default 0.25）
        # DI 方向保护：profit_drawdown 方向一致时不exec
        self._drawdown_min_hold = 1800  # profitdrawdownminPositions：30 min（H1 strategy，给趋-trend发展时间）
        # ADX 自适应出场param
        self.p_trail_chop = 1.5         # 震荡: 窄trailing
        self.p_trail_normal = 2.5       #  等: 正常trailing
        self.p_trail_trend = 3.5        # 强趋-trend: 宽trailing让profit跑
        self.p_profit_chop = 2.5        # 震荡: 小目标落袋
        self.p_profit_normal = 4.0      #  等: 正常take profit
        self.p_profit_trend = 6.0       # 强趋-trend: 大目标让profit跑
        self.p_hard_atr = 1.5           # 硬止损: 1.5 ATR（v12: 1.2→1.5，EA口径回测双窗口正向）

        # v12 同向开仓冷却：距最近一次（开仓 / 钩子出场）取晚者 < 60min 拒绝新信号
        # （回测 D1m 语义：拦"同bar出场即再入"循环；order_sl/tp 出场由开仓时间兜底）
        self.p_cooldown_sec = 3600
        self._last_entry_ts: dict[str, float] = {"BUY": 0.0, "SELL": 0.0}
        self._last_exit_ts: dict[str, float] = {"BUY": 0.0, "SELL": 0.0}

        # EMA 交叉检测：record上一次 值（来自 DataFactory）
        self._prev_ema9: float = 0.0
        self._prev_ema21: float = 0.0

    def get_adx_data(self) -> Optional[dict]:
        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        if adx is None:
            return None
        return {"adx": adx, "pdi": pdi, "ndi": ndi}

    def refresh_data(self, count: int = 300):
        super().refresh_data(count)

    # ─────────────── 指标 ───────────────

    # ─────────────── K线data提取 ───────────────

    def _get_opens(self) -> list[float]:
        return [c.open for c in self.candles]

    def _get_highs(self) -> list[float]:
        return [c.high for c in self.candles]

    def _get_lows(self) -> list[float]:
        return [c.low for c in self.candles]

    def _get_volumes(self) -> list[float]:
        return [c.volume for c in self.candles]

    # ─────────────── Signal generation（v13 新6分制 + OR门禁） ───────────────

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 60:
            return None

        closes = self.get_close_prices()
        highs = self._get_highs()
        lows = self._get_lows()
        opens_ = self._get_opens()
        volumes = self._get_volumes()

        close = closes[-1]
        high = highs[-1]
        low = lows[-1]
        volume = volumes[-1] if len(volumes) > 0 else 0

        # EMA9/21（all从 DataFactory read）
        ema9 = self.get_indicator("ema_9")
        ema21 = self.get_indicator("ema_21")
        if ema9 is None or ema21 is None:
            return None
        ema9_p = self._prev_ema9
        ema21_p = self._prev_ema21
        self._prev_ema9 = ema9
        self._prev_ema21 = ema21

        uptrend = ema9 > ema21
        downtrend = ema9 < ema21
        cross_up = ema9_p > 0 and ema21_p > 0 and ema9_p <= ema21_p and ema9 > ema21
        cross_dn = ema9_p > 0 and ema21_p > 0 and ema9_p >= ema21_p and ema9 < ema21

        # ATR/ADX
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return None
        adx = self.get_indicator("adx")
        # v13 双档阈值：ADX>25 强趋势 ≥3，否则震荡 ≥4（"大于等于"语义）
        effective_threshold = (self.score_threshold_trend
                               if (adx is not None and adx > self.adx_threshold)
                               else self.score_threshold)

        # K线实体
        body = abs(close - opens_[-1])
        candle_range = high - low

        # ── v13 新6分制打分（满分 6；放量/吞没已移出打分 → 下方门禁）──
        # BUY: 趋势2 + 触EMA9 2 + 阳线1 + SteepUP1
        buy_score = 0
        if uptrend:
            buy_score += 2
        elif cross_up:
            buy_score += 1
        if low <= ema9 * 1.002 and close > ema9:      # 触线（多头侧）
            buy_score += 2
        if close > opens_[-1]:                        # 大实体分阴阳：阳线只加多头
            buy_score += 1
        # SELL: 趋势2 + 触EMA9 2 + 阴线1 + SteepDN1
        sell_score = 0
        if downtrend:
            sell_score += 2
        elif cross_dn:
            sell_score += 1
        if high >= ema9 * 0.998 and close < ema9:     # 触线（空头侧）
            sell_score += 2
        if close < opens_[-1]:                        # 阴线只加空头
            sell_score += 1

        adx_str = f" ADX={adx:.1f}" if adx else ""

        # ── SteepMA 趋-trendfilter ──
        steep_dir = self._steep_ma_direction(period=14, lookback=5)
        if steep_dir == "UP":
            buy_score += 1
        elif steep_dir == "DOWN":
            sell_score += 1
        if steep_dir != "NEUTRAL":
            logger.info(f"[{self.name}] SteepMA: {steep_dir}")

        logger.info(
            f"[{self.name}] Score6: BUY={buy_score} SELL={sell_score} "
            f"Price={close:.2f} EMA9={ema9:.2f} EMA21={ema21:.2f} ATR={atr_val:.2f}"
            f"{adx_str} threshold={effective_threshold}"
        )

        # 因子明细
        long_factors = []
        if uptrend: long_factors.append("EMA-UP")
        elif cross_up: long_factors.append("EMA-CROSS-UP")
        if low <= ema9 * 1.002 and close > ema9: long_factors.append("TOUCH-EMA9")
        if close > opens_[-1]: long_factors.append("BODY-UP")
        if steep_dir == "UP": long_factors.append("STEEP-UP")

        short_factors = []
        if downtrend: short_factors.append("EMA-DN")
        elif cross_dn: short_factors.append("EMA-CROSS-DN")
        if high >= ema9 * 0.998 and close < ema9: short_factors.append("TOUCH-EMA9")
        if close < opens_[-1]: short_factors.append("BODY-DN")
        if steep_dir == "DOWN": short_factors.append("STEEP-DN")

        # positionGate（高位/低位拦截，含 EMA21 偏离确认；与原版一致）
        lookback = min(60, len(candles))
        recent_high = max(c.high for c in candles[-lookback:])
        recent_low = min(c.low for c in candles[-lookback:])
        price_position = (close - recent_low) / (recent_high - recent_low) if recent_high > recent_low else 0.5
        _dev = (close - ema21) / atr_val if atr_val > 0 else 0  # 偏离 EMA21 倍数

        # 高位拦截：禁 BUY 追高，但允许 SELL
        if price_position > 0.82 and _dev > 2.5:
            long_factors.append("TOP-GATE")
            logger.info(f"[{self.name}] positionGate: top {price_position:.1%} dev={_dev:.1f}×ATR，blockBUY")
            buy_score = 0
        # 低位拦截：禁 SELL 抄底，但允许 BUY
        elif price_position < 0.18 and _dev < -2.5:
            short_factors.append("BOTTOM-GATE")
            logger.info(f"[{self.name}] positionGate: bottom {price_position:.1%} dev={_dev:.1f}×ATR，blockSELL")
            sell_score = 0

        # ── v13 择向：双边过线同分不开、不同分取高分侧（修 v12 BUY-first 平局错向）──
        buy_pass = buy_score >= effective_threshold
        sell_pass = sell_score >= effective_threshold
        signal = None
        if buy_pass and sell_pass:
            if buy_score == sell_score:
                logger.info(
                    f"[{self.name}] TIE skip: BUY={buy_score} SELL={sell_score} "
                    f"双边过线同分不开")
                return None
            signal = OrderType.BUY if buy_score > sell_score else OrderType.SELL
        elif buy_pass:
            signal = OrderType.BUY
        elif sell_pass:
            signal = OrderType.SELL

        # ── v13 门禁 OR（放量/吞没从打分移出后的过滤项；不过不开仓）──
        gate_val = {"vol_ratio": 0.0, "med_ratio": 0.0,
                    "pmax_ratio": 0.0, "range_ratio": 0.0}
        if signal is not None:
            n = len(closes)
            recent_bodies = [abs(closes[j] - opens_[j]) for j in range(max(0, n - 21), n)]
            body_median = sorted(recent_bodies)[len(recent_bodies) // 2] if recent_bodies else 1
            prev_bodies = [abs(closes[j] - opens_[j]) for j in range(max(0, n - 6), n - 1)]
            prev_body_max = max(prev_bodies) if prev_bodies else 1
            avg_vol = sum(volumes[max(0, n - 21):n]) / min(20, n) if n >= 5 else 0
            vol_ratio = (volume / avg_vol) if avg_vol > 0 else 0.0
            med_ratio = (body / body_median) if body_median > 0 else 0.0
            pmax_ratio = (body / prev_body_max) if prev_body_max > 0 else 0.0
            range_ratio = (body / candle_range) if candle_range > 0 else 0.0
            gate_val = {"vol_ratio": round(vol_ratio, 3), "med_ratio": round(med_ratio, 3),
                        "pmax_ratio": round(pmax_ratio, 3), "range_ratio": round(range_ratio, 3)}
            a, b, c_ = self.GATE_ENGULF
            vol_ok = avg_vol > 0 and volume > avg_vol * self.GATE_VOL_MULT
            eng_ok = (med_ratio >= a and pmax_ratio >= b and range_ratio >= c_)
            if not (vol_ok or eng_ok):
                _side = "BUY" if signal == OrderType.BUY else "SELL"
                logger.info(
                    f"[{self.name}] gate reject {_side}: vol_ok={vol_ok}({vol_ratio:.2f}×) "
                    f"eng_ok={eng_ok}({med_ratio:.2f}/{pmax_ratio:.2f}/{range_ratio:.2f})")
                return None

        iv = {
            "close": round(close, 2), "ema9": round(ema9, 2), "ema21": round(ema21, 2),
            "atr": round(atr_val, 2),
            "volume_ratio": gate_val["vol_ratio"],
            "body_median_ratio": gate_val["med_ratio"],
            "price_position": round(price_position, 3),
            "adx": round(adx, 1) if adx else 0,
            "pdi": self.get_indicator("pdi") or 0,
            "ndi": self.get_indicator("ndi") or 0,
            "score_buy": buy_score, "score_sell": sell_score,
            "threshold": effective_threshold,
            "pmax_ratio": gate_val["pmax_ratio"], "range_ratio": gate_val["range_ratio"],
        }

        # v12 同向开仓冷却（max = 开仓与钩子出场取晚者；门禁拒后不进冷却）
        if signal is not None:
            _side = "BUY" if signal == OrderType.BUY else "SELL"
            _now = time.time()
            _last = max(self._last_entry_ts[_side], self._last_exit_ts[_side])
            if _last > 0 and _now - _last < self.p_cooldown_sec:
                logger.info(
                    f"[{self.name}] cooldown skip {_side}: "
                    f"{self.p_cooldown_sec - int(_now - _last)}s left")
                return None
            self._last_entry_ts[_side] = _now

        return (signal, buy_score, sell_score, long_factors, short_factors, iv)

    # ─────────────── SL/TP ───────────────

    def _get_adx_multipliers(self) -> tuple[float, float]:
        """ADX 自适应：return (trail_atr, profit_atr)"""
        adx = self.get_indicator("adx")
        if adx is None or adx <= 25:
            return self.p_trail_chop, self.p_profit_chop
        if adx > 35:
            return self.p_trail_trend, self.p_profit_trend
        return self.p_trail_normal, self.p_profit_normal

    def get_dynamic_sl_tp(self, direction: OrderType, entry_price: float) -> tuple[float, float]:
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return round(entry_price * 0.995, 2), round(entry_price * 100, 2)

        is_buy = direction == OrderType.BUY
        sl_mult = self.p_hard_atr
        sl_dist = atr_val * sl_mult
        _, tp_mult = self._get_adx_multipliers()
        tp_dist = atr_val * tp_mult
        if is_buy:
            return round(entry_price - sl_dist, 2), round(entry_price + tp_dist, 2)
        else:
            tp = round(entry_price - tp_dist, 2)
            if tp <= 0:
                tp = 0
            return round(entry_price + sl_dist, 2), tp

    # ─────────────── 出场 ───────────────

    def _get_trail_data(self, position, is_buy: bool) -> dict:
        """确保该 ticket 的出场跟踪状态存在（check_partial_exit / check_ema20_exit 共用）。"""
        ticket = position.ticket
        if ticket not in self._trail_data:
            self._trail_data[ticket] = {
                "entry": position.open_price,
                "highest": position.open_price if is_buy else 0,
                "lowest": position.open_price if not is_buy else float("inf"),
                "peak_profit": 0.0,
                "entry_ts": time.time(),
            }
        return self._trail_data[ticket]

    def _drop_ticket(self, ticket) -> None:
        """整仓出场后清理出场跟踪与半仓状态（防票号复用误判/内存泄漏）。"""
        self._trail_data.pop(ticket, None)
        self._partial.pop(ticket, None)

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """v13 半仓出场（选项 i，默认开）：pdd/pdd_forced 条件首触平 50%。

        判定条件与 check_ema20_exit 分支(4) 逐字同构（盈利>0 → 峰值>0.5×ATR →
        持有≥30min → 回撤>25%；趋势保护 DI 同向且 ADX>20 时须达动态强制线）——
        保证「半仓触发条件」与「余仓整仓出场条件」同源，不出现半仓触发但整仓
        永不触发（或反之）的错位。每笔仅一次（_partial[ticket].done 守卫）；
        引擎按手数执行（0.02→0.01），记账 ticket+p1 / partial_tp|partial_sl，
        不触碰入场时间/持仓计数/信号状态；部分平仓不进同向冷却。
        """
        if not self.PARTIAL_ENABLED:
            return 0.0
        ticket = position.ticket
        is_buy = position.order_type in ("OP_BUY", "BUY")
        st = self._partial.setdefault(ticket, {"done": False, "ts": 0.0})
        if st.get("done"):
            return 0.0

        # 确保指标缓存 update（与 check_ema20_exit 同序）
        self.refresh_data()
        td = self._get_trail_data(position, is_buy)
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return 0.0
        if not self.profit_drawdown_enabled:
            return 0.0

        # 峰值/极值跟踪（幂等 max/min，与 check_ema20_exit 同逻辑；
        # frac>0 时引擎 continue 不再调 check_ema20_exit，此处补上本 tick 更新）
        if is_buy:
            td["highest"] = max(td["highest"], bid)
        else:
            td["lowest"] = min(td["lowest"], ask)
        pnl_pts = (bid - td["entry"]) if is_buy else (td["entry"] - ask)
        if pnl_pts > 0:
            td["peak_profit"] = max(td["peak_profit"], pnl_pts)

        # ── pdd 类出场条件（与 check_ema20_exit 分支(4) 同构）──
        if pnl_pts <= 0:
            return 0.0
        if td["peak_profit"] <= atr_val * self.profit_drawdown_min_peak_atr:
            return 0.0
        if time.time() - td.get("entry_ts", 0) < self._drawdown_min_hold:
            return 0.0
        ratio = pnl_pts / td["peak_profit"] if td["peak_profit"] > 0 else 1.0
        if ratio >= (1 - self.profit_drawdown_pct):
            return 0.0
        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        di_aligned = ((is_buy and pdi is not None and ndi is not None and pdi > ndi)
                      or (not is_buy and pdi is not None and ndi is not None and ndi > pdi))
        if di_aligned and adx is not None and adx > 20:
            # 趋势保护：未达动态强制线 → 不出场也不半仓（与整仓分支一致）
            forced_ratio = 0.50 if td["peak_profit"] <= 10 else 0.35
            if ratio >= forced_ratio:
                return 0.0

        st["done"] = True
        st["ts"] = time.time()
        side = "BUY" if is_buy else "SELL"
        logger.info(
            f"[{self.name}] {side} PARTIAL 50% ticket={ticket} p=${pnl_pts:.2f} "
            f"peak=${td['peak_profit']:.2f} ratio={ratio:.2f}")
        return self.PARTIAL_FRAC

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """v9 ADX自适应出场（v13：加半仓状态共享与 partial 后 pdd 冷却）"""
        ticket = position.ticket
        is_buy = position.order_type in ("OP_BUY", "BUY")

        # 确保指标缓存update（_run_exits 在 _run_strategy 之前调用）
        self.refresh_data()

        td = self._get_trail_data(position, is_buy)
        atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            return False

        trail_mult, tp_mult = self._get_adx_multipliers()
        pnl_pts = (bid - td["entry"]) if is_buy else (td["entry"] - ask)
        loss_pts = (td["entry"] - bid) if is_buy else (ask - td["entry"])

        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        di_aligned = (is_buy and pdi is not None and ndi is not None and pdi > ndi) or (not is_buy and pdi is not None and ndi is not None and ndi > pdi)

        if is_buy:
            td["highest"] = max(td["highest"], bid)
        else:
            td["lowest"] = min(td["lowest"], ask)
        if pnl_pts > 0:
            td["peak_profit"] = max(td["peak_profit"], pnl_pts)

        side = "BUY" if is_buy else "SELL"

        # (1) Trail stop
        if is_buy:
            d = td["highest"] - bid
            if d > atr_val * trail_mult:
                logger.info(f"[{self.name}] {side} TrailStop ticket={ticket} dd={d:.2f} m={trail_mult:.1f}")
                self._last_exit_detail = {"exit_type": "trail_stop",
                                          "drawdown": round(d, 2),
                                          "atr": round(atr_val, 2),
                                          "mult": trail_mult}
                self._last_exit_ts[side] = time.time()
                self._drop_ticket(ticket)
                return True
        else:
            r = ask - td["lowest"]
            if r > atr_val * trail_mult:
                logger.info(f"[{self.name}] {side} TrailStop ticket={ticket} rally={r:.2f} m={trail_mult:.1f}")
                self._last_exit_detail = {"exit_type": "trail_stop",
                                          "rally": round(r, 2),
                                          "atr": round(atr_val, 2),
                                          "mult": trail_mult}
                self._last_exit_ts[side] = time.time()
                self._drop_ticket(ticket)
                return True

        # (2) Take profit
        if pnl_pts > atr_val * tp_mult:
            logger.info(f"[{self.name}] {side} TP ticket={ticket} p=${pnl_pts:.2f} m={tp_mult:.1f}")
            self._last_exit_detail = {"exit_type": "take_profit",
                                      "profit": round(pnl_pts, 2),
                                      "atr": round(atr_val, 2), "mult": tp_mult}
            self._last_exit_ts[side] = time.time()
            self._drop_ticket(ticket)
            return True

        # (3) Hard stop
        if loss_pts > atr_val * self.p_hard_atr:
            logger.info(f"[{self.name}] {side} HardStop ticket={ticket} loss={loss_pts:.2f}")
            self._last_exit_detail = {"exit_type": "hard_stop",
                                      "loss": round(loss_pts, 2),
                                      "atr": round(atr_val, 2)}
            self._last_exit_ts[side] = time.time()
            self._drop_ticket(ticket)
            return True

        # (4) Drawdown protection
        _pst = self._partial.get(ticket)
        if _pst and _pst.get("done") and (
                time.time() - _pst.get("ts", 0) < self.PARTIAL_PDD_COOLDOWN):
            # v13 半仓后 pdd 冷却：余仓至少活过 1 根 H1 bar 再重新评估 pdd
            # （对齐回测语义——回测 partial 消费当根 exit_type，次根 bar 才再判 pdd；
            #  实盘 tick 级若不冷却，下个 tick pdd 条件必然仍成立 → 余仓立即全平，
            #  半仓退化为两笔连续平仓，回测半仓增益将完全拿不到）
            logger.debug(f"[{self.name}] {side} pdd cooldown after partial ticket={ticket}")
        elif pnl_pts > 0 and self.profit_drawdown_enabled and td["peak_profit"] > atr_val * self.profit_drawdown_min_peak_atr:
            ratio = pnl_pts / td["peak_profit"]
            peak = td["peak_profit"]
            # 动态强制止盈阈值（仅趋势保护 di_aligned 时使用）：
            # 盈利≤10 → 回撤50%强制；盈利>10 → 回撤35%强制（保护大盈利，与代码一致）
            forced_ratio = 0.50 if peak <= 10 else 0.35
            if ratio < (1 - self.profit_drawdown_pct):
                if time.time() - td.get("entry_ts", 0) < self._drawdown_min_hold:
                    logger.info(f"[{self.name}] {side} dd skip: hold < {self._drawdown_min_hold//60}min")
                elif di_aligned and adx is not None and adx > 20:
                    # 趋势保护满足：让利润跑，仅回撤超过动态阈值时才强制止盈
                    if ratio < forced_ratio:
                        logger.info(f"[{self.name}] {side} forced ProfitStop(dd>{1-forced_ratio:.0%}) t={ticket} p=${pnl_pts:.2f} peak=${td['peak_profit']:.2f}")
                        self._last_exit_detail = {"exit_type": "profit_drawdown_forced",
                                                  "peak_profit": round(td["peak_profit"], 2),
                                                  "current_profit": round(pnl_pts, 2),
                                                  "atr": round(atr_val, 2),
                                                  "forced_ratio": forced_ratio}
                        self._last_exit_ts[side] = time.time()
                        self._drop_ticket(ticket)
                        return True
                    logger.info(f"[{self.name}] {side} dd skip: DI aligned ADX={adx:.1f}")
                else:
                    logger.info(f"[{self.name}] {side} ProfitStop t={ticket} p=${pnl_pts:.2f} peak=${td['peak_profit']:.2f}")
                    self._last_exit_detail = {"exit_type": "profit_drawdown",
                                              "peak_profit": round(td["peak_profit"], 2),
                                              "current_profit": round(pnl_pts, 2),
                                              "atr": round(atr_val, 2),
                                              "pdd": self.profit_drawdown_pct}
                    self._last_exit_ts[side] = time.time()
                    self._drop_ticket(ticket)
                    return True

        # (5) DI flip — 加1 candlesK线confirm缓冲，防止频繁翻转
        if pdi is not None and ndi is not None and time.time() - td.get("entry_ts", 0) > 300:
            di_flip_detected = (is_buy and ndi > pdi) or (not is_buy and pdi > ndi)
            if di_flip_detected:
                # check是否在上一tick检测到DI flip（使用currentcandle计数）
                current_candle = len(self.candles)
                last_flip_candle = td.get("_di_flip_candle", 0)
                if last_flip_candle == 0:
                    #  一次检测到DI flip，recordcandle编号，waitconfirm
                    td["_di_flip_candle"] = current_candle
                    logger.info(f"[{self.name}] {side} DI flip pending confirm ticket={ticket} candle={current_candle}")
                elif current_candle > last_flip_candle:
                    # 下一 candlesK线confirm，真正出场
                    logger.info(f"[{self.name}] {side} DI flip confirm exit ticket={ticket}")
                    self._last_exit_detail = {"exit_type": "di_flip",
                                              "pdi": pdi, "ndi": ndi,
                                              "atr": round(atr_val, 2)}
                    self._last_exit_ts[side] = time.time()
                    self._drop_ticket(ticket)
                    return True
                # 同一 candlesK线内，继续wait

        return False

    # ─────────────── 运动员验票（回抽 EMA9） ───────────────

    @staticmethod
    def _verify_entry(signal: dict, tick_price: float, latest: dict, item: dict = None) -> bool:
        """
        v8 验票：等回抽 EMA9 再Entry。
        SELL: 价格远低于 EMA9 → 等rebound到 ≥ EMA9×0.998
        BUY:  价格远高于 EMA9 → 等回抽到 ≤ EMA9×1.002
        """
        direction = signal.get("direction", "BUY")
        ema9 = latest.get("ema_9") or signal.get("indicator_values", {}).get("ema9", 0)
        if ema9 <= 0:
            return True  # 无 EMA9 data就直接放行（保底）

        # update极端值跟踪（跨 tick）
        vs = item.setdefault("verify_state", {}) if item else {}
        if "tick_extreme" not in vs:
            vs["tick_extreme"] = tick_price
        if direction == "SELL":
            vs["tick_extreme"] = max(vs["tick_extreme"], tick_price)
            # 如果价格经远低于 EMA9，等rebound
            if tick_price < ema9 * 0.998:
                # 还没rebound到 EMA9，继续等
                return False
        else:  # BUY
            vs["tick_extreme"] = min(vs["tick_extreme"], tick_price)
            # 如果价格经远高于 EMA9，等回抽
            if tick_price > ema9 * 1.002:
                return False

        logger.debug(f"[verify_v8] {direction} ENTER: price={tick_price:.2f} ema9={ema9:.2f}")
        return True

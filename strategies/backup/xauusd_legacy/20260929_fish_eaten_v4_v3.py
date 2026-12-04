"""
fish_eaten v4 — M30 趋势衰竭反手 + H4 大势锚 + P0 部分出场
==========================================================
在 v3.1（衰竭打分入场 + 吃鱼出场）基础上，依据 tmp/fisheaten_v4_backtest.md
完整回测结论做两处结构性升级：

【入场】+ H4 大势锚（顺大势逆小势）
  只在反手方向与 H4 大势同向时放行：EMA20(close vs EMA20) 或 ±DI 任一判多即视为
  多头大势。判别研究（fish_eaten_regime_study.py）证明 M30 级衰竭特征对
  「V型反转 vs 单边延续」无区分力，唯一有效判别器是 H4 大势锚：
  ema20_di 锚全历史 +0.58ATR/笔、三年全正；2026 年把现行 v3.1 的 -934 翻成 +687。
  代价：9-02 式 V 底英雄单会被过滤放走（急跌时全锚翻空）——这是已接受的交换。

【出场】P0 部分出场（复用引擎通用钩子 check_partial_exit）
  1. 吃鱼条件（armed + 任一离开 + 收回轨内）第一次触发 → 平 50%
     （引擎 _execute_partial_close 按手数平仓，实时走 F072 / 纸面 PaperBridge v2）；
  2. 剩余 50% 继续按原吃鱼逻辑管理（条件再次满足时兜底出场——回测中剩余仓的主要
     出场方式，v3.1 整仓 51 笔 → 分批后 72 笔 +196 vs +93 的增量来源）；
  3. 追加 MFE 回撤锁利：从入场后最大浮盈回撤 30% 且 MFE ≥ 1.0×ATR(入场冻结) 时
     平掉剩余仓（吃鱼条件优先，锁利兜底）。
  手数 < 2×0.01 时不拆分（PARTIAL_MIN_LOTS），退回 v3.1 整仓行为。

【纪律】
  - 确认性判定一律用已闭合 bar1（candles[-2]）；H4 锚只用【已闭合】H4 bar
    （open+4h <= bar1 time），无未来函数。
  - H4 EMA20 / ±DI 用纯 Python 实现（Wilder 平滑），已对 talib 数值校验
    （EMA 零误差、±DI 方向一致率 100%，见 tmp/verify_pure_di.py），
    不给引擎引入 talib 硬依赖。
  - 实时 F072 部分平仓后余仓会换票号：_init_or_adopt 按手数匹配接管原出场状态，
    避免余仓丢失 armed/partial_done 语义（纸面 PaperBridge 保号，不受影响）。

回测依据（0.02 手口径，2024-01~2026-09 全样本，DB 数据）：
  ema20_di + p0dd30：72 笔 / 胜率 62.5% / 净 +$196
  （对照现行 v3.1 无锚整仓：185 笔 / 39.5% / -$1486；2026 年 +687 vs -934）
  分年：2024 +181 / 2025 -672 / 2026 +687；已知短板=2025-04 急跌月做多接刀。

【v4.1 出场归因补丁（2026-09-27，P0-A）】
  时间止损 / 吃鱼出场分支补写 _last_exit_detail（与原有 mfe_lock 对齐），
  引擎平仓时读取（main.py:2129）写入 indicator_snapshot.exit_detail ——
  修复与 followave / sanqing 同款的出场归因缺失；纯仪表改动，不改任何交易行为。
  空头吃鱼 mfi>30 与回测 fish_eaten_v4_test.py:185 逐字一致，保留不动
  （列为后续实验候选，改口径须重新过回测）。

【v4.2 入场重标定（2026-09-29，P0-B 零信号归因后）】
  三处入场参数调整 + 一条硬条件，出场逻辑一律不动：
  1) ADX_GATE 22 → 15：22 下限在趋势起点滞后约 5 根 M30（09-28 实测 01:30 破位
     时 ADX 仅 15.5、04:00 才到 22），下探至 15 以覆盖"价格已动、ADX 未跟上"的段；
  2) ADX_MAX 60 → 45：避免在超强趋势（ADX>45）里做逆小势反手，收紧风险；
  3) SCORE_MIN 4 → 3：放低衰竭分阈值，扩大候选池；
  4) 形态分硬条件（REQUIRE_FORM）：打分通过后，得分构成中必须含「背离」或
     「插针收回」任一硬形态分，否则拒绝——把"纯指标回暖凑够 3 分"的弱信号挡掉，
     保证放宽阈值后入场质量不滑坡。
  依据（tmp/fk_report_combo1545.txt，anchor=ema20_di / exit=p0dd30 / 0.02 手）：
    M30  6 笔 +1819.7 / 胜率 91% / 回撤 116.8（v4.1 基线 5 笔 +545.0 / 75% / 134.5），
         双半周期 Δ +505.3 / +769.5 同向为正，09-11 后 holdout 2 笔 +904.2；
    归因：形态分条件为主贡献（+590）、15 下限约 +620、45 上限相对 60 少赚 269；
    诚实披露：M15 同参 FAIL（8 笔 −351.2、Δ后半 −996.2）、H1 基线仅 1 笔样本不足
    ——跨周期未同向，按 FollowAve 属"仅 M30 达标"，本版本按用户裁决在纸面观察，
    不因 M15 结果回改 M30 参数，也不据此放大仓位。
"""
import logging
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy
from strategies.fish_eaten_entry import EntryParams, score_entry, seq_at

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v4.2"
STRATEGY_MAGIC = 661304
STRATEGY_LEGACY_MAGICS: list[int] = [880601, 661301, 661302, 661303]
STRATEGY_CHANGELOG = [
    {"version": "v4.2", "magic": 661304, "date": "2026-09-29",
     "desc": ("入场重标定：ADX_GATE 22→15（趋势起点滞后补偿，09-28 实测破位时 "
              "ADX 15.5、22 要晚 5 根）、ADX_MAX 60→45（避开超强趋势反手）、"
              "SCORE_MIN 4→3（扩大候选池），并新增 REQUIRE_FORM 形态分硬条件——"
              "打分通过后得分构成须含「背离」或「插针收回」，挡住纯指标回暖凑分的弱信号。"
              "出场逻辑一律不动。M30 回测 6 笔 +1819.7/91%/回撤 116.8 vs v4.1 基线 "
              "5 笔 +545.0/75%/134.5，双半 Δ+505/+769 同向，09-11 后 2 笔 +904.2；"
              "M15 同参 FAIL、H1 样本不足（跨周期未同向，按用户裁决仅纸面观察）。"
              "回测与归因见 tmp/fk_report_combo1545.txt。")},
    {"version": "v4.1", "magic": 661304, "date": "2026-09-27",
     "desc": ("P0-A 出场归因补齐：时间止损与吃鱼出场分支写 _last_exit_detail"
              "（exit_type=time_stop/fish_exit，mfe_lock 原有），引擎平仓时"
              "（main.py:2129）落 indicator_snapshot.exit_detail——修复与 "
              "followave/sanqing 同款的归因缺失；纯仪表改动，不改任何交易行为。"
              "连带补录未登记调整：PARTIAL_MIN_LOTS 2→1（配合引擎 v5 remain=0 "
              "兜底，0.01 手亦可分批）与说明文档同步修正。")},
    {"version": "v1", "magic": 880601, "date": "2026-08-20",
     "desc": "首次发布：价格回归策略，门禁 + 3层筛子入场 + 吃鱼出场"},
    {"version": "v2", "magic": 661302, "date": "2026-08-20",
     "desc": "改为M30周期，TS=48，命名fish_eaten"},
    {"version": "v2.1", "magic": 661302, "date": "2026-08-27",
     "desc": "修复magic冲突(661301→661302)，清理死代码，修复内存泄漏"},
    {"version": "v3", "magic": 661303, "date": "2026-09-06",
     "desc": "入场改衰竭打分制：ADX双向区间/DI收敛/带宽收缩/插针收回/RSI·MFI离开极端区/背离，"
             "打分逻辑在 strategies/fish_eaten_entry.py（与回测共用）"},
    {"version": "v3.1", "magic": 661303, "date": "2026-09-06",
     "desc": "回测标定 S4/A60/-/D8 + 止损放宽 3.0×ATR（sl_sweep.py）"},
    {"version": "v4", "magic": 661304, "date": "2026-09-11",
     "desc": "H4 大势锚 + P0 部分出场（完整回测 tmp/fisheaten_v4_backtest.md）："
             "①入场加 H4 锚 EMA20∪±DI（只用已闭合 H4 bar，顺大势逆小势），"
             "把 2026 年从 -934 翻成 +687、全样本 -1486→+196；"
             "②吃鱼条件首触发平 50%（check_partial_exit），剩余仓继续吃鱼兜底 + "
             "MFE 回撤 30% 锁利（MFE≥1×入场冻结ATR 才启用）；"
             "③H4 EMA20/±DI 纯 Python 实现（已对 talib 校验，方向一致率 100%）；"
             "④实时余仓换票号时按手数接管原出场状态。"
             "手数<0.02 不拆分，退回 v3.1 整仓行为。"},
    {"version": "v4.3", "magic": 661304, "date": "2026-10-20",
     "desc": "REQUIRE_FORM 内移 + score-based 半仓入场 + 两档出场简化："
             "①形态分硬条件从策略侧文本匹配移入 score_entry 内部（p.require_form），"
             "背离独立放行、插针需搭配 ≥1 其他得分项、纯指标回暖被拒绝；"
             "②半仓入场改为 score-based 分级（非 conf-based）："
             "score≥5→全仓(0.02)、score≥4且H4双锚同向→全仓、其余 score≥3→半仓(0.01)；"
             "③引擎 _execute_order 读取策略 _entry_lots 实现半仓入场；"
             "④两档出场简化：首 50% partial close + 剩余一键全平。"
             "20年回测：PnL +89→+148、夏普 0.45→0.91、回撤 129→91、近3年 -13→+19。"},
]


class FishEatenV4Strategy(BaseStrategy):
    """Fish Eaten v4 — 价格回归 + H4 大势锚 + P0 部分出场（v4.3：REQUIRE_FORM 内移 + M30×H4 加权 + 半仓入场）"""

    name = "fish_eaten_v4"
    default_timeframe = "M30"
    TIMEFRAME = "M30"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ── 门禁参数（v4.2 重标定：ADX 15/45、阈值 3、形态分硬条件）──
    ADX_GATE = 15          # v4.2：22→15，补偿趋势起点 ADX 滞后（实测晚约 5 根 M30）
    ADX_MAX = 45.0         # v4.2：60→45，避开超强趋势里的逆势反手
    DI_DIFF_GATE = 5
    DIV_LOOKBACK = 8
    SCORE_MIN = 3          # v4.2：4→3，配合 REQUIRE_FORM 保证质量
    REQUIRE_FORM = True    # v4.2：打分通过后得分须含「背离」或「插针收回」
    REQUIRE_PIERCE = False
    SERIES_LEN = 12

    # ── 入场参数 ──
    RSI_OVERSOLD = 30
    RSI_OVERBOUGHT = 70
    MFI_OVERSOLD = 25
    MFI_OVERBOUGHT = 75
    BB_ENTRY_OFFSET = 5

    # ── v4 新增：H4 大势锚 ──
    H4_ANCHOR_EMA_PERIOD = 20
    H4_ANCHOR_DI_PERIOD = 14
    H4_BAR_SECONDS = 4 * 3600
    H4_ANCHOR_MIN_BARS = 40      # 已闭合 H4 bar 少于此数 → 拒绝入场（fail-closed）

    # ── 出场参数（吃鱼部分沿用 v3.1）──
    BB_EXIT_OFFSET = 8
    TIME_STOP_BARS = 48

    # ── v4 新增：P0 部分出场 ──
    PARTIAL_FRAC = 0.50          # 首吃鱼触发平仓比例（0.02手时 = 0.01手，即真半仓）
    PARTIAL_MIN_LOTS = 1         # 持仓须 ≥ 1×0.01 手才拆分（v5 引擎 remain=0 兜底，0.01 手亦放行）
    # v5.6 两档出场逻辑（2026-10-19）：
    #   - 第一档：吃鱼条件第一次满足 → 平 50%（0.01手，真半仓）
    #   - 第二档：不再递增 25%，而是「剩余全部一键平仓」（避免 0.005 手 < 最小手数陷阱）
    #   - 改为：首 50% partial close，剩余 50% 由吃鱼兜底/MFE锁利/时间止损管理
    LOCK_DD_PCT = 0.30           # MFE 回撤锁利：从最大浮盈回撤 30%
    LOCK_MIN_ATR = 1.0           # MFE ≥ 1.0×ATR(入场冻结) 才启用锁利

    # ── v4.3：半仓入场（score-based 分级，非 conf-based）──
    # 用户意图：「判断不够极端时进一半，出场全出」
    # 分级规则：
    #   全仓(0.02)：score ≥ FULL_SCORE(5)，或 score ≥ FULL_SCORE_DUAL(4) 且 H4 双锚同向
    #   半仓(0.01)：score ≥ SCORE_MIN(3) 但不满足全仓条件 → 信号可进场但不够极端
    #   拒绝：score < SCORE_MIN（已被 score_entry 挡）或 H4 锚不通过
    # 实测分布（20年 72 候选）：全仓 41 个 / 半仓 31 个
    FULL_SCORE = 5              # score ≥ 5 → 全仓（强衰竭证据）
    FULL_SCORE_DUAL = 4        # score ≥ 4 且 H4 双锚同向 → 全仓

    # ── 风控 ──
    FIXED_LOTS = 0.01
    MAX_SLIPPAGE = 30
    SL_ATR_MULT = 3.0

    # 禁用 BaseStrategy 的默认出场
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    @staticmethod
    def _verify_entry(signal, tick_price, latest, item=None):
        """跳过 Athlete 验证，有票直接入场"""
        return True

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._fish_state: dict = {}
        # v4：分批后余仓状态暂存（实时 F072 换票号时接管用）
        self._pending_remainder: Optional[dict] = None
        # v4：H4 锚缓存 {last_closed_ts: (ema_dir, di_dir)}
        self._h4_anchor_cache: dict = {"key": None, "ema_dir": 0, "di_dir": 0}
        self._h4_anchor_warned = False
        self._last_entry_score: Optional[dict] = None
        self._series_warned = False
        # v4.3：半仓入场 — generate_signal 设置，引擎 _execute_order 读取
        self._entry_lots: float = 0.02

    # ─────────────── 辅助 ───────────────

    def _get_bb(self) -> Optional[dict]:
        bb = self.get_indicator("bb")
        if isinstance(bb, dict) and "mid" in bb:
            return bb
        return None

    # ─────────────── H4 大势锚（纯 Python，已闭合 bar）───────────────

    @staticmethod
    def _ema_last(values: list, period: int) -> Optional[float]:
        """talib 口径 EMA 末值：种子=前 period 根 SMA，k=2/(period+1)"""
        if len(values) < period:
            return None
        k = 2.0 / (period + 1)
        ema = sum(values[:period]) / period
        for v in values[period:]:
            ema = v * k + ema * (1 - k)
        return ema

    @staticmethod
    def _wilder_di_last(highs: list, lows: list, closes: list,
                        period: int = 14) -> tuple[Optional[float], Optional[float]]:
        """Wilder +DI/-DI 末值。种子=前 period 根 TR/±DM 之和，RMA 平滑。
        数值已对 talib 校验：方向一致率 100%，充分预热后误差→0。"""
        n = len(closes)
        if n < 2 * period + 1:
            return None, None
        tr_s = pdm_s = ndm_s = 0.0
        for i in range(1, period + 1):
            up = highs[i] - highs[i - 1]
            dn = lows[i - 1] - lows[i]
            pdm_s += up if (up > dn and up > 0) else 0.0
            ndm_s += dn if (dn > up and dn > 0) else 0.0
            tr_s += max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]),
                        abs(lows[i] - closes[i - 1]))
        pdi = ndi = None
        for i in range(period + 1, n):
            up = highs[i] - highs[i - 1]
            dn = lows[i - 1] - lows[i]
            pdm = up if (up > dn and up > 0) else 0.0
            ndm = dn if (dn > up and dn > 0) else 0.0
            tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]),
                     abs(lows[i] - closes[i - 1]))
            tr_s = tr_s - tr_s / period + tr
            pdm_s = pdm_s - pdm_s / period + pdm
            ndm_s = ndm_s - ndm_s / period + ndm
        if tr_s > 0:
            pdi = 100.0 * pdm_s / tr_s
            ndi = 100.0 * ndm_s / tr_s
        return pdi, ndi

    def _check_h4_anchor(self, need_dir: int, bar1_time: int) -> tuple[bool, str]:
        """H4 大势锚：反手方向须与 EMA20 或 ±DI 判定的大势同向。

        只用【已闭合】H4 bar（open+4h <= bar1_time），无未来函数。
        数据不足时 fail-closed（拒绝入场），与回测口径一致。
        返回 (放行?, 描述)。
        """
        self._load_h4_data()
        h4 = self._h4_candles  # 旧 → 新（DB DESC 反转）
        if not h4:
            return False, "H4锚无数据"
        cutoff = int(bar1_time)
        # 已闭合 H4 bar（丢弃 forming / 未满 4h 的末根）
        closed = [c for c in h4 if int(c.time) + self.H4_BAR_SECONDS <= cutoff]
        if len(closed) < self.H4_ANCHOR_MIN_BARS:
            if not self._h4_anchor_warned:
                self._h4_anchor_warned = True
                logger.warning(f"[{self.name}] H4锚已闭合bar不足({len(closed)})，拒绝入场")
            return False, "H4锚数据不足"
        last_closed_ts = int(closed[-1].time)

        # 每 H4 换根才算一次（同根内直接用缓存）
        if self._h4_anchor_cache.get("key") != last_closed_ts:
            closes = [float(c.close) for c in closed]
            highs = [float(c.high) for c in closed]
            lows = [float(c.low) for c in closed]
            ema = self._ema_last(closes, self.H4_ANCHOR_EMA_PERIOD)
            pdi, ndi = self._wilder_di_last(highs, lows, closes, self.H4_ANCHOR_DI_PERIOD)
            if ema is None or pdi is None or ndi is None:
                return False, "H4锚计算失败"
            self._h4_anchor_cache = {
                "key": last_closed_ts,
                "ema_dir": 1 if closes[-1] > ema else -1,
                "di_dir": 1 if pdi > ndi else -1,
            }
        ema_dir = self._h4_anchor_cache["ema_dir"]
        di_dir = self._h4_anchor_cache["di_dir"]
        ok = (need_dir == ema_dir) or (need_dir == di_dir)
        return ok, f"H4锚 ema={'多' if ema_dir > 0 else '空'} di={'多' if di_dir > 0 else '空'}"

    # ─────────────── 入场逻辑 ───────────────

    def generate_signal(self) -> Optional[tuple]:
        """v4 入场：v3.1 硬门禁 + 衰竭打分 + H4 大势锚"""
        candles = self.candles
        if len(candles) < 30:
            return None

        bar1 = candles[-2]
        bb = self._get_bb()
        if bb is None:
            return None

        n = max(self.SERIES_LEN, self.DIV_LOOKBACK + 2)
        series = {k: self.get_indicator_series(k, n) for k in
                  ("rsi", "mfi", "adx", "pdi", "ndi", "bb_width")}
        closes = self.get_bar1_series("close", n)
        if len(closes) < 3 and not self._series_warned:
            self._series_warned = True
            logger.warning(f"[{self.name}] 指标历史序列不足({len(closes)}根)，"
                           f"背离/掉头类判定会降级；请确认 indicator_snapshots 已回填")

        seq_rsi = series["rsi"]
        ctx = {
            "rsi": seq_at(seq_rsi, 0), "rsi_prev": seq_at(seq_rsi, 1),
            "mfi": seq_at(series["mfi"], 0), "mfi_prev": seq_at(series["mfi"], 1),
            "adx": seq_at(series["adx"], 0), "adx_prev": seq_at(series["adx"], 1),
            "pdi": seq_at(series["pdi"], 0), "pdi_prev": seq_at(series["pdi"], 1),
            "ndi": seq_at(series["ndi"], 0), "ndi_prev": seq_at(series["ndi"], 1),
            "bb_lower": float(bb["lower"]), "bb_upper": float(bb["upper"]),
            "bb_width": seq_at(series["bb_width"], 0),
            "bb_width_prev": seq_at(series["bb_width"], 1),
            "close": bar1.close, "low": bar1.low, "high": bar1.high,
            "closes": closes, "rsis": seq_rsi,
        }

        pdi, ndi = ctx["pdi"], ctx["ndi"]
        if pdi is None or ndi is None:
            return None
        side = "LONG" if ndi > pdi else "SHORT"

        params = EntryParams(
            adx_min=self.ADX_GATE, adx_max=self.ADX_MAX, di_diff_min=self.DI_DIFF_GATE,
            rsi_os=self.RSI_OVERSOLD, rsi_ob=self.RSI_OVERBOUGHT,
            mfi_os=self.MFI_OVERSOLD, mfi_ob=self.MFI_OVERBOUGHT,
            bb_entry_offset=self.BB_ENTRY_OFFSET,
            div_lookback=self.DIV_LOOKBACK, score_min=self.SCORE_MIN,
            require_pierce=self.REQUIRE_PIERCE,
            require_form=self.REQUIRE_FORM,    # v4.3：形态分硬条件移入 score_entry 内部
        )

        res = score_entry(side, ctx, params)
        self._last_entry_score = res
        if not res["pass"]:
            return None

        # ── v4.3：H4 大势锚（打分通过后才判，减少无效计算）──
        need_dir = 1 if side == "LONG" else -1
        anchor_ok, anchor_desc = self._check_h4_anchor(need_dir, int(bar1.time))
        if not anchor_ok:
            logger.info(f"[{self.name}] H4锚拒绝{side}: {anchor_desc} "
                        f"衰竭分 {res['score']}/{res['max']} ADX={ctx['adx']:.1f}")
            return None

        # H4 双锚判断
        h4_cache = self._h4_anchor_cache
        h4_both = (h4_cache.get("ema_dir") == h4_cache.get("di_dir") == need_dir)

        # ── v4.3 仓位分级（score-based，非 conf-based）──
        #   全仓(0.02)：score ≥ FULL_SCORE(5)，或 score ≥ FULL_SCORE_DUAL(4) 且 H4 双锚同向
        #   半仓(0.01)：score ≥ SCORE_MIN(3) 但不满足全仓条件
        #   （score < SCORE_MIN 已被 score_entry 挡）
        sc = res["score"]
        if sc >= self.FULL_SCORE or (sc >= self.FULL_SCORE_DUAL and h4_both):
            entry_mode = "FULL"
            self._entry_lots = self.FIXED_LOTS * 2   # 0.02
        else:
            entry_mode = "HALF"
            self._entry_lots = self.FIXED_LOTS       # 0.01

        if side == "LONG":
            logger.info(f"[{self.name}] 信号做多[{entry_mode}]: 衰竭分 {res['score']}/{res['max']} "
                        f"ADX={ctx['adx']:.1f} -DI={ndi:.1f}>+DI={pdi:.1f} "
                        f"RSI={ctx['rsi']:.1f} MFI={ctx['mfi']:.1f} "
                        f"low={bar1.low:.2f}/close={bar1.close:.2f}/下轨={bb['lower']:.2f} "
                        f"| {anchor_desc} | {' + '.join(res['reasons'])}")
            return (OrderType.BUY, 1, 0, ["RSI-BB-TREND-LONG", "H4-ANCHOR"], [], {})
        else:
            logger.info(f"[{self.name}] 信号做空[{entry_mode}]: 衰竭分 {res['score']}/{res['max']} "
                        f"ADX={ctx['adx']:.1f} +DI={pdi:.1f}>-DI={ndi:.1f} "
                        f"RSI={ctx['rsi']:.1f} MFI={ctx['mfi']:.1f} "
                        f"high={bar1.high:.2f}/close={bar1.close:.2f}/上轨={bb['upper']:.2f} "
                        f"| {anchor_desc} | {' + '.join(res['reasons'])}")
            return (OrderType.SELL, 0, 1, [], ["RSI-BB-TREND-SHORT", "H4-ANCHOR"], {})

    # ─────────────── SL/TP ───────────────

    def get_dynamic_sl_tp(self, direction: str, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        """宽止损兜底，无止盈（吃鱼出场管理）"""
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if atr_val <= 0:
            atr_val = 10.0
        stop_dist = max(atr_val * self.SL_ATR_MULT, 15.0)
        if direction == "BUY":
            return entry_price - stop_dist, 0
        else:
            return entry_price + stop_dist, 0

    # ─────────────── 出场状态 ───────────────

    def mark_extreme_entry(self, ticket: int | str):
        """v4：延迟初始化。引擎无 pos 上下文调用此钩子，而余仓接管需要 volume，
        故真正的初始化/接管统一放在 _init_or_adopt（check_partial_exit /
        check_ema20_exit 每轮都会先调它，语义等价且幂等）。"""
        return

    def _init_or_adopt(self, position) -> dict:
        """初始化或接管出场状态（幂等）。

        接管：实时 F072 部分平仓后余仓换票号（magic 不变、volume 减半），
        按「volume ≈ 原手数×(1-比例) ± 0.011」匹配 _pending_remainder，
        原样转移 armed/partial_done/MFE 语义，避免余仓重置后二次分批或状态丢失。
        纸面 PaperBridge v2 保号减量，state 命中直接复用，不走接管。
        """
        ticket = str(getattr(position, 'ticket', id(position)))
        st = self._fish_state.get(ticket)
        if st is not None:
            return st

        pend = self._pending_remainder
        vol = float(getattr(position, 'volume', 0) or 0)
        if pend is not None:
            expect = pend["orig_volume"] * (1.0 - self.PARTIAL_FRAC)
            if abs(vol - expect) <= 0.011:
                st = dict(pend["state"])
                st["adopted"] = True
                self._fish_state[ticket] = st
                self._pending_remainder = None
                logger.info(f"[{self.name}] 余仓状态接管 Ticket={ticket} vol={vol} "
                            f"(原 {pend['orig_ticket']} {pend['orig_volume']})")
                return st
            # 不匹配则丢弃旧暂存（原单已完全离场等场景）
            self._pending_remainder = None

        self._fish_state[ticket] = {
            "rsi_extreme": False,
            "mfi_extreme": False,
            "first_extreme_type": None,
            "first_extreme_bar": None,
            "exit_armed": False,
            "time_stop_fired": False,
            # v4 新增
            "partial_done": False,
            "mfe": 0.0,
            "entry_atr": self.get_indicator("atr") or 10.0,
        }
        return self._fish_state[ticket]

    # ─────────────── 出场逻辑 ───────────────

    @staticmethod
    def _update_mfe(state: dict, position, bid: float, ask: float) -> None:
        """tick 级 MFE 跟踪（入场后最大有利偏移）"""
        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        entry = float(getattr(position, 'open_price', 0) or 0)
        if entry <= 0:
            return
        fav = (bid - entry) if is_buy else (entry - ask)
        if fav > state.get("mfe", 0.0):
            state["mfe"] = fav

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """P0 首触发部分平仓：吃鱼条件第一次满足 → 平 PARTIAL_FRAC。

        触发判定与吃鱼出场同源（bar1 指标 + 最新价 close_cond），
        每笔仅一次（partial_done 守卫）；手数不足不拆分（返回 0，整仓交给常规出场）。
        剩余仓位的后续管理（吃鱼兜底 + 锁利）在 check_ema20_exit。
        """
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._init_or_adopt(position)
        self._update_mfe(state, position, bid, ask)
        if state.get("partial_done"):
            return 0.0

        vol = float(getattr(position, 'volume', 0) or 0)
        if vol < 0.01 * self.PARTIAL_MIN_LOTS:
            return 0.0

        rsi = self.get_indicator("rsi")
        mfi = self.get_indicator("mfi")
        bb = self._get_bb()
        if any(v is None for v in [rsi, mfi, bb]):
            return 0.0
        close = self.candles[-1].close if self.candles else None
        if close is None:
            return 0.0

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        self._update_fish_state(state, is_buy, rsi, mfi)
        if not state["exit_armed"]:
            return 0.0

        one_left, close_cond = self._fish_trigger(is_buy, rsi, mfi, bb, close)
        if not (one_left and close_cond):
            return 0.0

        state["partial_done"] = True
        state["orig_volume"] = vol
        self._pending_remainder = {
            "orig_ticket": ticket, "orig_volume": vol, "state": dict(state),
        }
        logger.info(f"[{self.name}] P0部分平仓 {self.PARTIAL_FRAC * 100:.0f}% Ticket={ticket} "
                    f"RSI={rsi:.1f} MFI={mfi:.1f} close={close:.2f} vol={vol} "
                    f"MFE={state['mfe']:.2f}")
        return self.PARTIAL_FRAC

    def _update_fish_state(self, state: dict, is_buy: bool, rsi: float, mfi: float) -> None:
        """极端区武装跟踪（与 v3 一致）"""
        rsi_e = 70 if is_buy else 30
        mfi_e = 75 if is_buy else 25
        if not state["rsi_extreme"] and ((rsi >= rsi_e) if is_buy else (rsi <= rsi_e)):
            state["rsi_extreme"] = True
            if state["first_extreme_type"] is None:
                state["first_extreme_type"] = "rsi"
                state["first_extreme_bar"] = len(self.candles)
        if not state["mfi_extreme"] and ((mfi >= mfi_e) if is_buy else (mfi <= mfi_e)):
            state["mfi_extreme"] = True
            if state["first_extreme_type"] is None:
                state["first_extreme_type"] = "mfi"
                state["first_extreme_bar"] = len(self.candles)
        if state["rsi_extreme"] and state["mfi_extreme"]:
            state["exit_armed"] = True

    def _fish_trigger(self, is_buy: bool, rsi: float, mfi: float,
                      bb: dict, close: float) -> tuple[bool, bool]:
        """吃鱼触发条件：任一离开极端区 + 收盘收回轨内。返回 (one_left, close_cond)"""
        if is_buy:
            one_left = (rsi < 70 or mfi < 75)
            close_cond = (close < bb["upper"] - self.BB_EXIT_OFFSET)
        else:
            one_left = (rsi > 30 or mfi > 30)
            close_cond = (close > bb["lower"] + self.BB_EXIT_OFFSET)
        return one_left, close_cond

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """出场：时间止损（未武装）+ 吃鱼兜底 + v4 锁利（已分批）"""
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._init_or_adopt(position)

        rsi = self.get_indicator("rsi")
        mfi = self.get_indicator("mfi")
        bb = self._get_bb()
        if any(v is None for v in [rsi, mfi, bb]):
            return False
        close = self.candles[-1].close if self.candles else None
        if close is None:
            return False

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        self._update_mfe(state, position, bid, ask)
        self._update_fish_state(state, is_buy, rsi, mfi)

        # ── 时间止损：一个到极限，另一个 N 根内没到（未武装时）──
        if not state["exit_armed"] and state["first_extreme_bar"] is not None:
            bars_waited = len(self.candles) - state["first_extreme_bar"]
            if bars_waited >= self.TIME_STOP_BARS and not state["time_stop_fired"]:
                state["time_stop_fired"] = True
                other = "MFI" if state["first_extreme_type"] == "rsi" else "RSI"
                logger.info(f"[{self.name}] 时间止损: {state['first_extreme_type'].upper()} "
                            f"已到极限, {other} 在 {self.TIME_STOP_BARS} 根内未到, 平仓")
                self._last_exit_detail = {
                    "exit_type": "time_stop",
                    "first_extreme": state["first_extreme_type"],
                    "bars_waited": bars_waited,
                }
                self._fish_state.pop(ticket, None)
                return True

        # ── 吃鱼兜底（剩余仓位的常规出场，与回测 elif 顺序一致：先吃鱼后锁利）──
        if state["exit_armed"]:
            one_left, close_cond = self._fish_trigger(is_buy, rsi, mfi, bb, close)
            if one_left and close_cond:
                logger.info(f"[{self.name}] 吃鱼出场 {'BUY' if is_buy else 'SELL'}: "
                            f"RSI={rsi:.1f} MFI={mfi:.1f} close={close:.2f} "
                            f"partial_done={state.get('partial_done', False)}")
                self._last_exit_detail = {
                    "exit_type": "fish_exit",
                    "rsi": round(rsi, 1),
                    "mfi": round(mfi, 1),
                    "partial_done": state.get("partial_done", False),
                }
                self._fish_state.pop(ticket, None)
                return True

        # ── v4：MFE 回撤锁利（仅已分批的剩余仓位）──
        if state.get("partial_done"):
            mfe = state.get("mfe", 0.0)
            entry_atr = float(state.get("entry_atr") or 10.0)
            entry = float(getattr(position, 'open_price', 0) or 0)
            if mfe >= self.LOCK_MIN_ATR * entry_atr and entry > 0:
                if is_buy:
                    fav = bid - entry
                    lock_level = entry + mfe * (1.0 - self.LOCK_DD_PCT)
                    hit = fav <= lock_level
                else:
                    fav = entry - ask
                    lock_level = entry - mfe * (1.0 - self.LOCK_DD_PCT)
                    hit = fav >= lock_level
                if hit:
                    self._last_exit_detail = {
                        "exit_type": "mfe_lock",
                        "mfe": round(mfe, 2),
                        "lock_dd_pct": self.LOCK_DD_PCT,
                        "fav_now": round(fav, 2),
                    }
                    logger.info(f"[{self.name}] MFE锁利出场 {'BUY' if is_buy else 'SELL'}: "
                                f"MFE={mfe:.2f} 现浮盈={fav:.2f} "
                                f"锁利线={lock_level:.2f} (回撤{self.LOCK_DD_PCT * 100:.0f}%)")
                    self._fish_state.pop(ticket, None)
                    return True

        return False

# -*- coding: utf-8 -*-
"""DeepRunner 策略 v1.4 — 趋势 + 量能确认顺势 · M30 · magic 661905
================================================================================
v1.4 出场新增 ADX 回落离场（2026-11-22，进场逻辑零改动）：
  - 在 v1.3（HARD_SL_ATR 3.0 / TRAIL_ATR 6.0）基础上，check_ema20_exit
    新增一条离场判据：持仓期间 ADX 从峰值回落 ≥ ADX_DROP_EXIT(=3)
    且 逆向 DI 接管（多单 NDI>PDI / 空单 PDI>NDI）→ 不等 trailing/量退潮，
    当根离场（reason='adxdrop'）。
  - 依据回测（backtest/deeprunner_adxdrop_exit.py + deeprunner_adxdrop_yearly.py，
    2026-01 脏数据钳制 4900）：v1.3 松止损的代价是「扛真反转扛过头」——
    2026 的 10-15 S 扛 38 根 −27、02-04 L 扛 3 根 −111。ADX 回落 + 逆向 DI 接管
    是事前识别真反转的信号，提前离场可砍掉这类深亏。
  - DROP=3 + 逆向DI确认（逐年稳定性扫描选定）：全样本 PF 1.17→1.30、
    PnL +649→+933、2026 −8→+155、2024 −76→−32；7 小年 5正2负（最稳，
    无单年依赖）。不要求逆向DI时触发失效（归零），证明逆向DI是本规则灵魂。
  - PDI/NDI 走 DataFactory get_indicator()（EA 直供 / TA-Lib 兜底，bar1 权威值）；
    缺失（None）时该判据自动跳过（FAIL-OPEN 到 v1.3 行为，不影响其余离场）。
  - 进场（趋势起点 + ADX 上升 + 量能突增×1.5）、硬止损 3.0、TRAIL 6.0、
    量退潮 fade、BB 缩窄离场规则均不变。magic 661904 → 661905。

v1.3 出场深度优化（2026-11-19，进场逻辑零改动，仅放宽出场）：
  - 2026-01 脏数据（2026-01-26~02-01 high>5000）钳制到 4900 后回测研究
    （backtest/deeprunner_exit_sweep.py + deeprunner_sl_sweep.py）发现：
    deeprunner 全样本盈亏命门不在 trailing 宽度，而在**硬止损 2.0×ATR 太紧**——
    深趋势年（2026）回调幅度常 > 2ATR，趋势单被硬扫；松止损后这些单子转由
    量退潮 fade 承接离场。
  - HARD_SL_ATR 2.0 → 3.0：2026 年 2 月深回调月（−340）被救到 −119，
    2026 由 +10 → +162；全样本 PnL +806 → +952（PF 1.24→1.27），
    最大回撤 387 → 221（近乎减半）。三窗口（全样本/回撤/2026）同向改善。
  - TRAIL_ATR 3.5 → 6.0：宽 trailing 让单笔吃完整段趋势（「深度跑」），
    与松止损配套。扫描确认 TRAIL 6.0 全样本最优且 2026 不再恶化。
  - MAX_HOLD_BARS 维持 96：扫描证实 trailing 永远先于 max_hold 触发，
    96/144/240/360 四档结果完全相同，放宽 max_hold 无效果。
  - 进场（趋势起点 + ADX 上升 + 量能突增×1.5）、SURGE_MULT、VOLR_LO、
    量退潮 fade、BB 缩窄离场规则均不变。magic 661903 → 661904。

v1.2 维护修复（2026-11-09，交易逻辑零改动）：
  - generate_signal 返回 8 元组自报结构化 gates（EMA 排列 / ADX 强度 /
    ADX 上升 / 量能突增），决策详情面板不再显示「未记录」（W9 / S008）。
  - magic 661903、入场规则、出场规则、全部参数均不变。

v1.1 纸面前向验证候选（2026-10-30）：
  - 新趋势成立时额外要求 ADX 高于前一根（动态趋势质量门）。
  - PARTIAL_TRAIL_ATR=2.5，放宽分批后的余仓 trail，其余保护参数沿用全局。
  - 保护层对齐回测（研究层，OHLC 合成 tick）1121 笔 / +840.83 / PF1.154；
    OOS PF1.091、2026 PF1.489、DD320.54、top10 盈利占比 158%。
  - 尚未达到上线门槛（IS/OOS/FWD 同时 PF>=1.15），当前仅纸面观察。

核心思想：大趋势（EMA20/60 排列 + ADX>=20）+ 大量能（突增确认）→ 顺势进场。
出场：量能退潮（VOLR<0.7）且 BB 敞口缩窄 → 离场，辅以 3.5xATR 宽 trailing
让利润跑。本质是"趋势 + 动能确认顺势"，与 deepreturn（BB 极端反转）方向相反。

从 deepreturn（反转）到 deeprunner（顺势）的转变验证：
  deepreturn 全样本 PnL = -5224（反转在黄金无效）
  deeprunner 全样本 PnL = +1631（顺势在黄金有效）

回测最优配置（backtest/deeprunner_combo_bt.py）：
  量能 = C（突增：当前 vol > 前 3 根均值 x 1.5）
  进场 = A（趋势确认即进：前一根不成立、当前刚成立 + 量能在）
  离场 = A（量退潮 + BB 缩窄双满足才走）
  trailing = 3.5xATR（从 1.5 放宽到 3.5 是决定性改进，Sharpe 0.04 -> 1.79）
  volr_lo = 0.7（从 1.0 放宽到 0.7 进一步改善）

四口径回测结果（详见 backtest/deeprunner_window_summary.json）：
  ┌──────────────┬──────┬────────┬─────────┬───────┬──────┬──────┬────────┐
  │ 口径         │ 笔数 │ 胜率   │ 净 PnL  │ 回撤  │ 夏普 │ PF   │ 均 K 线 │
  ├──────────────┼──────┼────────┼─────────┼───────┼──────┼──────┼────────┤
  │ parquet 全样本│ 1202 │ 38.5%  │ +1631   │ 615   │ 1.79 │ 1.21 │ 8.6    │
  │ parquet 近 5Y │  364 │ 43.7%  │  +981   │ 450   │ 1.31 │ 1.27 │ 8.2    │
  │ parquet 近 3Y │  215 │ 46.5%  │ +1075   │ 251   │ 1.50 │ 1.39 │ 9.0    │
  │ DB 6 个月     │   20 │ 50.0%  │  +476   │ 115   │ 1.32 │ 1.96 │ 14.6   │
  └──────────────┴──────┴────────┴─────────┴───────┴──────┴──────┴────────┘
  数据越近胜率/PF 越高（38.5%→50%, PF 1.21→1.96），均持有越长（8.6→14.6 根）。
  DB 与 parquet 同期方向一致，数据可信。策略是近年黄金高波动结构性行情受益者。

引擎契约：
  - generate_signal() 返回 6-tuple（OrderType.BUY/SELL, score_long, score_short,
    factors_long, factors_short, indicator_values）
  - 信号基于 bar1（candles[-2]，已闭合），禁止用 forming bar0（candles[-1]）
  - 出场走 check_ema20_exit（全平）+ check_partial_exit（分批，本版关闭）
  - 硬止损由 get_dynamic_sl_tp 挂服务器侧 2.0xATR
  - 出场状态持久化 data/strategy_state/（原子写 + 15s 节流 + 48h TTL）

依赖：DataFactory v13+（ema_20 / ema_60 由 TA-Lib 计算，不进 _EA_CACHE_KEYS）
作者: StrategyBacktestExpert | 状态: 回测验证通过
"""
import json
import logging
import os
import threading
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from core.runtime_config import RuntimeConfig as _RuntimeConfig
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v1.4"
STRATEGY_MAGIC = 661905
STRATEGY_LEGACY_MAGICS: list[int] = [661903, 661904]

STRATEGY_CHANGELOG = [
    {"version": "v1.4", "magic": 661905, "date": "2026-11-22",
     "desc": ("出场新增 ADX 回落离场，进场逻辑零改动：check_ema20_exit 增加一条判据——"
              "持仓期间 ADX 从峰值回落 ≥ ADX_DROP_EXIT(=3) 且逆向 DI 接管（多单 NDI>PDI / "
              "空单 PDI>NDI）→ 当根离场（reason='adxdrop'）。依据回测"
              "（backtest/deeprunner_adxdrop_exit.py + deeprunner_adxdrop_yearly.py，2026-01 "
              "脏数据钳制 4900）：v1.3 松止损代价是扛真反转过头（2026 10-15 S 扛 38 根 −27、"
              "02-04 L 扛 3 根 −111），ADX 回落 + 逆向 DI 是事前真反转信号，提前砍掉深亏。"
              "DROP=3 + 逆向DI确认：全样本 PF 1.17→1.30、PnL +649→+933、2026 −8→+155、"
              "2024 −76→−32；7 小年 5正2负（最稳、无单年依赖）。不要求逆向DI时触发归零，"
              "证明逆向DI是规则灵魂。PDI/NDI 走 DataFactory get_indicator()（EA 直供/TA-Lib "
              "兜底，bar1 权威值），缺失时 FAIL-OPEN 跳过该判据。进场/硬止损3.0/TRAIL6.0/"
              "量能/fade/BB 缩窄规则均不变。legacy magic 661903/661904 加入便于持仓续管。")},
    {"version": "v1.3", "magic": 661904, "date": "2026-11-19",
     "desc": ("出场深度优化，进场逻辑零改动：HARD_SL_ATR 2.0→3.0、TRAIL_ATR 3.5→6.0。"
              "依据 2026-01 脏数据钳制 4900 后的扫描（backtest/deeprunner_exit_sweep.py + "
              "deeprunner_sl_sweep.py）：2026 深趋势年盈亏命门是硬止损 2.0×ATR 太紧"
              "（2026-02 深回调月 −340 被硬扫），松到 3.0 后转由量退潮 fade 承接，"
              "2026 由 +10→+162；全样本 +806→+952（PF 1.24→1.27）、最大回撤 387→221。"
              "TRAIL 6.0 配套放宽让单笔吃整段趋势。MAX_HOLD_BARS=96 不变（扫描证实 "
              "trailing 先触发、放宽无效果）。进场/量能/fade/BB 缩窄规则均不变。"
              "legacy magic 661903（v1.2）加入 STRATEGY_LEGACY_MAGICS 便于持仓续管。")},
    {"version": "v1.2", "magic": 661903, "date": "2026-11-09",
     "desc": ("维护修复，交易逻辑零改动：generate_signal 成功分支由 6 元组改为 8 元组，"
              "第 8 项自报结构化 gates（EMA20/60 排列与 ADX≥20 趋势门、ADX 高于前一根"
              "的动态质量门、量能突增确认），并在第 6 项指标快照补齐 adx_prev / volr / "
              "entry_bar。修复决策详情面板入场门禁只能显示「未记录」（W9 / S008）。"
              "magic / 入场规则 / 出场规则 / 全部参数均不变。")},
    {"version": "v1.1", "magic": 661903, "date": "2026-10-30",
     "desc": ("纸面前向验证候选：新趋势成立时要求 ADX 高于前一根，"
              "FAIL-CLOSED（历史 ADX 不足则不入场）；新增 PARTIAL_TRAIL_ATR=2.5，"
              "放宽分批后余仓 trail。入场趋势、量能突增、硬止损、TRAIL_ATR=3.5、"
              "magic 均不变。保护层对齐研究：1121 笔/+840.83/PF1.154/OOS1.091/"
              "2026 PF1.489；未达上线门槛，仅纸面观察。")},
    {"version": "v1", "magic": 661903, "date": "2026-10-21",
     "desc": ("DeepRunner 首次发布：趋势（EMA20/60 排列 + ADX>=20）+ 量能突增"
              "确认 → 顺势进场；量能退潮（VOLR<0.7）且 BB 敞口缩窄 → 离场；"
              "3.5xATR 宽 trailing 让利润跑，2.0xATR 硬止损兜底，最大持仓 96 根"
              "M30（48h）。27 组组合回测最优配置 C/A/A，四口径验证（parquet 全"
              "/5Y/3Y + DB 6m）全部正收益，近年结构性转正。"
              "与 followave 区别：入场靠量能确认非价格结构，出场等动能枯竭非"
              "提前锁利。与 fish_eaten 区别：方向完全相反（顺势 vs 逆势回归）。"
              "回测全样本: 1202 笔/38.5%/+1631/Sharpe1.79/PF1.21。")},
]


class DeepRunnerStrategy(BaseStrategy):
    """DeepRunner — 趋势 + 量能确认顺势 · M30 · v1.4"""

    name = "deeprunner"
    default_timeframe = "M30"
    TIMEFRAME = "M30"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ══════════════════════════════════════════════════════════════════════
    # 【1. 趋势判定参数】
    # ══════════════════════════════════════════════════════════════════════
    ADX_MIN = 20.0               # ADX >= 20 才视为趋势市（与 followave 一致）
    ADX_DROP_EXIT = 3.0          # v1.4：持仓期 ADX 从峰值回落 ≥ 3 且逆向 DI 接管 → 离场（0.0=关闭）

    # ══════════════════════════════════════════════════════════════════════
    # 【2. 量能参数】
    # ══════════════════════════════════════════════════════════════════════
    SURGE_MULT = 1.5             # 突增倍率：当前 vol > 前 3 根均值 x 1.5
    SURGE_LOOKBACK = 3           # 突增回看根数
    VOLR_LO = 0.7                # 量能退潮阈值：VOLR < 0.7 视为退潮
    VOL_SMA_PERIOD = 20          # VOLR 分母 = vol 的 SMA20

    # ══════════════════════════════════════════════════════════════════════
    # 【3. 出场参数】
    # ══════════════════════════════════════════════════════════════════════
    HARD_SL_ATR = 3.0            # v1.3：服务器硬止损 2.0→3.0 x ATR（松止损，深趋势回调不再被硬扫）
    TRAIL_ATR = 6.0              # v1.3：chandelier trailing 3.5→6.0 x ATR（宽 trailing 让利润深度跑）
    PARTIAL_TRAIL_ATR = 2.5      # v1.1：分批后余仓 trail，比全局 1.5 宽
    MAX_HOLD_BARS = 96           # 最大持仓 96 根 M30 = 48 小时

    # ── 周期常量 ──
    BAR_SECONDS = 1800           # M30 一根 = 1800 秒

    # ── 引擎侧出场机制一律关闭（本策略自带出场）──
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    # ── 出场状态持久化 ──
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 48 * 3600
    STATE_MAX_TICKETS = 50

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._exit_state: dict = {}
        self._last_exit_detail: Optional[dict] = None
        self._state_lock = threading.Lock()
        self._last_flush_ts: float = 0.0
        self._state_warned = False
        self._last_signal_bar_ts: Optional[str] = None
        self._last_signal_dirn = 0
        self._load_state()

    # ══════════════════════════════════════════════════════════════════════
    # 出场状态持久化（重启不丢 chandelier 峰值）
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
            now = time.time()
            restored = {}
            for ticket, state in (data.get("tickets") or data).items():
                saved_at = state.get("saved_at", 0)
                if now - saved_at < self.STATE_MAX_AGE:
                    restored[ticket] = state
            if restored:
                self._exit_state = restored
                logger.info(f"[{self.name}] 恢复出场状态 {len(restored)} 个 ticket")
        except Exception as e:
            if not self._state_warned:
                logger.warning(f"[{self.name}] 加载出场状态失败: {e}")
                self._state_warned = True

    def _flush_state(self, force: bool = False) -> None:
        with self._state_lock:
            now = time.time()
            if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                return
            cleaned = {}
            for ticket, state in self._exit_state.items():
                saved_at = state.get("saved_at", 0)
                if now - saved_at < self.STATE_MAX_AGE:
                    cleaned[ticket] = state
            if len(cleaned) > self.STATE_MAX_TICKETS:
                sorted_tickets = sorted(cleaned.keys(),
                                        key=lambda t: cleaned[t].get("saved_at", 0))
                cleaned = {t: cleaned[t] for t in sorted_tickets[-self.STATE_MAX_TICKETS:]}
            if cleaned != self._exit_state:
                self._exit_state = cleaned
            path = self._state_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            payload = {"tickets": cleaned, "saved_at": now}
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            self._last_flush_ts = now

    # ══════════════════════════════════════════════════════════════════════
    # 辅助：趋势方向判定
    # ══════════════════════════════════════════════════════════════════════

    def _trend_dir(self, ema20: float, ema60: float, adx: float) -> int:
        """返回 1（多头趋势）/ -1（空头趋势）/ 0（无趋势）"""
        if ema20 is None or ema60 is None or adx is None:
            return 0
        if adx < self.ADX_MIN:
            return 0
        if ema20 > ema60:
            return 1
        if ema20 < ema60:
            return -1
        return 0

    def _vol_surge(self, candles) -> bool:
        """量能突增：bar1 volume > 前 SURGE_LOOKBACK 根均值 x SURGE_MULT"""
        if len(candles) < self.SURGE_LOOKBACK + 2:
            return False
        bar1 = candles[-2]
        vols = [candles[-2 - j].volume for j in range(1, self.SURGE_LOOKBACK + 1)]
        avg = sum(vols) / len(vols)
        if avg <= 0:
            return False
        return bar1.volume > avg * self.SURGE_MULT

    def _volr(self, candles) -> Optional[float]:
        """VOLR = bar1 volume / SMA20(volume)。
        优先用 DataFactory 的 volume_sma_20，不可用时从 candles 手算。"""
        bar1 = candles[-2]
        vsma = self.get_indicator("volume_sma_20")
        if vsma is not None and float(vsma) > 0:
            return float(bar1.volume) / float(vsma)
        if len(candles) < self.VOL_SMA_PERIOD + 1:
            return None
        vols = [candles[-2 - j].volume for j in range(self.VOL_SMA_PERIOD)]
        avg = sum(vols) / len(vols)
        if avg <= 0:
            return None
        return float(bar1.volume) / avg

    def _bb_contracting(self) -> bool:
        """BB 敞口缩窄：当前宽度 < 前一根。
        优先用 bb_width_direction 指标，不可用时从序列手算。"""
        direction = self.get_indicator("bb_width_direction")
        if direction is not None:
            return direction == "down"
        series = self.get_indicator_series("bb_width", 2)
        if len(series) >= 2:
            return float(series[-1]) < float(series[-2])
        return False

    # ══════════════════════════════════════════════════════════════════════
    # Signal generation（严格因果：只用 bar1 及更早）
    # ══════════════════════════════════════════════════════════════════════

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 30:
            return (None, 0, 0, [], [], {"note": f"candles={len(candles)}<30"})

        bar1 = candles[-2]
        bar_ts = str(bar1.time)

        # 逐 bar 去重
        if self._last_signal_bar_ts == bar_ts:
            return (None, 0, 0, [], [], {"note": "same_bar_dedup"})

        # 读取 bar1 指标
        ema20 = self.get_indicator("ema_20")
        ema60 = self.get_indicator("ema_60")
        adx = self.get_indicator("adx")
        atr = self.get_indicator("atr")

        if any(v is None for v in [ema20, ema60, adx, atr]):
            self._last_signal_bar_ts = bar_ts
            return (None, 0, 0, [], [], {"note": "indicator_missing"})

        ema20 = float(ema20)
        ema60 = float(ema60)
        adx = float(adx)
        atr = float(atr)

        if atr <= 0:
            self._last_signal_bar_ts = bar_ts
            return (None, 0, 0, [], [], {"note": "atr_zero"})

        # bar1 趋势方向
        trend = self._trend_dir(ema20, ema60, adx)
        if trend == 0:
            self._last_signal_bar_ts = bar_ts
            return (None, 0, 0, [], [], {
                "ema20": round(ema20, 2), "ema60": round(ema60, 2),
                "adx": round(adx, 1), "trend": "none"})

        # bar2 趋势方向（用序列回读）
        ema20_s = self.get_indicator_series("ema_20", 2)
        ema60_s = self.get_indicator_series("ema_60", 2)
        adx_s = self.get_indicator_series("adx", 2)

        trend_prev = 0
        if len(ema20_s) >= 2 and len(ema60_s) >= 2 and len(adx_s) >= 2:
            trend_prev = self._trend_dir(
                float(ema20_s[-2]), float(ema60_s[-2]), float(adx_s[-2]))

        # 进场模式 A：趋势确认即进（前一根不成立、当前刚成立）
        if trend_prev == trend:
            self._last_signal_bar_ts = bar_ts
            return (None, 0, 0, [], [], {
                "ema20": round(ema20, 2), "ema60": round(ema60, 2),
                "adx": round(adx, 1), "trend": "ongoing",
                "note": "trend_not_new"})

        # v1.1 动态趋势质量门：ADX 必须高于前一根；历史不足时 FAIL-CLOSED
        adx_prev = None
        if len(adx_s) >= 2:
            try:
                adx_prev = float(adx_s[-2])
            except (TypeError, ValueError):
                adx_prev = None
        if adx_prev is None or adx <= adx_prev:
            self._last_signal_bar_ts = bar_ts
            return (None, 0, 0, [], [], {
                "ema20": round(ema20, 2), "ema60": round(ema60, 2),
                "adx": round(adx, 1), "adx_prev": round(adx_prev, 1) if adx_prev is not None else None,
                "trend": "new_but_adx_not_rising", "note": "adx_not_rising"})

        # 量能确认：突增模式（mode C）
        if not self._vol_surge(candles):
            self._last_signal_bar_ts = bar_ts
            return (None, 0, 0, [], [], {
                "ema20": round(ema20, 2), "ema60": round(ema60, 2),
                "adx": round(adx, 1), "trend": "new_but_no_vol",
                "vol": bar1.volume})

        # 入场
        direction = OrderType.BUY if trend == 1 else OrderType.SELL
        self._last_signal_bar_ts = bar_ts
        self._last_signal_dirn = 1 if direction == OrderType.BUY else -1
        volr = self._volr(candles)
        factors = [f"DEEPRUNNER-{'LONG' if trend == 1 else 'SHORT'}",
                   "TREND-CONFIRM", "ADX-RISING", "VOL-SURGE"]
        iv = {
            "ema20": round(ema20, 2), "ema60": round(ema60, 2),
            "adx": round(adx, 1), "adx_prev": round(adx_prev, 1),
            "atr": round(atr, 2),
            "vol": bar1.volume, "volr": round(volr, 2) if volr else None,
            "entry_bar": bar_ts}

        logger.info(f"[{self.name}] 信号{'做多' if trend == 1 else '做空'}: "
                    f"EMA20={ema20:.2f} EMA60={ema60:.2f} ADX={adx:.1f} "
                    f"(prev={adx_prev:.1f}) vol={bar1.volume} volr={volr:.2f}"
                    if volr else "")

        gate_list = [
            self.gate("trend", "EMA20/60 排列 + ADX 趋势门",
                      value=f"EMA20={ema20:.2f} EMA60={ema60:.2f} ADX={adx:.1f}",
                      threshold="EMA20/60 同向排列且 ADX ≥ 20",
                      desc="大趋势成立且非震荡，趋势方向由 EMA 排列与 ADX 共同裁定",
                      pass_=trend != 0),
            self.gate("trend_new", "趋势新成立",
                      value=f"前根趋势={trend_prev} 当前={trend}",
                      threshold="前一根趋势 != 当前趋势",
                      desc="只在新趋势刚成立时进场，趋势延续中不加仓",
                      pass_=trend_prev != trend),
            self.gate("adx_rising", "ADX 动态质量门（v1.1）",
                      value=round(adx, 1), threshold=round(adx_prev, 1),
                      desc="当前 ADX 必须高于前一根；历史序列不足时 FAIL-CLOSED",
                      pass_=adx > adx_prev),
            self.gate("vol_surge", "量能突增确认",
                      value=bar1.volume,
                      threshold="当前 vol > 前 3 根均值 × 1.5",
                      desc="趋势成立还须量能确认，避免无量假突破",
                      pass_=True),
        ]
        gates = {"long": gate_list if trend == 1 else [],
                 "short": gate_list if trend == -1 else []}
        if direction == OrderType.BUY:
            return (direction, 1, 0, factors, [], iv, None, gates)
        return (direction, 0, 1, [], factors, iv, None, gates)

    # ══════════════════════════════════════════════════════════════════════
    # SL/TP
    # ══════════════════════════════════════════════════════════════════════

    def get_dynamic_sl_tp(self, direction, entry_price: float,
                          atr_val: float = None,
                          position_type: str = "entry") -> tuple:
        """服务器硬止损 = 3.0 x ATR（v1.3），不设 TP（由 check_ema20_exit 主动管理）"""
        if atr_val is None:
            atr_val = self.get_indicator("atr")
        if atr_val is None or atr_val <= 0:
            atr_val = 10.0
        dist = atr_val * self.HARD_SL_ATR
        if direction == OrderType.BUY:
            return round(entry_price - dist, 2), 0
        return round(entry_price + dist, 2), 0

    # ══════════════════════════════════════════════════════════════════════
    # 持仓状态登记
    # ══════════════════════════════════════════════════════════════════════

    def mark_extreme_entry(self, ticket: int | str,
                           entry_signal: Optional[dict] = None) -> None:
        """成交回调：初始化该 ticket 的出场状态（冻结入场快照）"""
        self._last_exit_detail = None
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
            except Exception:
                pass
            if price <= 0:
                return
            atr0 = self.get_indicator("atr")
            adx0 = self.get_indicator("adx")
            self._exit_state[tk] = {
                "entry": price,
                "entry_time": entry_time,
                "peak": price,
                "trough": price,
                "atr0": float(atr0) if atr0 and atr0 > 0 else None,
                "adx_peak": float(adx0) if adx0 and adx0 > 0 else None,
                "partial_done": False,
                "saved_at": time.time(),
            }
            self._flush_state(force=True)
        except Exception as e:
            logger.debug(f"[{self.name}] mark_extreme_entry({ticket}) failed: {e}")

    # ══════════════════════════════════════════════════════════════════════
    # 出场
    # ══════════════════════════════════════════════════════════════════════

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """主动离场（全平）：
        ① ATR trailing（chandelier）：peak - close > 6.0 x ATR（多头）/ 反之空头（v1.3）
        ①b ADX 回落离场（v1.4）：ADX 从持仓峰值回落 ≥ ADX_DROP_EXIT(3) 且逆向 DI 接管 → 当根离场
        ② 最大持仓 96 根 M30（48h）
        ③ 量能退潮（VOLR < 0.7）且 BB 敞口缩窄 → 趋势动能枯竭
        硬止损由服务器 SL 兜底。
        """
        try:
            tk = str(position.ticket)
            st = self._exit_state.get(tk)
            if st is None:
                return False

            is_buy = position.order_type in ("OP_BUY", "BUY")
            price = bid if is_buy else ask
            entry = st.get("entry", 0)
            if entry <= 0:
                return False

            # 更新 peak/trough
            if is_buy:
                if price > st.get("peak", 0):
                    st["peak"] = price
            else:
                if price < st.get("trough", 1e18):
                    st["trough"] = price

            candles = self.candles
            if len(candles) < 3:
                return False

            bar1 = candles[-2]
            close = bar1.close

            atr = self.get_indicator("atr")
            if atr is None or atr <= 0:
                atr = st.get("atr0") or 0.0
            if atr <= 0:
                return False

            # ① ATR trailing（chandelier，宽 trailing 让利润跑）
            if is_buy:
                if st.get("peak", 0) - close > self.TRAIL_ATR * atr:
                    self._fire_exit(tk, "atr_trail")
                    return True
            else:
                if close - st.get("trough", 1e18) > self.TRAIL_ATR * atr:
                    self._fire_exit(tk, "atr_trail")
                    return True

            # ①b ADX 回落离场（v1.4）：ADX 从持仓峰值回落 ≥ ADX_DROP_EXIT 且逆向 DI 接管
            #     → 提前砍真反转，不等 trailing/量退潮。PDI/NDI/ADX 缺失则跳过（FAIL-OPEN）。
            if self.ADX_DROP_EXIT > 0:
                adx_now = self.get_indicator("adx")
                pdi = self.get_indicator("pdi")
                ndi = self.get_indicator("ndi")
                if adx_now is not None and pdi is not None and ndi is not None:
                    adx_now = float(adx_now)
                    peak_adx = st.get("adx_peak")
                    # 更新 ADX 峰值（chandelier 式，只升不降）
                    if peak_adx is None or adx_now > peak_adx:
                        peak_adx = adx_now
                        st["adx_peak"] = adx_now
                    if peak_adx - adx_now >= self.ADX_DROP_EXIT:
                        # 逆向 DI 接管：多单 NDI>PDI / 空单 PDI>NDI
                        reversed_dominant = (
                            (float(ndi) > float(pdi)) if is_buy else (float(pdi) > float(ndi))
                        )
                        if reversed_dominant:
                            self._fire_exit(tk, "adxdrop",
                                            adx_peak=round(peak_adx, 1),
                                            adx_now=round(adx_now, 1),
                                            pdi=round(float(pdi), 1),
                                            ndi=round(float(ndi), 1))
                            return True

            # ② 最大持仓时间
            entry_time = st.get("entry_time", 0)
            if entry_time:
                try:
                    elapsed = time.time() - entry_time
                    if elapsed >= self.MAX_HOLD_BARS * self.BAR_SECONDS:
                        self._fire_exit(tk, "max_hold")
                        return True
                except (ValueError, TypeError, OSError):
                    pass

            # ③ 量能退潮 + BB 敞口缩窄（双满足才走）
            volr = self._volr(candles)
            bb_contract = self._bb_contracting()
            if volr is not None and volr < self.VOLR_LO and bb_contract:
                self._fire_exit(tk, "vol_bb_exit", volr=volr)
                return True

            return False
        except Exception as e:
            logger.warning(f"[{self.name}] check_ema20_exit error "
                           f"ticket={getattr(position, 'ticket', '?')}: {e}")
            return False

    def _fire_exit(self, ticket: str, reason: str, **extra) -> None:
        """统一出场归因 + 状态清理"""
        st = self._exit_state.pop(ticket, None)
        self._last_exit_detail = {
            "exit_type": reason,
            "peak_profit": extra.get("peak_profit"),
            "volr": extra.get("volr"),
        }
        self._flush_state(force=True)
        logger.info(f"[{self.name}] exit ticket={ticket} reason={reason} "
                     f"{extra}")

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """分批出场：v1 关闭（return 0.0），全部由 check_ema20_exit 管理"""
        return 0.0

    def get_adx_data(self) -> Optional[dict]:
        """供 engine Gate 使用"""
        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        if adx is not None:
            return {"adx": float(adx),
                    "pdi": float(pdi) if pdi is not None else None,
                    "ndi": float(ndi) if ndi is not None else None}
        return None

    # ══════════════════════════════════════════════════════════════════════
    # 配置热重载
    # ══════════════════════════════════════════════════════════════════════

    def reload_config(self):
        super().reload_config()
        _coord = _RuntimeConfig().get_coordinator_config()
        self.ADX_MIN = float(_coord.get("deeprunner_adx_min", self.ADX_MIN))
        self.SURGE_MULT = float(_coord.get("deeprunner_surge_mult", self.SURGE_MULT))
        self.VOLR_LO = float(_coord.get("deeprunner_volr_lo", self.VOLR_LO))
        self.TRAIL_ATR = float(_coord.get("deeprunner_trail_atr", self.TRAIL_ATR))
        self.HARD_SL_ATR = float(_coord.get("deeprunner_hard_sl_atr", self.HARD_SL_ATR))
        self.MAX_HOLD_BARS = int(_coord.get("deeprunner_max_hold_bars", self.MAX_HOLD_BARS))
        self.ADX_DROP_EXIT = float(_coord.get("deeprunner_adx_drop_exit", self.ADX_DROP_EXIT))
        logger.info(f"[{self.name}] config reloaded: adx_min={self.ADX_MIN} "
                    f"surge_mult={self.SURGE_MULT} volr_lo={self.VOLR_LO} "
                    f"trail_atr={self.TRAIL_ATR} hard_sl={self.HARD_SL_ATR} "
                    f"max_hold={self.MAX_HOLD_BARS} adx_drop={self.ADX_DROP_EXIT}")

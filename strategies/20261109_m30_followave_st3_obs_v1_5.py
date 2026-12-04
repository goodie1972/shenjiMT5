"""
m30_followave_st3_obs — M30 Stoch+BBI+BB 趋势跟踪策略 v1.5（ADX 上限 45）
============================================================================================
v1.5 入场质量（2026-11-23）：
- ADX 上限 ADX_MAX=45：ADX>45 视作趋势衰竭/极端读数，拒绝入场。
- 依据：research/followave_st3_risk_control_study_2026-11-23.md §三，cap=45 保留 193/224 样本
  （cap=35 只留 125 笔且 PF 反降至 0.77），PF 0.82→0.86；用户裁定取 45。
- 六步换版：新文件名 _v1_5.py，旧 v1.4 移 backup/；magic 661410 沿用。

v1.4 保护层修复（2026-11-18）：
v1.3 入场升级（2026-11-18）：
- ADX_MIN 20→25：全量历史显示 ADX 20-25 区间 5 笔全部亏损（avg -$18），ADX≥25 区间 17 笔胜率 82%、PF=3.50
- 仅改入门槛，magic/出场/其余参数均不变；六步规范：新文件名 v1_3，旧文件移 backup
- E10/E11 版本纪律遵守：版本号升 v1.3，magic 661410 沿用

v1.2 出场改进（2026-11-12）：
- 趋势反转出场改为动态确认窗口：盈利阶段仍用 EXIT_CONFIRM_BARS=3，
  一旦未平仓盈亏转为负值，阈值降至 EXIT_CONFIRM_BARS_LOSS=2，
  加速止损以应对「追高后趋势迅速反转」场景（见 261111003 复盘）
- 其余所有参数、magic、入场规则保持不变
- E10/E11 版本纪律遵守：版本号升级，magic 不变

v1.1 维护修复（2026-11-09，交易逻辑零改动）：
- docstring 首行版本描述与 STRATEGY_VERSION 对齐（原写「v2.2 骨架」导致
  策略中心「说明」与版本标签不一致，契约校验 E11 报 ERROR）；无代码改动。
- magic 661410、入场规则、出场规则、SuperTrend 观测项、全部参数均不变。

v1 改进（2026-11-05，基于 STQQE 研究结论）：
- 🔴 核心：新增经典固定 3.0 倍 SuperTrend 线作为**只读观测指标**（st_classic_os/ts/line）
- 依据：STQQE 研究（organized_docs/06_研究存档/STQQE_回测与多周期验证报告_2026-11-04.md）
  ① M15/H1 任何倍数（2.0~6.0）ST 线 trailing 全为负
  ② M30 仅 3.0~4.0 参数拟合反超（E6 3Y PF 1.626），但归因出场宽度效应，非 ST 线天生更优
  ③ M15/M30 不同向（FollowAve 铁律不通过）→ 不得落地做出场
  ④ 唯一可落地：经典固定 3.0 倍 SuperTrend 注册为 bar1 只读观测指标
- 实现：get_indicator("st_classic_os") / st_classic_ts / st_classic_line（DataFactory v18 已注册）
- 用途：generate_signal 第 8 项自报观测值（adx/di_diff/price_bbi/stoch_cross 后追加 st_classic_3）
- 纪律：**不改动任何出场逻辑**（分批/保本/trail/反转/BB 硬止损全维持 v2.2），仅观测
============================================================================================
v2.2 继承（2026-11-03）：关闭引擎 tick 级保本（PROTECTION_BE_TRIGGER_ATR = 0.0），
       三窗×两入口 6/6 同时不劣，明细见 m30_followave_v2_2.py 文件头
============================================================================================
时间周期：M30
Magic: 661410（新 magic，区分 v2.2 的 661409）
"""
import logging
import time
import json
import os
import threading
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════
# 版本信息与变更日志
# ═══════════════════════════════════════════════════════════════════════════
STRATEGY_VERSION = "v1.5"
STRATEGY_MAGIC = 661410  # 沿用原 magic（STRATEGY_VERSIONING.md 六步换版规范）
STRATEGY_LEGACY_MAGICS: list[int] = []  # 无 legacy magic

STRATEGY_CHANGELOG = [
    {"version": "v1.5", "magic": 661410, "date": "2026-11-23",
     "desc": ("入场质量升级：新增 ADX 上限 ADX_MAX=45，拒绝 ADX>45 的衰竭/极端读数入场。"
              "依据 research/followave_st3_risk_control_study_2026-11-23.md：cap=45 样本 193 笔/PF 0.86 "
              "（无上限 224 笔/PF 0.82），cap=35 仅 125 笔/PF 0.77 反降；用户裁定取 45。"
              "六步换版：新文件名 _v1_5.py，旧 v1.4 移 backup/；magic 661410 沿用，"
              "入场其余条件/出场/保本均不变。")},
    {"version": "v1.4", "magic": 661410, "date": "2026-11-18",
     "desc": ("保护层合规修复：PROTECTION_BE_TRIGGER_ATR 0.0→1.0，恢复引擎 tick 级保本。"
              "v1.3 从 v2.2 继承的 0.0 关闭决定缺乏针对 st3_obs 自身的独立回测支撑；"
              "全局默认 1.0×ATR 已在 m15_followave v2.5 验证有效（PF 领先）。"
              "入场门槛 ADX_MIN=25 / PARTIAL_TP_ATR=2.0 / TRAIL_ATR=2.5 均不变。"
              "六步换版：新文件名 _v1_4.py，旧文件移 backup/。"
              "magic 沿用 661410。")},
    {"version": "v1.3", "magic": 661410, "date": "2026-11-18",
     "desc": ("入场门槛升级：ADX_MIN 20→25，拒绝 ADX 20-25「死亡带」入场。"
              "全量历史显示该区间 5 笔全部亏损（avg -$18.3），ADX≥25 则胜率 82%/PF=3.50；"
              "六步换版：新文件名 _v1_3.py，旧文件移 backup/。magic/出场均不变")},
    {"version": "v1.2", "magic": 661410, "date": "2026-11-12",
     "desc": ("趋势反转出场改为动态确认窗口：盈利阶段仍用 EXIT_CONFIRM_BARS=3，"
              "一旦未平仓盈亏转为负值（close 越过 entry），阈值降至 "
              "EXIT_CONFIRM_BARS_LOSS=2，加速离场。"
              "基于 261111003 复盘：该笔在 peak +$7.76 后横盘 ~4h，"
              "亏损后仍等满 3 根才触发 trend_reversal，多亏 $10.4；"
              "改用 2 根即可提前约 30min 出场。其余参数/magic/入场均不变。")},
    {"version": "v1.1", "magic": 661410, "date": "2026-11-09",
     "desc": ("维护修复，交易逻辑零改动：docstring 首行原写「v2.2 骨架」，"
              "与 STRATEGY_VERSION=v1 不一致，导致策略中心说明与版本标签错位、"
              "契约校验 E11 报 ERROR；改为标明 v1.1 并与版本常量对齐。"
              "magic / 入场规则 / 出场规则 / SuperTrend 只读观测 / 全部参数均不变。")},
    {"version": "v1", "magic": 661410, "date": "2026-11-05",
     "desc": ("基于 STQQE 研究结论：新增经典固定 3.0 倍 SuperTrend 线作为**只读观测指标**。"
              "get_indicator('st_classic_os/ts/line') 在 generate_signal 第 8 项自报观测值，"
              "不改动任何出场逻辑（分批/保本/trail/反转/BB 硬止损全维持 v2.2）。"
              "依据：M15/H1 任何倍数 ST trailing 全负；M30 仅 3.0~4.0 参数拟合反超且为出场宽度效应；"
              "M15/M30 不同向→不得落地做出场；唯一可落地＝3.0 倍 ST 只读观测。")},
]


class M30FollowAveST3ObsStrategy(BaseStrategy):
    """M30 FollowAve v1.5 — Stoch+BBI+BB 趋势跟踪（ADX 上限 45 + 经典 3.0 倍 ST 只读观测）"""

    name = "m30_followave_st3_obs_v1"
    default_timeframe = "M30"
    TIMEFRAME = "M30"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ── 参数（继承 v2.2）──
    DI_GATE = 2
    EXIT_CONFIRM_BARS = 3           # 盈利阶段趋势反转确认窗
    EXIT_CONFIRM_BARS_LOSS = 2      # 转亏后加速：仅需 2 根即可触发趋势反转出场
    TRAIL_ATR = 2.5

    # ── 市场状态门禁（继承 v1.8；v1.3 上调至 25，拒绝 ADX 20-25 死亡带）──
    ADX_MIN = 25     # v1.3: 20→25；ADX 20-25 区间全样本 5笔/0胜/-$91，不可交易
    ADX_MAX = 45     # v1.5: 新增上限；ADX>45 为衰竭/极端读数，回测 cap=45 PF 0.86 > 无上限 0.82

    # ── 分批止盈（继承 v2.2）──
    PARTIAL_TP_ATR = 2.0
    PARTIAL_TP_FRAC = 0.50
    PARTIAL_TP_MIN_LOTS = 1

    # ── 分批后余仓出场参数（继承 v2.2）──
    PARTIAL_TRAIL_ATR = 1.5
    PARTIAL_BE_ENABLED = True

    # ── 引擎保护层档位（继承 v2.2）──
    PROTECTION_BE_TRIGGER_ATR = 1.0  # v1.4: 0.0→1.0 恢复引擎 tick 级保本（策略无独立 BE 证据）

    # ── Stoch ──
    STOCH_K_OVERBOUGHT = 80
    STOCH_K_OVERSOLD = 20
    STOCH_EXIT_OVERBOUGHT = 80
    STOCH_EXIT_OVERSOLD = 20

    # ── BB 触碰容差 ──
    BB_EXTREME_TOLERANCE = 3

    # ── 风控 ──
    FIXED_LOTS = 0.01
    MAX_SLIPPAGE = 30

    # ── v1.7 出场状态持久化（继承 v2.2）──
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 48 * 3600
    STATE_MAX_TICKETS = 50

    # 禁用 BaseStrategy 的默认出场（继承 v2.2）
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._exit_state: dict = {}
        self._last_exit_detail: Optional[dict] = None
        self._state_lock = threading.Lock()
        self._last_flush_ts = 0.0
        self._state_warned = False
        self._load_state()

    # ─────────────── v1.7 出场状态持久化（继承 v2.2）───────────────

    def _state_path(self) -> str:
        return os.path.join(self.STATE_DIR, f"{self.name}_exit_state.json")

    def _load_state(self):
        path = self._state_path()
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = time.time()
            restored = {}
            for ticket, state in data.items():
                saved_at = state.get("saved_at", 0)
                if now - saved_at < self.STATE_MAX_AGE:
                    restored[ticket] = state
            if restored:
                self._exit_state = restored
                logger.info(f"[{self.name}] 恢复出场状态 {len(restored)} 个 ticket（v1.7 持久化）")
        except Exception as e:
            logger.warning(f"[{self.name}] 加载出场状态失败：{e}")

    def _flush_state(self, force: bool = False):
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
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._exit_state, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            self._last_flush_ts = now

    # ─────────────── 辅助（继承 v2.2）───────────────

    def _get_bb(self) -> Optional[dict]:
        bb = self.get_indicator("bb")
        if isinstance(bb, dict) and "mid" in bb:
            return bb
        return None

    def _compute_stoch_completed(self) -> Optional[tuple]:
        st = self.get_indicator("stoch_5_3_3")
        if not st:
            return None
        k = st.get("k")
        d = st.get("d")
        k_prev = self.get_indicator("stoch_k_prev")
        d_prev = self.get_indicator("stoch_d_prev")
        if None in (k, d, k_prev, d_prev):
            return None
        return float(k), float(d), float(k_prev), float(d_prev)

    # ─────────────── 入场逻辑（v2.2 骨架 + ST 观测）───────────────

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 30:
            return None

        completed = candles[-2]
        close = completed.close
        bbi = self.get_indicator("bbi")
        bb = self._get_bb()
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        adx = self.get_indicator("adx")

        if any(v is None for v in [bbi, pdi, ndi, bb, adx]):
            return None

        # ADX 市场状态门禁（v1.5：下限 + 上限）
        if not (self.ADX_MIN <= adx <= self.ADX_MAX):
            logger.info(f"[{self.name}] ADX={adx:.1f} 不在交易区间 "
                        f"[{self.ADX_MIN},{self.ADX_MAX}]，跳过")
            return None

        stoch_vals = self._compute_stoch_completed()
        if stoch_vals is None:
            return None
        stoch_k, stoch_d, stoch_k_prev, stoch_d_prev = stoch_vals

        bb_mid = bb.get("mid", 0)

        # ±DI 门禁
        di_diff = abs(pdi - ndi)
        if di_diff <= self.DI_GATE:
            return None

        # ── 新增：经典 3.0 倍 ST 只读观测（bar1）──
        st_os = self.get_indicator("st_classic_os")
        st_ts = self.get_indicator("st_classic_ts")
        st_line = self.get_indicator("st_classic_line")
        st_obs = {
            "st_os": int(st_os) if st_os is not None else None,
            "st_ts": round(st_ts, 2) if st_ts is not None else None,
            "st_line": round(st_line, 2) if st_line is not None else None,
        }

        # ── 多头 ──
        if pdi > ndi:
            golden_cross = (stoch_k > stoch_d and stoch_k_prev <= stoch_d_prev)
            if close > bbi and golden_cross and stoch_k < self.STOCH_K_OVERBOUGHT and close >= bb_mid:
                logger.info(f"[{self.name}] 信号做多：ADX={adx:.1f} +DI={pdi:.1f} > -DI={ndi:.1f} "
                            f"BBI={bbi:.2f} StochK={stoch_k:.1f} close={close:.2f} "
                            f"ST3_os={st_obs['st_os']}")
                return (OrderType.BUY, 1, 0, ["FOLLOWAVE-ST3-LONG"], [], {
                    "bbi": round(bbi, 2), "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
                    "pdi": round(pdi, 1), "ndi": round(ndi, 1), "bb_mid": round(bb_mid, 2),
                    "adx": round(adx, 1), "st_obs": st_obs
                }, None, {
                    "long": [
                        self.gate("adx_band", "ADX 趋势区间", value=round(adx, 1),
                                  threshold=f"[{self.ADX_MIN},{self.ADX_MAX}]",
                                  desc=f"ADX ∈ [{self.ADX_MIN},{self.ADX_MAX}] 才入场",
                                  pass_=self.ADX_MIN <= adx <= self.ADX_MAX),
                        self.gate("di_diff", "±DI 动能差", value=round(di_diff, 1),
                                  threshold=self.DI_GATE,
                                  desc=f"±DI 绝对差须大于 {self.DI_GATE}", pass_=di_diff > self.DI_GATE),
                        self.gate("price_bbi", "收盘 vs BBI", value=round(close, 2),
                                  threshold=round(bbi, 2),
                                  desc="多头须收在 BBI 之上", pass_=close > bbi),
                        self.gate("stoch_cross", "Stoch %K vs %D", value=round(stoch_k, 1),
                                  threshold=round(stoch_d, 1),
                                  desc=f"金叉且 K<{self.STOCH_K_OVERBOUGHT}；收盘须 ≥ BB 中轨",
                                  pass_=golden_cross and stoch_k < self.STOCH_K_OVERBOUGHT
                                  and close >= bb_mid),
                        self.gate("st_classic_3", "经典 3.0 倍 ST 观测", value=st_obs,
                                  threshold=None,
                                  desc="只读观测：ST 方向/线值/显示线（bar1）", pass_=True),
                    ],
                    "short": [],
                })

        # ── 空头 ──
        else:
            death_cross = (stoch_k < stoch_d and stoch_k_prev >= stoch_d_prev)
            if close < bbi and death_cross and stoch_k > self.STOCH_K_OVERSOLD and close <= bb_mid:
                logger.info(f"[{self.name}] 信号做空：ADX={adx:.1f} -DI={ndi:.1f} > +DI={pdi:.1f} "
                            f"BBI={bbi:.2f} StochK={stoch_k:.1f} close={close:.2f} "
                            f"ST3_os={st_obs['st_os']}")
                return (OrderType.SELL, 0, 1, [], ["FOLLOWAVE-ST3-SHORT"], {
                    "bbi": round(bbi, 2), "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
                    "pdi": round(pdi, 1), "ndi": round(ndi, 1), "bb_mid": round(bb_mid, 2),
                    "adx": round(adx, 1), "st_obs": st_obs
                }, None, {
                    "long": [],
                    "short": [
                        self.gate("adx_band", "ADX 趋势区间", value=round(adx, 1),
                                  threshold=f"[{self.ADX_MIN},{self.ADX_MAX}]",
                                  desc=f"ADX ∈ [{self.ADX_MIN},{self.ADX_MAX}] 才入场",
                                  pass_=self.ADX_MIN <= adx <= self.ADX_MAX),
                        self.gate("di_diff", "±DI 动能差", value=round(di_diff, 1),
                                  threshold=self.DI_GATE,
                                  desc="-DI 强于 +DI 且绝对差须大于门槛", pass_=di_diff > self.DI_GATE),
                        self.gate("price_bbi", "收盘 vs BBI", value=round(close, 2),
                                  threshold=round(bbi, 2),
                                  desc="空头须收在 BBI 之下", pass_=close < bbi),
                        self.gate("stoch_cross", "Stoch %K vs %D", value=round(stoch_k, 1),
                                  threshold=round(stoch_d, 1),
                                  desc=f"死叉且 K>{self.STOCH_K_OVERSOLD}；收盘须 ≤ BB 中轨",
                                  pass_=death_cross and stoch_k > self.STOCH_K_OVERSOLD
                                  and close <= bb_mid),
                        self.gate("st_classic_3", "经典 3.0 倍 ST 观测", value=st_obs,
                                  threshold=None,
                                  desc="只读观测：ST 方向/线值/显示线（bar1）", pass_=True),
                    ],
                })

        return None

    # ─────────────── SL/TP（继承 v2.2）───────────────

    def get_dynamic_sl_tp(self, direction: str, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if atr_val <= 0:
            atr_val = 10.0
        stop_dist = max(atr_val * 3.0, 30.0)
        if direction == OrderType.BUY:
            return round(entry_price - stop_dist, 2), 0
        else:
            return round(entry_price + stop_dist, 2), 0

    # ─────────────── 出场逻辑（继承 v2.2，零改动）───────────────

    def mark_extreme_entry(self, ticket: int | str):
        self._last_exit_detail = None
        if str(ticket) in self._exit_state:
            return
        self._exit_state[str(ticket)] = {
            "exit_count": 0,
            "trail_peak": None,
            "last_bar_time": None,
            "touched_bb_extreme": False,
            "partial_done": False,
            "partial_atr": self.get_indicator("atr"),
            "saved_at": time.time(),
        }
        self._flush_state(force=True)

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._exit_state.get(ticket)
        if state is None or state.get("partial_done"):
            return 0.0

        candles = self.candles
        if not candles or len(candles) < 3:
            return 0.0
        close = candles[-2].close

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        entry = getattr(position, 'open_price', None)
        if not entry or entry <= 0:
            return 0.0

        if float(getattr(position, 'volume', 0) or 0) < 0.01 * self.PARTIAL_TP_MIN_LOTS:
            return 0.0

        atr = state.get("partial_atr")
        if atr is None or atr <= 0:
            atr = self.get_indicator("atr")
            if atr is None or atr <= 0:
                return 0.0
            state["partial_atr"] = atr

        dist = self.PARTIAL_TP_ATR * atr
        reached = (close - entry) >= dist if is_buy else (entry - close) >= dist
        if not reached:
            return 0.0

        state["partial_done"] = True
        self._flush_state(force=True)
        logger.info(f"[{self.name}] 分批止盈 {self.PARTIAL_TP_FRAC * 100:.0f}% "
                    f"{'LONG' if is_buy else 'SHORT'}: entry={entry:.2f} close={close:.2f}")
        return self.PARTIAL_TP_FRAC

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._exit_state.get(ticket)
        if state is None:
            return False

        candles = self.candles
        if not candles or len(candles) < 3:
            return False

        completed = candles[-2]
        completed_time = completed.time
        close = completed.close
        high = completed.high
        low = completed.low

        if state.get("last_bar_time") == completed_time:
            return False

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        entry = getattr(position, 'open_price', None)

        bbi = self.get_indicator("bbi")
        bb = self._get_bb()
        if bbi is None or bb is None:
            return False

        bb_bot = bb.get("lower", 0)
        bb_top = bb.get("upper", 0)
        atr_val = self.get_indicator("atr") or 10.0
        bbi_dir = self.get_indicator("bb_mid_direction") or "flat"
        stoch_vals = self._compute_stoch_completed()

        state["last_bar_time"] = completed_time
        partial_done = state.get("partial_done", False)
        trail_mult = self.PARTIAL_TRAIL_ATR if partial_done else self.TRAIL_ATR
        be_enabled = self.PARTIAL_BE_ENABLED and partial_done

        if is_buy:
            if state["trail_peak"] is None or high > state["trail_peak"]:
                state["trail_peak"] = high
                self._flush_state(force=True)

            if high >= bb_top - self.BB_EXTREME_TOLERANCE:
                state["touched_bb_extreme"] = True

            if state["touched_bb_extreme"] and stoch_vals is not None:
                k_curr, d_curr, k_prev, d_prev = stoch_vals
                if k_curr < d_curr and k_prev >= d_prev and k_curr > self.STOCH_EXIT_OVERBOUGHT:
                    logger.info(f"[{self.name}] 超买死叉止盈 LONG: StochK={k_curr:.1f}")
                    self._last_exit_detail = {
                        "exit_type": "stoch_cross_tp", "side": "LONG",
                        "k": round(k_curr, 2), "d": round(d_curr, 2),
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)
                    return True

            if close < bbi and bbi_dir == "down":
                # Tighter confirmation window once underwater — accelerates exit
                _loss_threshold = (
                    self.EXIT_CONFIRM_BARS_LOSS
                    if entry and float(entry) > close
                    else self.EXIT_CONFIRM_BARS
                )
                state["exit_count"] += 1
                if state["exit_count"] >= _loss_threshold:
                    logger.info(f"[{self.name}] 趋势反转 LONG: close={close:.2f} < BBI={bbi:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "trend_reversal", "side": "LONG",
                        "close": round(close, 2), "bbi": round(bbi, 2),
                        "bars": state["exit_count"],
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)
                    return True
            else:
                state["exit_count"] = 0

            if close < bb_bot:
                logger.info(f"[{self.name}] BB 硬止损 LONG: close={close:.2f} < BB 下轨={bb_bot:.2f}")
                self._last_exit_detail = {
                    "exit_type": "bb_hard_stop", "side": "LONG",
                    "close": round(close, 2), "bb": round(bb_bot, 2),
                    "partial": bool(partial_done)}
                self._flush_state(force=True)
                return True

            if be_enabled and entry is not None and entry > 0 and close <= entry:
                logger.info(f"[{self.name}] 保本止损 BE LONG: close={close:.2f} ≤ entry={entry:.2f}")
                self._last_exit_detail = {
                    "exit_type": "breakeven_stop", "side": "LONG",
                    "close": round(close, 2), "entry": round(entry, 2),
                    "partial": bool(partial_done)}
                self._flush_state(force=True)
                return True

            if trail_mult > 0 and state["trail_peak"] is not None:
                trail_stop = state["trail_peak"] - trail_mult * atr_val
                if close < trail_stop:
                    logger.info(f"[{self.name}] Trailing LONG ({'余仓' if partial_done else '全仓'})")
                    self._last_exit_detail = {
                        "exit_type": "trail_stop", "side": "LONG",
                        "close": round(close, 2), "peak": round(state["trail_peak"], 2),
                        "atr": round(atr_val, 2), "mult": trail_mult,
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)
                    return True

        else:  # SHORT
            if state["trail_peak"] is None or low < state["trail_peak"]:
                state["trail_peak"] = low
                self._flush_state(force=True)

            if low <= bb_bot + self.BB_EXTREME_TOLERANCE:
                state["touched_bb_extreme"] = True

            if state["touched_bb_extreme"] and stoch_vals is not None:
                k_curr, d_curr, k_prev, d_prev = stoch_vals
                if k_curr > d_curr and k_prev <= d_prev and k_curr < self.STOCH_EXIT_OVERSOLD:
                    logger.info(f"[{self.name}] 超卖金叉止盈 SHORT: StochK={k_curr:.1f}")
                    self._last_exit_detail = {
                        "exit_type": "stoch_cross_tp", "side": "SHORT",
                        "k": round(k_curr, 2), "d": round(d_curr, 2),
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)
                    return True

            if close > bbi and bbi_dir == "up":
                # Tighter confirmation window once underwater — accelerates exit
                _loss_threshold = (
                    self.EXIT_CONFIRM_BARS_LOSS
                    if entry and float(entry) < close
                    else self.EXIT_CONFIRM_BARS
                )
                state["exit_count"] += 1
                if state["exit_count"] >= _loss_threshold:
                    logger.info(f"[{self.name}] 趋势反转 SHORT: close={close:.2f} > BBI={bbi:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "trend_reversal", "side": "SHORT",
                        "close": round(close, 2), "bbi": round(bbi, 2),
                        "bars": state["exit_count"],
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)
                    return True
            else:
                state["exit_count"] = 0

            if close > bb_top:
                logger.info(f"[{self.name}] BB 硬止损 SHORT: close={close:.2f} > BB 上轨={bb_top:.2f}")
                self._last_exit_detail = {
                    "exit_type": "bb_hard_stop", "side": "SHORT",
                    "close": round(close, 2), "bb": round(bb_top, 2),
                    "partial": bool(partial_done)}
                self._flush_state(force=True)
                return True

            if be_enabled and entry is not None and entry > 0 and close >= entry:
                logger.info(f"[{self.name}] 保本止损 BE SHORT: close={close:.2f} ≥ entry={entry:.2f}")
                self._last_exit_detail = {
                    "exit_type": "breakeven_stop", "side": "SHORT",
                    "close": round(close, 2), "entry": round(entry, 2),
                    "partial": bool(partial_done)}
                self._flush_state(force=True)
                return True

            if trail_mult > 0 and state["trail_peak"] is not None:
                trail_stop = state["trail_peak"] + trail_mult * atr_val
                if close > trail_stop:
                    logger.info(f"[{self.name}] Trailing SHORT ({'余仓' if partial_done else '全仓'})")
                    self._last_exit_detail = {
                        "exit_type": "trail_stop", "side": "SHORT",
                        "close": round(close, 2), "peak": round(state["trail_peak"], 2),
                        "atr": round(atr_val, 2), "mult": trail_mult,
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)
                    return True

        return False


# 兼容旧类名
FollowAveStrategy = M30FollowAveST3ObsStrategy
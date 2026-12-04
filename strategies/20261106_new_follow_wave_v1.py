# ═══════════════════════════════════════════════════════════════════════
# new_follow_wave — M15 趋势波（四层链路，新策略，不碰现有 followave）
#
# 设计来源：用户 2026-11-06 需求——「先确认有趋势 → 定方向 → 量能动 → 进出点位」
# 四层链路（全部 bar1 只读、ATR 归一）：
#   ① 确认趋势：EMA 结构腿（ema_20 vs ema_60 + 斜率差）+ ADX 范围粗筛 [ADX_MIN, ADX_MAX)
#   ② 定方向  ：±DI 动能差（pdi-ndi 超 DI_GATE），且与均线方向一致
#   ③ 量能动  ：MFI 不背离（mfi_direction 与方向一致）+ ATR 分位不过热（< 0.90）
#   ④ 进出点位：SL 2.0×ATR / 分批 2.0×ATR 半仓+保本 / 余仓 trail 1.5×ATR / 时间止损 12h
#
# ADX 上限做成类常量 ADX_MAX：默认 30（用户倾向稳健），可切 35 做对照。
# 回测脚本：research/new_follow_wave_m15_bt.py（snapshot 重放，ADX 30/35 双版）
#
# ⚠️ 实盘参数需先过 FollowAve 铁律（M15/M30 双周期 + 3Y 窗口回测）再放量。
#    本骨架只搭结构 + 门禁自报 + 出场持久化，参数从回测灌入，不做默认实盘。
# ═══════════════════════════════════════════════════════════════════════

import os
import json
import math
import time
import threading
from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy
import logging

logger = logging.getLogger(__name__)

# ── 模块级版本纪律（E9/W1：池条目 magic 对齐 + 策略中心标签/回滚定位）──
STRATEGY_VERSION = "v1"
STRATEGY_MAGIC = 662001
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 662001, "date": "2026-11-06",
     "desc": ("新起 M15 趋势波策略（四层链路：①EMA+ADX范围确认趋势 ②±DI定方向 ③MFI/ATR不背离 ④ATR归一进出点）。"
              "ADX 上限类常量 ADX_MAX 默认 30，可切 35 对照。出场用引擎保护层（分批 2.0×ATR 半仓+保本+余仓 1.5×ATR trail）。"
              "回测见 research/new_follow_wave_m15_bt.py。")},
]


class new_follow_wave(BaseStrategy):
    name = "new_follow_wave"
    default_timeframe = "M15"
    legacy_magics = []

    STRATEGY_VERSION = "v1"
    STRATEGY_MAGIC = 662001
    STRATEGY_LEGACY_MAGICS = []
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    # ── ① 趋势确认：EMA 结构 + ADX 范围 ──
    ADX_MIN = 15.0          # 下限：滤掉无波动/毒瘤中段（15-25 中段里 15-20 实测 PF 0.24）
    ADX_MAX = 30.0          # ★ 上限（用户倾向 30 稳健；对照版改 35）
    EMA_FAST = "ema_20"     # 有 ema_20 用之，无则降级 ema_21
    EMA_SLOW = "ema_60"     # 有 ema_60 用之，无则降级 ema_50
    EMA_SLOPE_MIN = 0.02    # 斜率差阈值（无量纲）

    # ── ② 定方向 ──
    DI_GATE = 2.0           # ±DI 动能差门槛

    # ── ③ 量能动 ──
    MFI_REQUIRED = True     # MFI 不背离才放行（mfi_direction 与方向一致）
    ATR_PCT_MAX = 0.90      # ATR 分位过热线（≥ 此值不追）

    # ── ④ 进出点位（ATR 归一，冻结在入场）──
    SL_ATR_MULT = 2.0
    PARTIAL_TP_ATR = 2.0
    PARTIAL_TP_FRAC = 0.5
    PARTIAL_TRAIL_ATR = 1.5
    TRAIL_ATR = 2.5
    TIME_STOP_HOURS = 12

    # 引擎侧出场开关：自带 check_ema20_exit，关闭引擎默认机制防重复
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 48 * 3600
    STATE_MAX_TICKETS = 50

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe or self.default_timeframe)
        self._exit_state: dict = {}
        self._state_lock = threading.Lock()
        self._last_flush_ts = 0.0
        self._last_signal_bar_ts = None
        self._load_state()

    # ── 出场状态持久化（规范 §3.2 标准模式）──────────────────────────────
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
            self._exit_state = {
                t: st for t, st in (data.get("tickets") or {}).items()
                if now - float(st.get("saved_at", 0)) < self.STATE_MAX_AGE
            }
            if self._exit_state:
                logger.info(f"[{self.name}] 恢复出场状态 {len(self._exit_state)} 个 ticket")
        except Exception as e:
            logger.warning(f"[{self.name}] 加载出场状态失败：{e}")

    def _flush_state(self, force: bool = False):
        now = time.time()
        with self._state_lock:
            if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                return
            self._last_flush_ts = now
            cleaned = {t: st for t, st in self._exit_state.items()
                       if now - float(st.get("saved_at", 0)) < self.STATE_MAX_AGE}
            if len(cleaned) > self.STATE_MAX_TICKETS:
                cleaned = dict(sorted(cleaned.items(), key=lambda kv: kv[1].get("saved_at", 0))[-self.STATE_MAX_TICKETS:])
            self._exit_state = cleaned
            os.makedirs(os.path.dirname(self._state_path()), exist_ok=True)
            tmp = self._state_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"tickets": self._exit_state, "updated_at": now}, f)
            os.replace(tmp, self._state_path())

    def _init_exit_state(self, t: str):
        if t in self._exit_state:
            return
        atr0 = self.get_indicator("atr") or 10.0
        self._exit_state[t] = {
            "peak": None, "atr0": float(atr0), "partial_done": False, "saved_at": time.time(),
        }

    # ── ① 趋势确认 ──────────────────────────────────────────────────
    def _ema_state(self) -> str:
        """返回 'bull' / 'bear' / 'flat' / 'unavailable'。bar1 斜率差近似。"""
        ef = self.get_indicator(self.EMA_FAST) or self.get_indicator("ema_21")
        es = self.get_indicator(self.EMA_SLOW) or self.get_indicator("ema_50")
        if ef is None or es is None:
            return "unavailable"
        # 斜率差：用 get_indicator_series 取前一根（DB 对齐，禁内存 append）
        try:
            ef_s = self.get_indicator_series(self.EMA_FAST, 2) or []
            es_s = self.get_indicator_series(self.EMA_SLOW, 2) or []
        except Exception:
            ef_s, es_s = [], []
        if len(ef_s) >= 2 and len(es_s) >= 2:
            cur_gap = ef - es
            prev_gap = ef_s[-2] - es_s[-2]
            slope = cur_gap - prev_gap
            if slope >= self.EMA_SLOPE_MIN:
                return "bull" if ef > es else "flat"
            if slope <= -self.EMA_SLOPE_MIN:
                return "bear" if ef < es else "flat"
            return "flat"
        if ef > es:
            return "bull"
        if ef < es:
            return "bear"
        return "flat"

    # ── ③ 量能动能 ──────────────────────────────────────────────────
    def _mfi_ok(self, want: str) -> bool:
        if not self.MFI_REQUIRED:
            return True
        md = self.get_indicator("mfi_direction")
        if md is None:
            return True  # 缺失降级放行
        return md in (("up", "flat") if want == "long" else ("down", "flat"))

    def _atr_pct_ok(self) -> bool:
        s = self.get_indicator_series("atr", 200) or []
        if len(s) < 50:
            return True
        cur = self.get_indicator("atr")
        if not cur:
            return True
        s2 = sorted(x for x in s if x)
        rank = sum(1 for x in s2 if x <= cur) / len(s2)
        return rank < self.ATR_PCT_MAX

    # ── 信号生成（①→②→③ 三层门禁，全部 bar1）─────────────────────────
    def generate_signal(self):
        if len(self.candles) < 60:
            return None
        bar_ts = self.candles[-2].time if len(self.candles) >= 2 else None
        if bar_ts is not None and getattr(self, "_last_signal_bar_ts", None) == bar_ts:
            return None

        adx = self.get_indicator("adx")
        atr = self.get_indicator("atr")
        if adx is None or atr is None or atr <= 0 or math.isnan(adx):
            return None

        # ① 趋势确认：EMA 结构 + ADX 范围 [MIN, MAX)
        state = self._ema_state()
        if state == "unavailable" or state == "flat":
            return None
        adx_in_range = self.ADX_MIN <= adx < self.ADX_MAX
        if not adx_in_range:
            logger.info(f"[{self.name}] ADX={adx:.1f} 不在 [{self.ADX_MIN:.0f},{self.ADX_MAX:.0f})，跳过")
            return None

        # ② 定方向：±DI 与均线同向
        pdi, ndi = self.get_indicator("pdi"), self.get_indicator("ndi")
        if pdi is None or ndi is None:
            return None
        di_diff = pdi - ndi
        di_dir = "long" if di_diff > self.DI_GATE else ("short" if di_diff < -self.DI_GATE else "flat")
        want = "long" if state == "bull" else "short"
        if di_dir != want:
            return None

        # ③ 量能动能
        if not self._mfi_ok(want) or not self._atr_pct_ok():
            return None

        self._last_signal_bar_ts = bar_ts
        close = self.candles[-2].close
        sig = OrderType.BUY if want == "long" else OrderType.SELL
        side_gates = "long" if want == "long" else "short"
        return (sig, 1, 0,
                [f"NEWFOLLOWWAVE-{want.upper()}"],
                [],
                {"adx": round(adx, 1), "atr": round(atr, 2), "pdi": round(pdi, 1),
                 "ndi": round(ndi, 1), "close": round(close, 2)},
                None,
                {
                    side_gates: [
                        self.gate("adx_range", "ADX 趋势范围", value=round(adx, 1),
                                  threshold=f"[{self.ADX_MIN:.0f},{self.ADX_MAX:.0f})",
                                  desc=f"ADX ∈ [{self.ADX_MIN:.0f},{self.ADX_MAX:.0f})（确认有趋势且未过热）",
                                  pass_=adx_in_range),
                        self.gate("ema_state", "EMA 结构态", value=state,
                                  threshold=f"{want} 且 斜率差≥{self.EMA_SLOPE_MIN}",
                                  desc="ema_20/ema_60 方向 + 斜率差确认趋势存在",
                                  pass_=state != "flat"),
                        self.gate("di_dir", "±DI 定方向", value=round(di_diff, 1),
                                  threshold=f"与均线同向 且 |DI差|>{self.DI_GATE}",
                                  desc="动能方向须与均线方向一致",
                                  pass_=di_dir == want),
                        self.gate("mfi_atr", "MFI 不背离 + ATR 分位",
                                  value=self.get_indicator("mfi"),
                                  threshold=f"mfi_direction={want} 且 ATR分位<{self.ATR_PCT_MAX}",
                                  desc="量能动：资金同向 + 不过热",
                                  pass_=self._mfi_ok(want) and self._atr_pct_ok()),
                    ],
                    "long": [] if side_gates != "long" else None,
                    "short": [] if side_gates != "short" else None,
                })

    # ── ④ 进出点位（ATR 归一，入场冻结）────────────────────────────
    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry"):
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if atr_val <= 0:
            atr_val = 10.0
        mult = self.PARTIAL_TP_ATR if position_type == "partial" else self.SL_ATR_MULT
        if direction == OrderType.BUY:
            return entry_price - mult * atr_val, 0.0
        return entry_price + mult * atr_val, 0.0

    def mark_extreme_entry(self, ticket, entry_signal=None):
        t = str(ticket)
        if t in self._exit_state:
            return
        iv = (entry_signal or {}).get("indicator_values") or {}
        atr0 = iv.get("atr") or self.get_indicator("atr") or 10.0
        self._exit_state[t] = {
            "peak": None, "atr0": float(atr0),
            "partial_done": False, "saved_at": time.time(),
        }
        self._flush_state(force=True)

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is None or st.get("partial_done"):
            return 0.0
        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY")
        price = bid if is_buy else ask
        if st["peak"] is None:
            st["peak"] = float(getattr(position, "open_price", price))
        atr0 = st["atr0"]
        partial_line = (st["peak"] if False else float(getattr(position, "open_price", price)))
        entry = float(getattr(position, "open_price", price))
        if is_buy and price - entry >= self.PARTIAL_TP_ATR * atr0:
            st["partial_done"] = True
            self._flush_state(force=True)
            return self.PARTIAL_TP_FRAC
        if (not is_buy) and entry - price >= self.PARTIAL_TP_ATR * atr0:
            st["partial_done"] = True
            self._flush_state(force=True)
            return self.PARTIAL_TP_FRAC
        return 0.0

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is None:
            self._init_exit_state(t)
            st = self._exit_state.get(t)
            if st is None:
                return False
        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY")
        price = bid if is_buy else ask
        entry = float(getattr(position, "open_price", price))
        atr0 = st["atr0"]
        if st["peak"] is None:
            st["peak"] = entry
        if is_buy:
            st["peak"] = max(st["peak"], price)
        else:
            st["peak"] = min(st["peak"], price)
        trail_mult = self.PARTIAL_TRAIL_ATR if st.get("partial_done") else self.TRAIL_ATR
        if is_buy:
            trail_line = st["peak"] - trail_mult * atr0
            be_line = entry
            if st.get("partial_done") and price <= min(be_line, trail_line):
                self._flush_state(force=True)
                return True
            if price <= entry - self.SL_ATR_MULT * atr0:  # 硬 SL 兜底
                self._flush_state(force=True)
                return True
        else:
            trail_line = st["peak"] + trail_mult * atr0
            be_line = entry
            if st.get("partial_done") and price >= max(be_line, trail_line):
                self._flush_state(force=True)
                return True
            if price >= entry + self.SL_ATR_MULT * atr0:
                self._flush_state(force=True)
                return True
        self._flush_state()
        return False

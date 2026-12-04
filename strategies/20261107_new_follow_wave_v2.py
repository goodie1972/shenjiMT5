# ═══════════════════════════════════════════════════════════════════════
# new_follow_wave v2 — M15 趋势波（五层链路，新策略，不碰现有 followave）
#
# 设计来源：用户 2026-11-06/07 需求——「先确认有趋势 → 定方向 → 量能动 → 进出点位」，
#           并钉死因果方向：**结构定性独立判 regime，不能用 ema20>ema60 反推"是趋势市"**。
#
# 五层链路（全部 bar1 只读、ATR 归一，与回测 research/new_follow_wave_m15_bt.py 同口径）：
#   ① 结构定性（regime 腿，第 1 层，独立于 ADX/EMA）：
#      HH+HL（最近 SW 根 high 抬高 + low 抬高）= 多头结构
#      LH+LL（high 降低 + low 降低）= 空头结构；否则震荡/转换，不交易
#      数据源 get_bar1_series("high"/"low", 2*SW)，末项 = bar1，无未来函数
#   ② ADX 油门：ADX ∈ [15, 25) —— 只做强度过滤，不定方向、不定 regime
#      ★ 25 是【上限】不是下限：20 年回测裁决 [25,∞) 在 M30 3Y 从 1.38 塌到 1.03
#   ③ 方向读法（regime 过了才读）：
#      ema_20 vs ema_60 相对位置 + pdi/ndi 符号，二者须与①结构方向同向
#      ★ EMA 相对位置已降级为"方向确认"，不再承担"确认有趋势"（v1 的因果倒置已修正）
#   ④ 量能动：MFI 方向同向（不背离）+ ATR 分位 < 0.90（不过热）
#   ⑤ 进出点位：SL 2.0×ATR（入场冻结）/ 分批 2.0×ATR 半仓 + 保本 /
#      余仓 1.5×ATR trail / 时间止损 12h（entry_time 落盘，重启不失忆）
#
# 回测基准（2026-11-07 修正分批止盈触发方向后重跑，data/kline 20 年 OHLCV）：
#   M15 SW=5 : 3Y PF 1.27 / 5Y 1.24 / 1Y 1.32 / ALL 1.13
#   M30 SW=15: 3Y PF 1.38 / 5Y 1.29 / 1Y 1.44 / ALL 1.19
#   FollowAve 铁律：3Y 双周期同向为正，且 5Y/1Y/ALL 全周期均正
#
# ⚠️ 本策略尚未进池（strategy_pool / paper_trading.pool 均无此条）。
#    进池需按版本纪律走：备份 → 写池 → 整进程重启 → 核验，
#    且纸面小流量 A/B 观察后再谈放量。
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

# ── 模块级版本纪律（池条目 magic 对齐 + 策略中心标签/回滚定位）──
STRATEGY_VERSION = "v2"
STRATEGY_MAGIC = 662002
STRATEGY_LEGACY_MAGICS: list[int] = [662001]
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 662001, "date": "2026-11-06",
     "desc": ("四层链路研发草稿（EMA 斜率差+ADX 确认趋势 / ±DI 定方向 / MFI 不背离 / ATR 进出），"
              "ADX 上限 30、可切 35 对照。仅 2 个月 snapshot 回测，从未写入 strategy_pool，"
              "未产生任何实盘单。已由 v2 取代（v1 的 _ema_state 用均线推趋势，因果方向错误）。")},
    {"version": "v2", "magic": 662002, "date": "2026-11-07",
     "desc": ("五层链路：① 高低点结构定性(HH/HL/LH/LL) 提为第 1 层独立 regime 判据，"
              "不再用 EMA 反推趋势；② ADX[15,25)（用户定 25，20 年数据裁决 25 是上限非下限）；"
              "③ EMA 相对位置降级为方向读法 + ±DI 同向；④ MFI 同向 + ATR 分位<0.90；"
              "⑤ SL 2.0ATR/分批 2.0ATR 半仓+保本/余仓 1.5ATR trail/时间止损 12h。"
              "SWING_BARS 按周期配 M15=5、M30=15。修正 v1 两处缺陷："
              "(a) gates 字典重复 key 导致门禁自报被 None 覆盖；(b) 补齐时间止损并落盘。"
              "回测见 research/new_follow_wave_m15_bt.py（修正分批止盈触发方向后 3Y/5Y/1Y/ALL 全正）。")},
]


class new_follow_wave(BaseStrategy):
    name = "new_follow_wave"
    default_timeframe = "M15"
    legacy_magics = [662001]

    STRATEGY_VERSION = "v2"
    STRATEGY_MAGIC = 662002
    STRATEGY_LEGACY_MAGICS = [662001]
    STRATEGY_CHANGELOG = STRATEGY_CHANGELOG

    # ── ① 结构定性（regime 第 1 层）──
    # 回测扫描：M15 SW=5 在 3Y/5Y/1Y 全最优；M30 SW=15 在 3Y/5Y/1Y 全最优
    SWING_BARS_BY_TF = {"M15": 5, "M30": 15}
    SWING_BARS_DEFAULT = 5

    # ── ② ADX 油门（25 为上限，非下限）──
    ADX_MIN = 15.0
    ADX_MAX = 25.0

    # ── ③ 方向读法（regime 过了才读）──
    EMA_FAST = "ema_20"     # DataFactory v13 起算 ema_20/ema_60（TA-Lib，口径同回测）
    EMA_SLOW = "ema_60"
    EMA_FAST_FALLBACK = "ema_21"
    EMA_SLOW_FALLBACK = "ema_50"
    DI_GATE = 2.0           # ±DI 动能差门槛

    # ── ④ 量能动 ──
    MFI_REQUIRED = True
    ATR_PCT_MAX = 0.90      # ATR 分位过热线
    ATR_PCT_WIN = 200

    # ── ⑤ 进出点位（ATR 归一，冻结在入场）──
    SL_ATR_MULT = 2.0
    PARTIAL_TP_ATR = 2.0
    PARTIAL_TP_FRAC = 0.5
    PARTIAL_TRAIL_ATR = 1.5
    TIME_STOP_HOURS = 12

    # 引擎侧出场开关：自带 check_partial_exit / check_ema20_exit，关闭默认机制防重复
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

    @property
    def swing_bars(self) -> int:
        """结构定性回看窗按周期配置（同一类可挂 M15 / M30 两个实例）。"""
        return self.SWING_BARS_BY_TF.get(self.timeframe, self.SWING_BARS_DEFAULT)

    @property
    def time_stop_seconds(self) -> float:
        return self.TIME_STOP_HOURS * 3600.0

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
                cleaned = dict(sorted(cleaned.items(),
                                      key=lambda kv: kv[1].get("saved_at", 0))[-self.STATE_MAX_TICKETS:])
            self._exit_state = cleaned
            os.makedirs(os.path.dirname(self._state_path()), exist_ok=True)
            tmp = self._state_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"tickets": self._exit_state, "updated_at": now}, f)
            os.replace(tmp, self._state_path())

    def _new_exit_state(self, atr0: float) -> dict:
        return {
            "peak": None,
            "atr0": float(atr0),
            "partial_done": False,
            "entry_time": time.time(),   # 时间止损基准，落盘防重启失忆
            "saved_at": time.time(),
        }

    def _init_exit_state(self, t: str):
        if t in self._exit_state:
            return
        atr0 = self.get_indicator("atr") or 10.0
        self._exit_state[t] = self._new_exit_state(atr0)

    # ── ① 结构定性：HH/HL / LH/LL（bar1 只读，独立于 ADX/EMA）──────────
    def _structure(self, sw: int) -> str:
        """返回 'bull' / 'bear' / 'flat'。
        与回测 swing_structure 完全同构：2*sw 根已闭合 K 线分前后两半比较极值。
        get_bar1_series 末项 = bar1（candles[-2]），不触碰 forming bar0。"""
        hi = self.get_bar1_series("high", 2 * sw)
        lo = self.get_bar1_series("low", 2 * sw)
        if len(hi) < 2 * sw or len(lo) < 2 * sw:
            return "flat"
        h_recent, h_prior = max(hi[sw:]), max(hi[:sw])
        l_recent, l_prior = min(lo[sw:]), min(lo[:sw])
        hh, hl = h_recent > h_prior, l_recent > l_prior
        lh, ll = h_recent < h_prior, l_recent < l_prior
        if hh and hl:
            return "bull"
        if lh and ll:
            return "bear"
        return "flat"

    # ── ③ 方向读法：EMA 相对位置（regime 过了才读，不反向推趋势）────────
    def _ema_direction(self):
        ef = self.get_indicator(self.EMA_FAST) or self.get_indicator(self.EMA_FAST_FALLBACK)
        es = self.get_indicator(self.EMA_SLOW) or self.get_indicator(self.EMA_SLOW_FALLBACK)
        if ef is None or es is None:
            return None
        return "long" if ef > es else "short"

    # ── ④ 量能动 ──────────────────────────────────────────────────────
    def _mfi_ok(self, want: str) -> bool:
        """与回测 mfi[i] >= mfi[i-1] 同口径：多头放行 up/flat，空头只放行 down。
        DataFactory mfi_direction = up(cur>prv) / down(cur<prv) / flat(相等)。"""
        if not self.MFI_REQUIRED:
            return True
        md = self.get_indicator("mfi_direction")
        if md is None:
            return True  # 缺失降级放行
        return md in ("up", "flat") if want == "long" else md == "down"

    def _atr_pct_ok(self) -> bool:
        s = self.get_indicator_series("atr", self.ATR_PCT_WIN) or []
        if len(s) < 50:
            return True
        cur = self.get_indicator("atr")
        if not cur:
            return True
        s2 = sorted(x for x in s if x)
        if not s2:
            return True
        rank = sum(1 for x in s2 if x <= cur) / len(s2)
        return rank < self.ATR_PCT_MAX

    # ── 信号生成（五层门禁，全部 bar1）────────────────────────────────
    def generate_signal(self):
        sw = self.swing_bars
        if len(self.candles) < max(60, 2 * sw + 2):
            return None
        bar_ts = self.candles[-2].time if len(self.candles) >= 2 else None
        if bar_ts is not None and getattr(self, "_last_signal_bar_ts", None) == bar_ts:
            return None  # 同一根已闭合 bar 只出一次信号，防每 tick 重复开仓

        # ① 结构定性（regime 第 1 层，独立于 ADX/EMA；flat 直接作废方向读法）
        regime = self._structure(sw)
        if regime == "flat":
            return None
        want = "long" if regime == "bull" else "short"

        # ② ADX 油门 [15,25)：只过滤强度，不定方向
        adx = self.get_indicator("adx")
        atr = self.get_indicator("atr")
        if adx is None or atr is None or atr <= 0 or math.isnan(adx):
            return None
        adx_ok = self.ADX_MIN <= adx < self.ADX_MAX
        if not adx_ok:
            return None

        # ③ 方向读法：regime 已定，EMA 相对位置 + ±DI 须与之同向
        ema_dir = self._ema_direction()
        pdi, ndi = self.get_indicator("pdi"), self.get_indicator("ndi")
        if ema_dir is None or pdi is None or ndi is None:
            return None
        di_diff = pdi - ndi
        di_dir = "long" if di_diff > self.DI_GATE else ("short" if di_diff < -self.DI_GATE else "flat")
        dir_ok = (ema_dir == want) and (di_dir == want)
        if not dir_ok:
            return None

        # ④ 量能动：MFI 不背离 + ATR 分位不过热
        flow_ok = self._mfi_ok(want) and self._atr_pct_ok()
        if not flow_ok:
            return None

        # ⑤ 入场（价格 2 位小数，指标快照供 mark_extreme_entry 冻结 ATR）
        self._last_signal_bar_ts = bar_ts
        close = self.candles[-2].close
        sig = OrderType.BUY if want == "long" else OrderType.SELL
        gate_list = [
            self.gate("structure", "① 高低点结构定性", value=regime,
                      threshold=f"HH+HL / LH+LL (SW={sw})",
                      desc="regime 第 1 层：独立于 ADX/EMA，flat 直接不交易",
                      pass_=True),
            self.gate("adx_range", "② ADX 油门", value=round(adx, 1),
                      threshold=f"[{self.ADX_MIN:.0f},{self.ADX_MAX:.0f})",
                      desc="只过滤强度；25 为上限（20 年数据裁决，非趋势下限）",
                      pass_=adx_ok),
            self.gate("direction", "③ 方向读法", value=f"ema={ema_dir} di={round(di_diff, 1)}",
                      threshold=f"与结构同向({want}) 且 |DI差|>{self.DI_GATE}",
                      desc="EMA 相对位置仅在 regime 通过后读，不反推趋势",
                      pass_=dir_ok),
            self.gate("flow", "④ 量能动", value=self.get_indicator("mfi"),
                      threshold=f"mfi_direction={want} 且 ATR分位<{self.ATR_PCT_MAX}",
                      desc="资金同向 + 波动不过热",
                      pass_=flow_ok),
            self.gate("exit", "⑤ ATR 归一进出", value=round(atr, 2),
                      threshold=f"SL {self.SL_ATR_MULT}×ATR / 分批 {self.PARTIAL_TP_ATR}×ATR / trail {self.PARTIAL_TRAIL_ATR}×ATR",
                      desc=f"入场冻结 ATR，时间止损 {self.TIME_STOP_HOURS}h",
                      pass_=True),
        ]
        gates = {
            "long": gate_list if want == "long" else [],
            "short": gate_list if want == "short" else [],
        }
        return (sig, 1, 0,
                [f"NEWFOLLOWWAVE-V2-{want.upper()}"],
                [],
                {"adx": round(adx, 1), "atr": round(atr, 2), "pdi": round(pdi, 1),
                 "ndi": round(ndi, 1), "close": round(close, 2),
                 "structure": regime, "swing_bars": sw},
                None,
                gates)

    # ── ⑤ 进出点位（ATR 归一，入场冻结）────────────────────────────
    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry"):
        """引擎只传 (order_type, price)，atr_val 必须有默认值。
        只挂服务器侧硬 SL，TP=0（由策略侧分批/trail 接管，与回测一致）。"""
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if atr_val <= 0:
            atr_val = 10.0
        mult = self.PARTIAL_TP_ATR if position_type == "partial" else self.SL_ATR_MULT
        if direction == OrderType.BUY:
            return round(entry_price - mult * atr_val, 2), 0.0
        return round(entry_price + mult * atr_val, 2), 0.0

    def mark_extreme_entry(self, ticket, entry_signal=None):
        t = str(ticket)
        if t in self._exit_state:
            return
        iv = (entry_signal or {}).get("indicator_values") or {}
        atr0 = iv.get("atr") or self.get_indicator("atr") or 10.0
        self._exit_state[t] = self._new_exit_state(atr0)
        self._flush_state(force=True)

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """分批止盈：浮盈达 2.0×ATR（入场冻结）平半仓。"""
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is None or st.get("partial_done"):
            return 0.0
        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY")
        price = bid if is_buy else ask
        entry = float(getattr(position, "open_price", price))
        atr0 = st["atr0"]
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
        """硬 SL（全程）+ 半仓后保本/1.5×ATR trail + 时间止损。
        与回测 eff = min(entry, peak∓1.5ATR)（多头）/ max（空头）同口径。"""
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
        now = time.time()

        # 时间止损：entry_time 落盘，引擎重启后仍按原始开仓时刻计时
        if st.get("entry_time") and (now - st["entry_time"]) >= self.time_stop_seconds:
            self._flush_state(force=True)
            return True

        if st["peak"] is None:
            st["peak"] = entry
        peak = max(st["peak"], price) if is_buy else min(st["peak"], price)
        st["peak"] = peak

        # 硬 SL（入场冻结 2.0×ATR），半仓前唯一的出场线
        if is_buy and price <= entry - self.SL_ATR_MULT * atr0:
            self._flush_state(force=True)
            return True
        if (not is_buy) and price >= entry + self.SL_ATR_MULT * atr0:
            self._flush_state(force=True)
            return True

        # 半仓后：保本 + 1.5×ATR trail（取更宽松的一条，与回测一致）
        if st.get("partial_done"):
            trail_line = (peak - self.PARTIAL_TRAIL_ATR * atr0) if is_buy \
                else (peak + self.PARTIAL_TRAIL_ATR * atr0)
            eff = min(entry, trail_line) if is_buy else max(entry, trail_line)
            if (is_buy and price <= eff) or ((not is_buy) and price >= eff):
                self._flush_state(force=True)
                return True

        self._flush_state()
        return False

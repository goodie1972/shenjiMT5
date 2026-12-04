# -*- coding: utf-8 -*-
"""
new_follow_wave v4.1 —— 共用逻辑层（入场 E2 + 出场 X3 + 3.0×ATR 硬止损）
=========================================================================
本模块**不是策略**（不继承 BaseStrategy、无 name），只提供 mixin，
供 M15 / M30 两个策略文件共用同一份逻辑，避免两周期代码漂移。
scanner 只看有 name 的 BaseStrategy 子类，本模块不会被注册为策略。

组合来源（research/nfw_x3_sl_sweep_result.md，2026-11-09）
--------------------------------------------------------------------
入场 = E2（= v2 五层链路，回测最大资产）
  ① 结构定性 HH/HL | LH/LL（独立 regime 层，不拿均线反推趋势）
  ② ADX ∈ [15, 25)  —— 25 是上限不是下限（20 年数据裁决）
  ③ EMA20/60 相对位置与 ±DI 符号须与①同向
  ④ MFI 不背离 + ATR 分位 < 0.90
出场 = X3（v3 的结构出场，回测证明是 v2 的短板所在）
  ⑤ 收盘离开轨道后「反向或平移」连续 3 根
     AND 最新根未创新高/新低
     AND BB 总带宽开始收缩
  触发即平半仓（0.5），余半仓在**下一根已闭合 K 线**收盘平掉
  —— 与回测「pending 次根收盘平剩余」同构，不用 trail、不用保本、不用时间止损
硬止损 = 3.0×ATR(14)，入场 bar 冻结
  —— X3 原生无止损；扫描 None/1.0/1.5/2.0/2.5/3.0 后取 3.0：
     M15 3Y 净利仅损失 11%（止损触发率 17.6%），M30 3Y 反而 +18%，两周期 PF 1.22/1.36
     1.0/1.5 淘汰（M15 止损率 61%/44%，利润剩不到四成）

回测基准（单仓 max_pos=1、bar1 只读、价格 round 2 位、分批全记账、不扣成本）
--------------------------------------------------------------------
  M15  SL3.0: 1Y 1.25/+1119  3Y 1.22/+1684  5Y 1.18/+1802  ALL 1.09/+1966
  M30  SL3.0: 1Y 1.31/+771   3Y 1.36/+1563  5Y 1.28/+1518  ALL 1.16/+2015
  扣 0.5/笔：M15 3Y +864（ALL 转负）、M30 3Y +1230（ALL −162）
  口径纪律：实盘参考 3Y、风控看 5Y，20 年全样本仅作体制稳健性参照。

落地状态
--------------------------------------------------------------------
纸面观察期（用户 2026-11-09 决定：M15+M30 都上纸面，跑一周再评估）。
`paper_trading.enabled=true`，两个 magic 662004 / 662005，每策略 max_positions=1。
"""

import os
import json
import math
import time
import threading

import logging

logger = logging.getLogger(__name__)


class NFWV4Mixin:
    """E2 入场 + X3 出场 + 3.0×ATR 硬止损（M15/M30 共用）。"""

    # ── ① 结构定性（regime 第 1 层）──
    SWING_BARS_BY_TF = {"M15": 5, "M30": 15}
    SWING_BARS_DEFAULT = 5

    # ── ② ADX 油门（25 为上限，非下限）──
    ADX_MIN = 15.0
    ADX_MAX = 25.0

    # ── ③ 方向读法 ──
    EMA_FAST = "ema_20"
    EMA_SLOW = "ema_60"
    EMA_FAST_FALLBACK = "ema_21"
    EMA_SLOW_FALLBACK = "ema_50"
    DI_GATE = 2.0       # ±DI 下限门槛（动能必须 >2 才入场）
    DI_MAX  = 10.0      # ±DI 上限门槛（v4.1 新增：DI差>10 说明趋势已运行较久，后续回撤概率大；历史 16笔亏损全在此区间）

    # ── ④ 量能动 ──
    MFI_REQUIRED = True
    ATR_PCT_MAX = 0.90
    ATR_PCT_WIN = 200

    # ── ⑤ 出场 X3 + 硬止损 ──
    SL_ATR_MULT = 3.0
    EXIT_BAND_CONSEC = 3          # D10：连续 3 根「反向或平移」
    PARTIAL_FRAC = 0.5            # 触发即平半仓

    # 引擎侧出场机制全部关闭（本策略自带 check_partial_exit / check_ema20_exit）
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    # ★ 必须显式关闭引擎 tick 级保护层，否则本策略的 X3 出场会被整体替换掉。
    #   engine_standalone/main.py::_protection_config_for 的规则是「所有策略一律接入分批止盈，
    #   无例外」，只有 `PROTECTION_TICK is False` 能退出；接管后（prot_owned=True）
    #   check_partial_exit 根本不会被调用（main.py:2664），且参数会回落到
    #   PARTIAL_TP_ATR=2.0 / PARTIAL_TRAIL_ATR=1.5 / BE 1.0——恰好是本研究淘汰掉的 X2 行为。
    #   本策略的出场是「结构信号分批 + 次根收盘 + 3ATR 止损」，必须自己全权接管。
    PROTECTION_TICK = False

    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 7 * 24 * 3600
    STATE_MAX_TICKETS = 50

    # ── 生命周期 ────────────────────────────────────────────────────────
    def _nfw_init(self):
        """由子类 __init__ 调用（mixin 不接管 __init__）。"""
        self._exit_state: dict = {}
        self._state_lock = threading.Lock()
        self._last_flush_ts = 0.0
        self._last_signal_bar_ts = None
        self._load_state()

    @property
    def swing_bars(self) -> int:
        return self.SWING_BARS_BY_TF.get(self.timeframe, self.SWING_BARS_DEFAULT)

    def _bar_ts(self):
        """当前 bar1（最近已闭合 K 线）的时间戳。"""
        return self.candles[-2].time if len(self.candles) >= 2 else None

    # ── 出场状态持久化（规范 §3.2 标准模式：原子写 + 节流 + TTL 清理）──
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

    def _new_exit_state(self, atr0: float, entry_bar_ts=None) -> dict:
        return {
            "atr0": float(atr0),
            "entry_bar_ts": entry_bar_ts,
            "partial_done": False,
            "exit_pending": False,      # 已平半仓，等下一根已闭合 K 线收盘平剩余
            "pending_bar_ts": None,
            "saved_at": time.time(),
        }

    # ── ① 结构定性：HH/HL | LH/LL（bar1 只读，独立于 ADX/EMA）──────────
    def _structure(self, sw: int) -> str:
        hi = self.get_bar1_series("high", 2 * sw)
        lo = self.get_bar1_series("low", 2 * sw)
        if len(hi) < 2 * sw or len(lo) < 2 * sw:
            return "flat"
        h_recent, h_prior = max(hi[sw:]), max(hi[:sw])
        l_recent, l_prior = min(lo[sw:]), min(lo[:sw])
        if h_recent > h_prior and l_recent > l_prior:
            return "bull"
        if h_recent < h_prior and l_recent < l_prior:
            return "bear"
        return "flat"

    # ── ③ 方向读法（regime 过了才读，不反向推趋势）──
    def _ema_direction(self):
        ef = self.get_indicator(self.EMA_FAST) or self.get_indicator(self.EMA_FAST_FALLBACK)
        es = self.get_indicator(self.EMA_SLOW) or self.get_indicator(self.EMA_SLOW_FALLBACK)
        if ef is None or es is None:
            return None
        return "long" if ef > es else "short"

    # ── ④ 量能动 ──
    def _mfi_ok(self, want: str) -> bool:
        if not self.MFI_REQUIRED:
            return True
        md = self.get_indicator("mfi_direction")
        if md is None:
            return True  # 缺失降级放行，与回测 nan 放行同口径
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

    # ── ⑤ 出场判据（X3，全部取自已闭合 K 线）────────────────────────
    def _bb_series(self, n: int) -> list:
        """取最近 n 根已闭合 K 线的 BB 三元组（旧→新，末项=bar1）。
        任何一项结构不合法即返回 []（宁可不出场，由硬止损兜底），避免错位判定。"""
        raw = self.get_indicator_series("bb", n) or []
        if len(raw) < n:
            return []
        out = []
        for b in raw[-n:]:
            if not isinstance(b, dict):
                return []
            try:
                out.append({"upper": float(b["upper"]),
                            "mid": float(b["mid"]),
                            "lower": float(b["lower"])})
            except (KeyError, TypeError, ValueError):
                return []
        return out

    def _exit_hit(self, side: int) -> bool:
        """X3 出场：离开轨道后连续 3 根反向/平移 AND 未创新高/低 AND 带宽收缩。

        side: +1 多 / -1 空。与 research/new_follow_wave_v3_bt.py::prepare 的
        exit_long / exit_short 逐条同构（D9 收盘价判定、D10 连续 3 根、
        D11 前后两根比较、D12 带宽与前一 根反向）。
        """
        need = self.EXIT_BAND_CONSEC + 1          # 3 根判据各需 c[i-1]，故 4 根 OHLC
        clo = self.get_bar1_series("close", need)
        hi = self.get_bar1_series("high", need)
        lo = self.get_bar1_series("low", need)
        bb = self._bb_series(self.EXIT_BAND_CONSEC)
        if len(clo) < need or len(hi) < need or len(lo) < need or len(bb) < 2:
            return False

        def t1(k: int) -> bool:
            """第 k 根（0=bar1）是否「已离开轨道 且 反向或平移」。"""
            c0, c1 = clo[-1 - k], clo[-2 - k]
            h0, h1 = hi[-1 - k], hi[-2 - k]
            l0, l1 = lo[-1 - k], lo[-2 - k]
            b = bb[-1 - k]
            flat = (h0 <= h1) and (l0 >= l1)     # 「平移」= 内含 bar，与回测同约定
            if side > 0:
                return (c0 < b["upper"]) and ((c0 < c1) or flat)
            return (c0 > b["lower"]) and ((c0 > c1) or flat)

        trig = all(t1(k) for k in range(self.EXIT_BAND_CONSEC))
        if not trig:
            return False

        bw0 = bb[-1]["upper"] - bb[-1]["lower"]
        bw1 = bb[-2]["upper"] - bb[-2]["lower"]
        if not (bw0 < bw1):                      # D12 与 D4 反向
            return False

        if side > 0:                             # D11 未创新高（多）/未创新低（空）
            new_ext = (clo[-1] > clo[-2]) and (hi[-1] > hi[-2])
        else:
            new_ext = (clo[-1] < clo[-2]) and (lo[-1] < lo[-2])
        return not new_ext

    # ── 信号生成（① ~ ④ 全 bar1）──────────────────────────────────────
    def generate_signal(self):
        sw = self.swing_bars
        if len(self.candles) < max(60, 2 * sw + 2):
            return None
        bar_ts = self._bar_ts()
        if bar_ts is not None and self._last_signal_bar_ts == bar_ts:
            return None  # 同一根已闭合 bar 只出一次，防每 tick 重复开仓

        # ① 结构定性（regime 第 1 层）
        regime = self._structure(sw)
        if regime == "flat":
            return None
        want = "long" if regime == "bull" else "short"

        # ② ADX 油门
        adx = self.get_indicator("adx")
        atr = self.get_indicator("atr")
        if adx is None or atr is None or atr <= 0 or math.isnan(adx):
            return None
        adx_ok = self.ADX_MIN <= adx < self.ADX_MAX
        if not adx_ok:
            return None

        # ③ 方向读法
        ema_dir = self._ema_direction()
        pdi, ndi = self.get_indicator("pdi"), self.get_indicator("ndi")
        if ema_dir is None or pdi is None or ndi is None:
            return None
        di_diff = pdi - ndi
        di_dir = "long" if di_diff > self.DI_GATE else ("short" if di_diff < -self.DI_GATE else ("flat_long" if di_diff >= 0 else "flat_short"))
        # v4.1: DI差超过 DI_MAX 则拒绝（ADX 20-25 弱势区里 DI差越大越容易打止损）
        di_range_ok = abs(di_diff) <= self.DI_MAX
        dir_ok = (ema_dir == want) and (di_dir in ("long", "short") and di_dir == want) and di_range_ok
        if not dir_ok:
            return None

        # ④ 量能动
        flow_ok = self._mfi_ok(want) and self._atr_pct_ok()
        if not flow_ok:
            return None

        # ⑤ 入场
        self._last_signal_bar_ts = bar_ts
        close = self.candles[-2].close
        sig = self._order_buy() if want == "long" else self._order_sell()
        gate_list = [
            self.gate("structure", "① 高低点结构定性", value=regime,
                      threshold=f"HH+HL / LH+LL (SW={sw})",
                      desc="regime 第 1 层：独立于 ADX/EMA，flat 不交易", pass_=True),
            self.gate("adx_range", "② ADX 油门", value=round(adx, 1),
                      threshold=f"[{self.ADX_MIN:.0f},{self.ADX_MAX:.0f})",
                      desc="只过滤强度；25 是上限（20 年数据裁决）", pass_=adx_ok),
            self.gate("direction", "③ 方向读法", value=f"ema={ema_dir} di={round(di_diff, 1)}",
                      threshold=f"与结构同向({want}) 且 {self.DI_GATE}<|DI差|≤{self.DI_MAX}",
                      desc=f"EMA 相对位置仅在 regime 通过后读；v4.1 新增 |DI差|≤{self.DI_MAX} 上限（过大说明趋势已运行较久，后续回撤概率高）",
                      pass_=dir_ok),
            self.gate("flow", "④ 量能动", value=self.get_indicator("mfi"),
                      threshold=f"mfi_direction={want} 且 ATR分位<{self.ATR_PCT_MAX}",
                      desc="资金同向 + 波动不过热", pass_=flow_ok),
            self.gate("exit", "⑤ X3 结构出场 + 3ATR 止损", value=round(atr, 2),
                      threshold=f"SL {self.SL_ATR_MULT}×ATR / 分批 {self.PARTIAL_FRAC}",
                      desc="离开轨道后连续3根反向/平移 + 未创新高 + 带宽收缩；无 trail/无时间止损",
                      pass_=True),
        ]
        gates = {
            "long": gate_list if want == "long" else [],
            "short": gate_list if want == "short" else [],
        }
        # 2026-11-25 观测增强（仅上下文产出，不改任何交易逻辑/参数/止损几何）：
        # 旧实现评分位与因子位方向写反——做空单写 (1, 0, [label], []) 把 score_long=1、
        # 因子 label 放进 factors_long，而信号是 SELL；build_entry_context 只把
        # 字符串因子 promote 到 gates[信号方向]，于是 SELL 单的 gates.short=[]、
        # 面板读 entry.gates.short 判「无门禁」（261124014/261124013/261125001 实证）。
        # 现按信号方向对齐：BUY → (1,0,factors→long)；SELL → (0,1,factors→short)。
        # 因子 label 与 gates 的 key 同源，panel 的 available 判据（gates or score）不受影响。
        factor_label = f"NEWFOLLOWWAVE-V4-{want.upper()}"
        if want == "long":
            return (sig, 1, 0, [factor_label], [],
                    {"adx": round(adx, 1), "atr": round(atr, 2), "pdi": round(pdi, 1),
                     "ndi": round(ndi, 1), "close": round(close, 2),
                     "structure": regime, "swing_bars": sw, "bar_ts": bar_ts},
                    None, gates)
        return (sig, 0, 1, [], [factor_label],
                {"adx": round(adx, 1), "atr": round(atr, 2), "pdi": round(pdi, 1),
                 "ndi": round(ndi, 1), "close": round(close, 2),
                 "structure": regime, "swing_bars": sw, "bar_ts": bar_ts},
                None, gates)

    # ── ⑤ 硬止损（服务器侧）───────────────────────────────────────────
    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry"):
        """3.0×ATR(14) 硬止损，TP=0（出场全由策略侧 X3 接管，与回测一致）。"""
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if atr_val <= 0:
            atr_val = 10.0
        if direction == self._order_buy():
            return round(entry_price - self.SL_ATR_MULT * atr_val, 2), 0.0
        return round(entry_price + self.SL_ATR_MULT * atr_val, 2), 0.0

    def mark_extreme_entry(self, ticket, entry_signal=None):
        t = str(ticket)
        if t in self._exit_state:
            return
        iv = (entry_signal or {}).get("indicator_values") or {}
        atr0 = iv.get("atr") or self.get_indicator("atr") or 10.0
        self._exit_state[t] = self._new_exit_state(atr0, iv.get("bar_ts"))
        self._flush_state(force=True)

    # ── 分批：X3 触发即平半仓 ─────────────────────────────────────────
    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is None:
            self.mark_extreme_entry(t)
            st = self._exit_state.get(t)
            if st is None:
                return 0.0
        if st.get("partial_done"):
            return 0.0

        side = 1 if getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY") else -1

        # 入场当根不做出场判定：与回测「先出场后入场」一致，避免同 bar 反手
        bar_ts = self._bar_ts()
        if bar_ts is not None and st.get("entry_bar_ts") is not None and bar_ts == st["entry_bar_ts"]:
            return 0.0

        if not self._exit_hit(side):
            return 0.0

        st["partial_done"] = True
        st["exit_pending"] = True
        st["pending_bar_ts"] = bar_ts
        self._flush_state(force=True)
        logger.info(f"[{self.name}] X3 结构出场触发 → 平半仓 Ticket={t} side={side} bar_ts={bar_ts}")
        return self.PARTIAL_FRAC

    # ── 全平：硬止损 / 分批后下一根收盘 ───────────────────────────────
    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is None:
            self.mark_extreme_entry(t)
            st = self._exit_state.get(t)
            if st is None:
                return False

        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY")
        price = bid if is_buy else ask
        entry = float(getattr(position, "open_price", price))
        atr0 = st["atr0"]

        # ① 硬止损 3.0×ATR（服务器侧另有一道止损单，这里是策略侧兜底，
        #    覆盖「服务器侧 SL 被手动删除 / 跳空越过」两种情况）
        if is_buy and price <= entry - self.SL_ATR_MULT * atr0:
            self._flush_state(force=True)
            logger.info(f"[{self.name}] 3ATR 硬止损 Ticket={t} price={price:.2f} entry={entry:.2f}")
            return True
        if (not is_buy) and price >= entry + self.SL_ATR_MULT * atr0:
            self._flush_state(force=True)
            logger.info(f"[{self.name}] 3ATR 硬止损 Ticket={t} price={price:.2f} entry={entry:.2f}")
            return True

        # ② 已平半仓 → 下一根已闭合 K 线收盘平剩余（回测 pending 语义）
        if st.get("exit_pending"):
            bar_ts = self._bar_ts()
            if bar_ts is not None and st.get("pending_bar_ts") is not None \
                    and bar_ts != st["pending_bar_ts"]:
                self._flush_state(force=True)
                logger.info(f"[{self.name}] X3 余仓次根收盘平仓 Ticket={t} bar_ts={bar_ts}")
                return True

        self._flush_state()
        return False

    # ── 桥接枚举（子类注入，避免 mixin 直接依赖 OrderType）────────────
    def _order_buy(self):
        from core.bridge import OrderType
        return OrderType.BUY

    def _order_sell(self):
        from core.bridge import OrderType
        return OrderType.SELL

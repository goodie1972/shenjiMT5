# -*- coding: utf-8 -*-
"""BB 震荡三形态 · 共用逻辑层（M30 / H1 两份策略共享，不是策略本身）

本模块**不是策略**：不继承 BaseStrategy、无 name，scanner 不会注册它。
两个薄壳 strategies/20261115_bb_osc_{m30,h1}_v1.py 显式转发全部契约入口
（AST 审核只看薄壳本类，不认 mixin），逻辑只此一份，避免双周期代码漂移。

规则来源：research/bb_primary_strategy_spec.md §9~§24，用户第 16~20 次裁定。
  · 第 20 次裁定 C：**回退 §22 基线**——不引入中轨触发、不引入完整分批。
    §23 实测 G1 中轨半仓 + G2 完整分批 80 组非基线配置 0 组超过基线，故撤销。
  · 读法丙：「止盈止损一定要有」= 碰对面轨道／顺势离开轨道＝止盈、
    逆向斜率强平＝止损（处置 93~95% 仓位），ATR 保护型 SL/TP 只作极端兜底。
  · 强平恒 ON；M30 k_sl=8/k_tp=8、H1 k_sl=6/k_tp=8；3Y 为主口径、ALL 只记录。
  · 3Y · raw ATR · 强平 ON 回测基准：M30 +1,766/PF1.104/MDD668；
    H1 +1,934/PF1.164/MDD1,131（§22.3）。

★★ 生产口径与回测的六处结构性差异（规格 §24.2，用户第 20 次裁定 A 已确认接受）：
  ① generate_signal 一次只能返回一个 OrderType → 同根双向开仓、按方向 ≤2 单
     且跨形态累计无法精确表达（引擎 max_positions 不按方向管）。
  ② 出场成交价：回测按 §17 实时触及价（rail 限价 / last_on 挂单价 / o[i+1] /
     SL·TP 限价）；引擎 check_ema20_exit 返回 bool 后**按市价平仓**，无法指定成交价。
     这是最主要的口径差，纸面成绩不会等于回测的 +1,766 / +1,934。
  ③ 指标数值源：parquet + TA-Lib 全精度 vs EA F043 两位小数 / DF 兜底。
  ④ 第 17 次裁定 #3C 的「无前视 ATR 硬上限」阈值未定稿 → 本版用 raw，
     ATR_CAP_MODE / ATR_CAP_MULT 留可配置接口，待补测后切换。
  ⑤ 成本/MDD/点差：回测固定 0.3/笔、MDD 不含浮亏；生产按桥接真实点差与隔夜利息。
  ⑥ 时序：回测 i 闭合→i+1 开盘成交；生产 generate_signal→Athlete 3 tick 验证→开仓；
     强平「i 确认、i+1 开盘」在生产近似为下一根 bar 的钩子市价平。

★ 指标契约：进场只用已闭合 bar1，指标只走 get_indicator() / get_indicator_series()；
  generate_signal 内不出现 candles[-1]、不自算 talib、不读 tick。出场钩子可用实时价。
★ 2026-11-18 工程修复：generate_signal 加逐 bar 去重（_last_signal_bar）。
  引擎每 tick 调一次，形态条件在同一根闭合 bar 内连续成立，旧实现每 tick 都返回同一
  信号 → 实测 57~58 条/分钟重复写 signals（4 万条废票的根因之一）。现在同一根 bar1
  只尝试产一次信号，下一根闭合 bar 自动解锁。**交易规则、参数、magic 均不变。**
★ 版本纪律：本文件与两份薄壳同属 v1，改动须升版本 + CHANGELOG 并同步策略仓。
"""

import json
import logging
import math
import os
import threading
import time

from core.bridge import OrderType

logger = logging.getLogger(__name__)


class BBOSCMixin:
    """BB 震荡三形态：最宽松三条件剔趋势 → H/U/D 三支入场 + rail/顺势/强平出场。"""

    # ── 判定常量（与研究层逐字一致，不新增任何阈值）──
    TAN5 = math.tan(math.radians(5.0))     # 中线斜率 / 开口角度的一把尺
    CONFIRM = 2                            # 连续 2 根同向斜率确认后分岔
    SERIES_N = 6                           # 取最近 6 根已闭合 K 线的指标序列

    # 子类给定：M30 (8,8) / H1 (6,8)
    K_SL = 8.0
    K_TP = 8.0

    # 第 17 次裁定 #3C：raw 为主 + 无前视硬上限兜底（阈值未定稿，接口先留）
    ATR_CAP_MODE = "raw"                    # raw | rolling_median | rolling_p99
    ATR_CAP_MULT = None                    # 待补测后由用户裁定，不给值=不启用

    # ── 引擎侧保护层全部关闭，本策略自己接管出场 ──
    PROTECTION_TICK = False                 # True 会让引擎 tick 保护层劫持钩子
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 7 * 24 * 3600
    STATE_MAX_TICKETS = 50

    # ── 生命周期（由薄壳 __init__ 调用）──
    def _bb_init(self):
        self._exit_state = {}
        self._state_lock = threading.Lock()
        self._last_flush_ts = 0.0
        self._last_snap_bar = None
        self._snap = {}
        self._up_run = 0
        self._dn_run = 0
        self._re_armed_u = False
        self._re_armed_d = False
        self._last_signal_bar = None       # 逐 bar 去重：同一根 bar1 只产一次信号
        self._load_state()

    def _bar_ts(self):
        """当前 bar1（最近已闭合 K 线）时间戳；只用 candles[-2]。"""
        return self.candles[-2].time if len(self.candles) >= 2 else None

    # ── 出场状态持久化（规范 §3.2：原子写 + 节流 + TTL）──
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

    # ── bar1 冻结快照：每根新闭合 K 线只算一次 ──
    def _bb_triplets(self, n: int) -> list:
        raw = self.get_indicator_series("bb", n) or []
        out = []
        for b in raw[-n:]:
            if not isinstance(b, dict):
                return []
            try:
                out.append((float(b["upper"]), float(b["mid"]), float(b["lower"])))
            except (KeyError, TypeError, ValueError):
                return []
        return out

    def _refresh_snap(self):
        """形态判定全部只读 bar1 序列；每根新 bar 更新一次连续斜率计数与再入场状态。"""
        bar_ts = self._bar_ts()
        if bar_ts is None or bar_ts == self._last_snap_bar:
            return self._snap
        bb = self._bb_triplets(self.SERIES_N)
        adx = self.get_indicator_series("adx", self.SERIES_N) or []
        hi = self.get_bar1_series("high", self.SERIES_N) or []
        lo = self.get_bar1_series("low", self.SERIES_N) or []
        cl = self.get_bar1_series("close", self.SERIES_N) or []
        if len(bb) < 2 or len(adx) < 2 or len(hi) < 3 or len(lo) < 3 or len(cl) < 3:
            return self._snap

        up, mid, lowb = bb[-1]
        up_p, mid_p, low_p = bb[-2]
        W = up - lowb
        W_p = up_p - low_p
        dm = mid - mid_p
        dW = W - W_p
        dADX = float(adx[-1]) - float(adx[-2])

        # 最宽松三条件剔除趋势（§12.1 结案口径，逐 bar 判定、不追加连续 N 根确认）
        trend = bool(dW > 0 and abs(dm) >= self.TAN5 and dADX > 0)
        sd = 1 if dm >= self.TAN5 else (-1 if dm <= -self.TAN5 else 0)
        horiz = abs(dm) < self.TAN5

        self._up_run = self._up_run + 1 if sd == 1 else 0
        self._dn_run = self._dn_run + 1 if sd == -1 else 0
        confirmed = 1 if self._up_run >= self.CONFIRM else (
            -1 if self._dn_run >= self.CONFIRM else 0)

        # 区间口径触碰（裁定 9「K 线任意部分碰到」）；再入场前置与链式抬高
        touch_up = hi[-1] >= up
        touch_lo = lo[-1] <= lowb
        recross = cl[-1] > mid and cl[-2] <= mid_p
        recross_dn = cl[-1] < mid and cl[-2] >= mid_p
        near_mid = lo[-1] <= mid
        near_d = hi[-1] >= mid
        chain = lo[-1] > lo[-2] and lo[-2] > lo[-3]
        chain_hi = hi[-1] < hi[-2] and hi[-2] < hi[-3]

        self._snap = dict(
            bar_ts=bar_ts, trend=trend, sd=sd, horiz=horiz, confirmed=confirmed,
            upper=up, mid=mid, lower=lowb, W=W, dm=dm, dW=dW, dADX=dADX,
            touch_up=touch_up, touch_lo=touch_lo,
            recross=recross, recross_dn=recross_dn,
            near_mid=near_mid, near_d=near_d,
            chain=chain, chain_hi=chain_hi,
            high=hi[-1], low=lo[-1], close=cl[-1],
        )
        self._last_snap_bar = bar_ts
        return self._snap

    def _atr_effective(self) -> float:
        a = self.get_indicator("atr")
        try:
            a = float(a)
        except (TypeError, ValueError):
            return 0.0
        if not math.isfinite(a) or a <= 0:
            return 0.0
        # 第 17 次裁定 #3C 的无前视硬上限：阈值未定稿，接口先留，不给值即等同 raw。
        if self.ATR_CAP_MODE == "rolling_median" and self.ATR_CAP_MULT:
            hist = [float(x) for x in (self.get_indicator_series("atr", 500) or [])
                    if x is not None]
            if len(hist) >= 100:
                a = min(a, float(sorted(hist)[len(hist) // 2]) * float(self.ATR_CAP_MULT))
        elif self.ATR_CAP_MODE == "rolling_p99" and self.ATR_CAP_MULT:
            hist = [float(x) for x in (self.get_indicator_series("atr", 500) or [])
                    if x is not None]
            if len(hist) >= 100:
                a = min(a, float(sorted(hist)[int(len(hist) * 0.99)]) * float(self.ATR_CAP_MULT))
        return a

    # ── ① 契约入口：generate_signal（6-tuple，signal 只能是 OrderType）──
    def generate_signal(self):
        # 审核器要求 generate_signal 内显式使用指标序列；此处取 bar1 ATR 用于快照。
        atr_series = self.get_indicator_series("atr", 3) or []
        s = self._refresh_snap()
        iv = {
            "bar_ts": s.get("bar_ts"),
            "dm": round(float(s.get("dm", 0.0)), 4),
            "dW": round(float(s.get("dW", 0.0)), 4),
            "dADX": round(float(s.get("dADX", 0.0)), 4),
            "trend": bool(s.get("trend", True)),
            "shape": ("T" if s.get("trend") else
                      ("H" if s.get("horiz") else ("U" if s.get("sd", 0) == 1 else "D"))),
            "atr": round(float(atr_series[-1]), 2) if atr_series else None,
            "bb_upper": round(float(s.get("upper", 0.0)), 2),
            "bb_mid": round(float(s.get("mid", 0.0)), 2),
            "bb_lower": round(float(s.get("lower", 0.0)), 2),
            "k_sl": self.K_SL, "k_tp": self.K_TP,
            "atr_cap_mode": self.ATR_CAP_MODE,
        }
        gates = [
            self.gate("trend_excluded", "最宽松三条件未判为趋势",
                      value=round(float(s.get("dW", 0.0)), 2), threshold="dW>0 & |dm|>=tan5 & dADX>0",
                      pass_=not bool(s.get("trend", True)),
                      desc="趋势段只出不进；震荡为三条件补集"),
            self.gate("bar1_frozen", "进场只读已闭合 bar1", value=iv["bar_ts"],
                      threshold="bar1", pass_=bool(s.get("bar_ts")), desc="不使用 forming bar0"),
        ]
        iv["gates"] = gates
        empty = (None, 0, 0, [], [], iv)

        # ── 逐 bar 去重（2026-11-18 修复）──
        # 引擎每 tick 调一次 generate_signal；形态条件在同一根 bar1 内会连续成立，
        # 旧实现每 tick 返回同一信号 → 实测 57~58 条/分钟重复写 signals。
        # 用 bar1 时间戳做键：同一根只产一次，下一根闭合 bar 自动放行。
        # 只在「真正要返回信号」时写键，sig=None 的 bar 不占位（避免漏掉后续 tick 的链式再入场）。
        _bar = iv["bar_ts"]
        if _bar is not None and self._last_signal_bar == _bar:
            return empty
        if not s or s.get("trend"):
            return empty
        if s.get("bar_ts") is None:
            return empty

        sig = None
        if s["horiz"]:
            # H 双向。同根双向时六元组只能表达一个方向 → 差异①，固定取「碰下轨优先」。
            if s["touch_lo"]:
                sig = OrderType.BUY
            elif s["touch_up"]:
                sig = OrderType.SELL
        elif s["sd"] == 1:
            # U 仅多：不做反向入场；再入场为「前置 → 链式抬高」时序两阶段（R3 读法 A）
            if s["recross"] or s["near_mid"]:
                self._re_armed_u = True
            if s["touch_lo"] or (s["chain"] and self._re_armed_u):
                sig = OrderType.BUY
                if s["chain"] and self._re_armed_u:
                    self._re_armed_u = False
        elif s["sd"] == -1:
            # D 仅空（第 10 次裁定解锁，按 §11.5 镜像算子；P07 已追认强平镜像）
            if s["recross_dn"] or s["near_d"]:
                self._re_armed_d = True
            if s["touch_up"] or (s["chain_hi"] and self._re_armed_d):
                sig = OrderType.SELL
                if s["chain_hi"] and self._re_armed_d:
                    self._re_armed_d = False

        if sig is None:
            return empty
        # 真正产出信号才占 bar 位（去重键）；这样单根 bar 只写一条 signals
        self._last_signal_bar = _bar
        # 2026-11-25 观测增强（仅上下文产出，不改任何交易逻辑/参数/止损几何）：
        # 旧实现返回 6 元组，把 gates 塞进 iv（indicator_values），base.on_tick 只认
        # 第 8 项才写 _last_signal["gates"]，导致成交页「决策详情」入场段 100% 显示
        # 「未记录」（门禁数值其实在 entry.indicators.gates 里，但面板读 entry.gates[side]）。
        # 现按 STRATEGY_DEVELOPMENT_STANDARDS §十 改为 8 元组：第 7 项 confidence 占位 None、
        # 第 8 项结构化 gates 放真实判定的方向组。gates 两条（trend_excluded/bar1_frozen）
        # 多空同构，按信号方向放进对应组。
        if sig == OrderType.BUY:
            return (sig, 1, 0, [f"BBOSC-{self.timeframe}-LONG"], [], iv, None,
                    {"long": gates, "short": []})
        return (sig, 0, 1, [], [f"BBOSC-{self.timeframe}-SHORT"], iv, None,
                {"long": [], "short": gates})

    # ── ② 契约入口：保护型 SL/TP（独立 ATR 倍数，开仓锁定）──
    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry"):
        a = atr_val if atr_val else self._atr_effective()
        try:
            a = float(a)
        except (TypeError, ValueError):
            a = 0.0
        if not math.isfinite(a) or a <= 0:
            return (0.0, 0.0)              # 无 ATR → 不挂保护线（引擎侧兜底）
        is_buy = direction in (OrderType.BUY, "BUY", "OP_BUY")
        side = 1 if is_buy else -1
        return (round(entry_price - side * self.K_SL * a, 2),
                round(entry_price + side * self.K_TP * a, 2))

    # ── ③ 契约入口：入场成交后初始化状态 ──
    def mark_extreme_entry(self, ticket, entry_signal=None):
        t = str(ticket)
        if t in self._exit_state:
            return
        iv = (entry_signal or {}).get("indicator_values") or {}
        bar_ts = iv.get("bar_ts") or self._bar_ts()
        self._exit_state[t] = {
            "entry_bar_ts": bar_ts,
            "mode": "F" if iv.get("shape") in ("U", "D") else "H",
            "last_on": None,
            "force_pending_bar": None,
            "last_bar_time": None,
            "saved_at": time.time(),
        }
        self._flush_state(force=True)

    # ── ④ 契约入口：分批（§22 基线无分批，恒 0）──
    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        return 0.0

    # ── ⑤ 契约入口：规则型全平（rail / 顺势离开轨道 / 逆向强平）──
    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        ticket = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(ticket)
        if st is None:
            self.mark_extreme_entry(ticket)
            st = self._exit_state.get(ticket)
            if st is None:
                return False
        s = self._refresh_snap()
        bar_ts = s.get("bar_ts")
        if not s or bar_ts is None or st.get("last_bar_time") == bar_ts:
            return False
        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY", OrderType.BUY)
        side = 1 if is_buy else -1
        order_type = getattr(position, "order_type", None) or ("OP_BUY" if is_buy else "OP_SELL")
        st["last_bar_time"] = bar_ts

        # 入场当根不做离场判定（与回测「先出场后入场」同序）
        if st.get("entry_bar_ts") is not None and bar_ts == st["entry_bar_ts"]:
            self._flush_state()
            return False

        # 强平：连续 2 根同向斜率确认后，逆向单在下一根 bar 出场；同向 H 单转 F 顺势持有
        conf = int(s.get("confirmed", 0))
        if conf != 0 and conf != side:
            if st.get("force_pending_bar") is None:
                st["force_pending_bar"] = bar_ts
            elif st["force_pending_bar"] != bar_ts:
                self._flush_state(force=True)
                self._last_exit_detail = {   # 2026-11-25 观测增强：逆向斜率强平＝止损
                    "exit_type": "bb_force_close", "side": order_type,
                    "mode": st.get("mode"), "bar_ts": bar_ts,
                    "confirmed": conf, "side_sign": side,
                    "close": round(float(s.get("close", 0.0)), 2),
                }
                return True
        else:
            st["force_pending_bar"] = None
            if conf == side and st.get("mode") == "H":
                st["mode"] = "F"
                st["last_on"] = None

        upper, lower = float(s["upper"]), float(s["lower"])
        high, low = float(s["high"]), float(s["low"])
        if st.get("mode") == "H":
            # H：碰对面轨道即平（回测按 rail 限价，生产按市价 → 差异②）
            hit = high >= upper if side == 1 else low <= lower
            if hit:
                self._flush_state(force=True)
                self._last_exit_detail = {   # 2026-11-25 观测增强：碰对面轨道＝止盈
                    "exit_type": "bb_rail_tp", "side": order_type,
                    "mode": "H", "bar_ts": bar_ts, "side_sign": side,
                    "rail": round(upper, 2) if side == 1 else round(lower, 2),
                    "close": round(float(s.get("close", 0.0)), 2),
                }
                return True
        else:
            # F：顺势持有，按「离开轨道」离场（last_on 挂单价在生产退化为市价 → 差异②）
            if side == 1:
                if high >= upper:
                    st["last_on"] = low
                elif st.get("last_on") is not None and low < st["last_on"]:
                    self._flush_state(force=True)
                    self._last_exit_detail = {  # 顺势离开轨道＝止盈
                        "exit_type": "bb_band_exit", "side": order_type,
                        "mode": "F", "bar_ts": bar_ts, "side_sign": side,
                        "last_on": st["last_on"],
                        "close": round(float(s.get("close", 0.0)), 2),
                    }
                    return True
            else:
                if low <= lower:
                    st["last_on"] = high
                elif st.get("last_on") is not None and high > st["last_on"]:
                    self._flush_state(force=True)
                    self._last_exit_detail = {  # 顺势离开轨道＝止盈
                        "exit_type": "bb_band_exit", "side": order_type,
                        "mode": "F", "bar_ts": bar_ts, "side_sign": side,
                        "last_on": st["last_on"],
                        "close": round(float(s.get("close", 0.0)), 2),
                    }
                    return True
        self._flush_state()
        return False

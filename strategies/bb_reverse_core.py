# -*- coding: utf-8 -*-
"""bb_reverse · 共用逻辑层（H1 / M30 两薄壳共享，不是策略本身）。

本模块不继承 BaseStrategy、无 name，scanner 不注册；两个薄壳显式转发契约入口
（AST 审核只看薄壳本类，不认 mixin）。逻辑只此一份，避免双周期漂移。

【v2 · 2026-11-26 22:20 用户裁定】彻底重构 v1 的「ADX>40 两K反向反手」：
  入场 = research/bb_rule_v2_rebuild.py::decide 三分支（薄壳 STRICT_RAIL 切换）：
    A. ADX升 且 >=40：衰竭/两K反向 -> 高位反手(HI_REVERSE，上轨空/下轨多)；
       否则主动DI增 -> 顺势(HI_TREND)；其余不交易。
    B. ADX降：STRICT_RAIL=True(M30) 必须先真实触上/下轨；
       STRICT_RAIL=False(H1) 允许中轨(ADX降中轨FADE单，回测 H1 +1641.7 的来源)。
       再用用户 8 组合映射方向，家族 FADE。
    C. ADX升 且 <40：8 组合，家族 TREND(v3增) / FADE(v3减)。
  出场 = 薄壳 EXIT_MODE 切换：
    "base" (H1)：中轨不平、持到对侧轨 + mid_seen 闸 + 硬止损 + 超时24根。
    "v4"  (M30)：顺势(TREND/HI_TREND)回踩同侧轨动能不减全仓续、衰减半仓出；
                 逆势(FADE/HI_REVERSE)到中轨动能不减半仓出、衰减全仓出；
                 横盘3根强制减半 + 离轨全平 + 对侧轨全平 + 超时48根。
    动能定义：ADX >= 入场ADX 且 持仓方向DI >= 入场DI（用户 R1）。
    硬止损一律服务器侧 K_SL×ATR(bar1 冻结)；K_TP=99 禁用引擎 ATR 止盈抢先。

【2x2 矩阵实证（research/bb_grid_fill_out.txt）】
  H1 含中轨+base 净+5025 PF1.442（严格+v4 仅+2504；含中轨+v4 +2633，保留率7.9%）
  M30 严格+v4 净+1112 PF1.197（含中轨+v4 反降+1018）
  → H1 选「含中轨+base」、M30 选「严格+v4」，两组合不叠加。M15 暂缓。

【指标契约】进场只读 bar1 已闭合快照：
  get_indicator_series("adx"/"pdi"/"ndi"/"bb"/"atr") + get_bar1_series("open"/"high"/"low"/"close")；
  禁止 candles[-1]、get_tick*、自算 talib。出场钩子可用实时价 bid/ask。
  逐 bar 去重（_last_signal_bar / last_bar_time / partial_bar）；出场状态落盘 data/strategy_state。
  PROTECTION_TICK=False（策略自己接管 SL 与出场钩子，不让引擎保护层劫持）。

【v3 · 2026-11-27 21:12 用户裁定：去掉中轨入场】
  在 _decide() 入口加总闸 BLOCK_MID_ENTRY：rail==mid 一律不进场。
  原因：v2 只有 ADX降 FADE 分支受 STRICT_RAIL 约束，ADX≥40 的 HI_REVERSE/HI_TREND
        与 ADX升<40 的 TREND 三分支都不检查 rail，中轨照样开（实盘 261126013 追高单同族）。
  总闸覆盖所有分支，H1/M30 都生效（薄壳可用 BLOCK_MID_ENTRY=False 回滚）。
  实证（research/bb_mid_entry_removal.py）：H1 −1968（中轨单 FADE+1642/TREND+268 是盈利主力，
  用户仍裁定去掉）/ M30 +267（中轨单净亏 −363）/ M15 +26。出场逻辑不变。

【v4 · 2026-11-30 用户裁定：单独修 direction 回填 bug（P81）】
  generate_signal 原先在 _decide() 之前就把 iv["direction"]=d 写死为初始 0，
  而引擎 mark_extreme_entry 依赖该键决定 di_key（多单应 pdi / 空单 ndi）。
  后果：所有票 di_key 恒为 ndi，多单动能判定用错 DI——回测脚本用正确 DI
  （bb_exit_v4.py: "pdi" if d==1 else "ndi"），线上用错误 DI，造成回测/实盘口径分裂。
  修复：把 iv["direction"] 回填移到 _decide() 之后，与 family/note 统一收口。
  实证（research/bb_direction_fix_impact_out.txt）：M30 修复后 +1119/PF1.195 vs
  现状 +827/PF1.150（净 +292，差异全在多单 82 笔，空单不变）；H1 base 不读 DI，零影响。
  magic 不变（纯 bug 修复，延续 v2→v3 先例）。

v1 备份：strategies/backup/bb_reverse_core.py.bak.20261126_v1
v2 备份：strategies/backup/bb_reverse_core.py.bak.20261127_pre_midblock
v3 备份：strategies/backup/bb_reverse_core.py.bak.20261130_pre_dirfix
"""
import json
import logging
import math
import os
import threading
import time

from core.bridge import OrderType

logger = logging.getLogger(__name__)

TREND_FAM = ("TREND", "HI_TREND")


class BBReverseMixin:
    """bb_reverse v2：入场三分支 + 出场 base/v4 双模式。"""

    SERIES_N = 4
    K_SL = 1.5                 # 薄壳覆盖：H1=1.5 / M30=1.0
    K_TP = 99.0                # 对侧轨/超时主导，禁用引擎 ATR 止盈抢先
    ADX_HIGH = 40.0
    TIMEOUT_BARS = 24          # 薄壳覆盖 M30=48
    STRICT_RAIL = False        # H1=False(含中轨) / M30=True(严格先触外轨)
    BLOCK_MID_ENTRY = True     # v3 总闸：rail==mid 一律不进场（用户 2026-11-27 裁定去掉中轨）
    EXIT_MODE = "base"         # H1=base / M30=v4

    PROTECTION_TICK = False
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 7 * 24 * 3600
    STATE_MAX_TICKETS = 50

    # ── 生命周期 ──
    def _br_init(self):
        self._exit_state = {}
        self._state_lock = threading.Lock()
        self._last_flush_ts = 0.0
        self._last_snap_bar = None
        self._snap = {}
        self._last_signal_bar = None
        self._load_state()

    def _bar_ts(self):
        return self.candles[-2].time if len(self.candles) >= 2 else None

    # ── 出场状态持久化 ──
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
        except Exception as e:
            logger.warning(f"[{self.name}] 加载出场状态失败：{e}")

    def _flush_state(self, force=False):
        now = time.time()
        with self._state_lock:
            if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                return
            tmp = self._state_path() + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"tickets": self._exit_state}, f, ensure_ascii=False)
                os.replace(tmp, self._state_path())
                self._last_flush_ts = now
            except Exception as e:
                logger.warning(f"[{self.name}] 保存出场状态失败：{e}")

    # ── bar1 快照 ──
    def _bb_triplets(self, n):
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
        """每根新 bar 更新一次；全部读 bar1 序列。"""
        bar_ts = self._bar_ts()
        if bar_ts is None or bar_ts == self._last_snap_bar:
            return self._snap
        bb = self._bb_triplets(self.SERIES_N)
        adx = self.get_indicator_series("adx", self.SERIES_N) or []
        pdi = self.get_indicator_series("pdi", self.SERIES_N) or []
        ndi = self.get_indicator_series("ndi", self.SERIES_N) or []
        op = self.get_bar1_series("open", self.SERIES_N) or []
        hi = self.get_bar1_series("high", self.SERIES_N) or []
        lo = self.get_bar1_series("low", self.SERIES_N) or []
        cl = self.get_bar1_series("close", self.SERIES_N) or []
        if len(bb) < 2 or len(adx) < 2 or len(pdi) < 2 or len(ndi) < 2 \
                or len(op) < 2 or len(hi) < 2 or len(lo) < 2 or len(cl) < 2:
            return self._snap
        up, mid, lowb = bb[-1]
        up_p, mid_p, lowb_p = bb[-2]        # 前根轨道：判「前根收轨外」必须用前根自己的轨
        self._snap = dict(
            bar_ts=bar_ts, upper=up, mid=mid, lower=lowb,
            upper_p=up_p, mid_p=mid_p, lower_p=lowb_p,
            adx=float(adx[-1]), adx_p=float(adx[-2]),
            pdi=float(pdi[-1]), pdi_p=float(pdi[-2]),
            ndi=float(ndi[-1]), ndi_p=float(ndi[-2]),
            o0=float(op[-1]), c0=float(cl[-1]), hi0=float(hi[-1]), lo0=float(lo[-1]),
            op=float(op[-2]), cp=float(cl[-2]), hp=float(hi[-2]), lp=float(lo[-2]),
        )
        self._last_snap_bar = bar_ts
        return self._snap

    def _atr_effective(self):
        a = self.get_indicator("atr")
        try:
            a = float(a)
        except (TypeError, ValueError):
            return 0.0
        return a if math.isfinite(a) and a > 0 else 0.0

    # ── 入场规则（v2 三分支）──
    def _rail(self, s):
        """触轨判定（与 research/bb_deep_data.rail 同口径）：high>=up / low<=lo / 跨mid。"""
        if s["hi0"] >= s["upper"]:
            return "up"
        if s["lo0"] <= s["lower"]:
            return "down"
        if s["lo0"] <= s["mid"] <= s["hi0"]:
            return "mid"
        return None

    def _exhaust(self, s):
        """衰竭 = 触轨时长影 >= 50%（冲高回落/轨外动能衰减）。"""
        rng = s["hi0"] - s["lo0"]
        if rng <= 0:
            return False
        if s["hi0"] >= s["upper"]:
            return (s["hi0"] - max(s["o0"], s["c0"])) / rng >= 0.5
        if s["lo0"] <= s["lower"]:
            return (min(s["o0"], s["c0"]) - s["lo0"]) / rng >= 0.5
        return False

    def _two_bar_reverse(self, s):
        """前根收轨外 + 本根收轨内 + 两根反向。返回 'up'/'down'/None。"""
        cp, op = s["cp"], s["op"]
        up_p, lowb_p = s["upper_p"], s["lower_p"]
        up, lowb = s["upper"], s["lower"]
        if cp > up_p and s["c0"] < up and cp >= op and s["c0"] < s["o0"]:
            return "up"       # 前阳收上轨外 + 本阴收回轨内 -> 做空
        if cp < lowb_p and s["c0"] > lowb and cp <= op and s["c0"] > s["o0"]:
            return "down"     # 前阴收下轨外 + 本阳收回轨内 -> 做多
        return None

    def _user8(self, s):
        """用户 8 组合。返回 +1/-1/0，与 research/bb_entry_exit_enum_ea.user_action 同口径。"""
        v1 = s["adx"] > s["adx_p"]
        v2 = s["pdi"] > s["ndi"]
        win = "pdi" if v2 else "ndi"
        v3 = s[win] > (s["pdi_p"] if win == "pdi" else s["ndi_p"])
        if v1:
            if v2:
                return 1 if v3 else 0
            return -1 if v3 else 0
        if v2:
            return 0 if v3 else -1
        return -1 if v3 else 0

    def _decide(self, s):
        """v3 入场：返回 (d, family, note) 或 (0, None, note)。
        v3 总闸：BLOCK_MID_ENTRY=True 时 rail==mid 一律不进（覆盖三个原泄漏分支）。"""
        rail = self._rail(s)
        if rail is None:
            return (0, None, "no_rail")
        if self.BLOCK_MID_ENTRY and rail == "mid":
            return (0, None, "mid_blocked_total")
        v1 = s["adx"] > s["adx_p"]
        v2 = s["pdi"] > s["ndi"]
        win = "pdi" if v2 else "ndi"
        v3 = s[win] > (s["pdi_p"] if win == "pdi" else s["ndi_p"])
        adx = s["adx"]
        ex = self._exhaust(s)
        rev = self._two_bar_reverse(s)
        if adx >= self.ADX_HIGH and v1:              # ADX升 且 >=40
            if ex or rev:                             # 高位反手
                d = -1 if rail == "up" else (1 if rail == "down" else (-1 if v2 else 1))
                return (d, "HI_REVERSE", f"ex={ex},rev={rev},rail={rail}")
            if v3:                                    # 高位顺势
                return (1 if v2 else -1, "HI_TREND", f"ADX升DI增,rail={rail}")
            return (0, None, "hi_no_signal")
        if not v1:                                    # ADX降
            if self.STRICT_RAIL and rail not in ("up", "down"):
                return (0, None, "fade_mid_blocked")
            d = self._user8(s)
            if d == 0:
                return (0, None, "fade_no_signal")
            return (d, "FADE", f"rail={rail}")
        # ADX升 且 <40
        d = self._user8(s)
        if d == 0:
            return (0, None, "lo_no_signal")
        return (d, "TREND" if v3 else "FADE", f"rail={rail}")

    # ── ① 契约入口：generate_signal（8 元组，signal 仅 OrderType）──
    def generate_signal(self):
        atr_series = self.get_indicator_series("atr", 3) or []
        s = self._refresh_snap()
        d, family, note = 0, None, "no_snap"   # 先初始化；direction 在 _decide() 后回填
        iv = dict(bar_ts=s.get("bar_ts"), adx=round(float(s.get("adx", 0)), 2),
                  pdi=round(float(s.get("pdi", 0)), 2), ndi=round(float(s.get("ndi", 0)), 2),
                  upper=round(float(s.get("upper", 0)), 2),
                  mid=round(float(s.get("mid", 0)), 2),
                  lower=round(float(s.get("lower", 0)), 2),
                  k_sl=self.K_SL, k_tp=self.K_TP,
                  exit_mode=self.EXIT_MODE, strict_rail=self.STRICT_RAIL,
                  atr=round(float(atr_series[-1]), 2) if atr_series else None)
        gates = []
        signal = None
        bar_ts = s.get("bar_ts")
        if bar_ts and "upper" in s and "adx" in s and bar_ts != self._last_signal_bar:
            d, family, note = self._decide(s)
            gates = [self.gate("adx_zone", f"ADX={s['adx']:.1f} rail={self._rail(s)}",
                               value=round(s["adx"], 2), threshold=self.ADX_HIGH),
                     self.gate("direction", f"决策={d} 家族={family} ({note})",
                               value=d, threshold=1)]
            if d != 0:
                signal = OrderType.BUY if d == 1 else OrderType.SELL
                self._last_signal_bar = bar_ts
        # v4 修复：direction 必须与 family/note 一样在 _decide() 之后回填。
        # 原先在 iv=dict(...) 里用初始 d=0 写死，导致 mark_extreme_entry 恒取 ndi，
        # 多单动能判定用错 DI（回测用 pdi），是回测/实盘口径分裂的根因之一。
        iv["direction"] = d
        iv["rule"] = family or "no_trade"
        iv["family"] = family
        iv["note"] = note
        tag = f"BBREV-{self.timeframe}-{'LONG' if signal == OrderType.BUY else 'SHORT'}"
        return (signal, 1 if signal == OrderType.BUY else 0,
                1 if signal == OrderType.SELL else 0,
                [tag] if signal == OrderType.BUY else [],
                [tag] if signal == OrderType.SELL else [], iv, None,
                {"long": gates if signal == OrderType.BUY else [],
                 "short": gates if signal == OrderType.SELL else []})

    # ── ② 契约入口：SL/TP ──
    def get_dynamic_sl_tp(self, direction, entry_price, atr_val=None, position_type="entry"):
        a = atr_val if atr_val else self._atr_effective()
        try:
            a = float(a)
        except (TypeError, ValueError):
            a = 0.0
        if not math.isfinite(a) or a <= 0:
            return (0.0, 0.0)
        side = 1 if direction in (OrderType.BUY, "BUY", "OP_BUY") else -1
        return (round(entry_price - side * self.K_SL * a, 2),
                round(entry_price + side * self.K_TP * a, 2))

    # ── ③ 成交后初始化出场状态 ──
    def mark_extreme_entry(self, ticket, entry_signal=None):
        t = str(ticket)
        if t in self._exit_state:
            return
        iv = (entry_signal or {}).get("indicator_values") or {}
        # 引擎 _entry_signal_data[ticket] 无 signal/price 键，方向由 iv["direction"] 传递
        try:
            d = int(iv.get("direction") or 0)
        except (TypeError, ValueError):
            d = 0
        di_key = "pdi" if d == 1 else "ndi"
        adx0 = float(iv.get("adx") or 0.0)
        di0 = float(iv.get(di_key) or 0.0)
        self._exit_state[t] = dict(
            entry_bar_ts=iv.get("bar_ts") or self._bar_ts(),
            entry=0.0,          # 成交价引擎快照未传；出场比较改用 position.open_price
            family=iv.get("family"),
            di_key=di_key,
            adx0=adx0,
            di0=di0,
            rail=self._rail(self._snap) if self._snap else None,
            mid_seen=False, last_bar_time=None, partial_bar=None,
            act_done=False, mid_touch=None, saved_at=time.time())
        self._flush_state(force=True)

    # ── ④ 分批：base 恒 0；v4 顺势衰减/逆势动能不减 -> 半仓 ──
    def check_partial_exit(self, position, bid, ask):
        if self.EXIT_MODE != "v4":
            return 0.0
        st, s, bar_ts = self._exit_ctx(position)
        if st is None or s is None or bar_ts is None:
            return 0.0
        if st.get("partial_bar") == bar_ts:          # 本 bar 已半仓过（每 tick 都调，必须去重）
            return 0.0
        action, _ = self._eval_v4(st, s, position, bar_ts)
        if action == "half":
            st["partial_bar"] = bar_ts
            self._flush_state(force=True)
            return 0.5
        return 0.0

    # ── ⑤ 全平：base 对侧轨；v4 全平条件 ──
    def check_ema20_exit(self, position, bid, ask):
        ticket = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(ticket)
        if st is None:
            self.mark_extreme_entry(ticket)
            st = self._exit_state.get(ticket)
            if st is None:
                return False
        s = self._refresh_snap()
        bar_ts = s.get("bar_ts")
        if not s or bar_ts is None:
            return False
        if st.get("entry_bar_ts") is not None and bar_ts == st["entry_bar_ts"]:
            return False
        reason = None
        if self.EXIT_MODE == "v4":
            action, why = self._eval_v4(st, s, position, bar_ts)
            if action == "full":
                reason = why
        else:
            if st.get("last_bar_time") == bar_ts:
                return False
            st["last_bar_time"] = bar_ts
            is_buy = self._is_buy(position)
            mid = float(s.get("mid", 0))
            lo_t, hi_t = float(s.get("lo0", 0)), float(s.get("hi0", 0))
            if lo_t <= mid <= hi_t:
                st["mid_seen"] = True
            up, lowb = float(s.get("upper", 0)), float(s.get("lower", 0))
            hit_tgt = (hi_t >= up) if is_buy else (lo_t <= lowb)
            if st["mid_seen"] and hit_tgt:
                reason = "br_rail_tp"
            elif st.get("entry_bar_ts") and self._bars_since(st["entry_bar_ts"], bar_ts) >= self.TIMEOUT_BARS:
                reason = "br_timeout"
        if reason:
            st["reason"] = reason
            self._flush_state(force=True)
            self._last_exit_detail = dict(
                exit_type=reason, side=getattr(position, "order_type", None),
                strategy=self.name, mode=self.EXIT_MODE, bar_ts=bar_ts)
            logger.info(f"[{self.name}] {ticket} 平仓 {reason} bar={bar_ts}")
            return True
        self._flush_state()
        return False

    # ── v4 出场状态机（每 bar 判定，逐 tick 幂等）──
    def _exit_ctx(self, position):
        ticket = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(ticket)
        if st is None:
            return (None, None, None)
        s = self._refresh_snap()
        return (st, s, s.get("bar_ts") if s else None)

    def _is_buy(self, position):
        return getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY", OrderType.BUY)

    def _eval_v4(self, st, s, position, bar_ts):
        """返回 (action, reason)，action in none/half/full。

        逐 tick 被调用（引擎每 tick 先 partial 后 ema20），设计：
          - 状态转移（act_done / mid_touch / pending）每根 bar 只做一次；
          - 全平条件（离轨 / 对侧轨 / 超时 / FADE_full）每 tick 都可达，
            不被 partial 调用消费掉，否则同 bar 的全平会被吞。
        """
        is_buy = self._is_buy(position)
        adx = float(s.get("adx", 0))
        di_key = st.get("di_key") or ("pdi" if is_buy else "ndi")
        di_now = float(s.get(di_key, 0))
        adx0, di0 = float(st.get("adx0") or 0), float(st.get("di0") or 0)
        mom = adx >= adx0 and di_now >= di0
        up, mid, lowb = float(s.get("upper", 0)), float(s.get("mid", 0)), float(s.get("lower", 0))
        hi_t, lo_t, c0 = float(s.get("hi0", 0)), float(s.get("lo0", 0)), float(s.get("c0", 0))
        hm = lo_t <= mid <= hi_t
        rail = st.get("rail")
        same = ((hi_t >= up) if rail == "up" else
                (lo_t <= lowb) if rail == "down" else hm) if rail else False
        oppo = ((lo_t <= lowb) if rail == "up" else
                (hi_t >= up) if rail == "down" else
                (hi_t >= up or lo_t <= lowb)) if rail else False
        is_trend = st.get("family") in TREND_FAM

        # ---- Phase 1：每 bar 一次的状态转移，结果存 pending ----
        if st.get("last_bar_time") != bar_ts:
            st["last_bar_time"] = bar_ts
            st["pending_action"] = "none"
            st["pending_reason"] = ""
            if not st.get("act_done"):
                if is_trend and same:
                    st["act_done"] = True
                    if not mom:
                        st["pending_action"] = "half"
                        st["pending_reason"] = "TREND_half"
                    # 动能不减 -> 全仓续持
                elif (not is_trend) and hm:
                    st["act_done"] = True
                    if mom:
                        st["pending_action"] = "half"
                        st["pending_reason"] = "FADE_half"
                    else:
                        st["pending_action"] = "full"
                        st["pending_reason"] = "FADE_full"
                # 横盘3根强制减半
                if hm and st.get("mid_touch") is None:
                    st["mid_touch"] = bar_ts
                if st.get("mid_touch") is not None and not st.get("act_done") \
                        and self._bars_since(st["mid_touch"], bar_ts) >= 3:
                    st["act_done"] = True
                    st["pending_action"] = "half"
                    st["pending_reason"] = "FADE_flat_half"

        # ---- Phase 2：全平条件每 tick 可达（离轨优先于对侧轨）----
        rail_close = float(getattr(position, "open_price", 0) or 0)
        if c0 > up or c0 < lowb:
            bad = (c0 > rail_close) if not is_buy else (c0 < rail_close)
            if bad:
                return ("full", "leave_bb")
        if oppo:
            return ("full", "target")
        if st.get("entry_bar_ts") and self._bars_since(st["entry_bar_ts"], bar_ts) >= self.TIMEOUT_BARS:
            return ("full", "timeout")

        # ---- Phase 3：本 bar 的动能决策 ----
        return (st.get("pending_action") or "none", st.get("pending_reason") or "")

    def _bars_since(self, t0, t1):
        """用 bar 时间戳差估根数：按周期秒数换算。"""
        try:
            sec = {"H1": 3600, "M30": 1800, "M15": 900}.get(
                getattr(self, "default_timeframe", ""), 3600)
            return max(0, int((float(t1) - float(t0)) / sec))
        except (TypeError, ValueError):
            return 0

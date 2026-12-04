"""
fish BB 假突破反转 —— M30 / H1 两个周期共用的信号与出场核心
==============================================================
本模块只定义 `FishBBCoreMixin`（不是策略、不继承 BaseStrategy），
具体策略由 20261123_fish_bb_reversal_m30_v1.py / 20261123_fish_bb_reversal_h1_v1.py
继承并显式转发契约钩子。所有参数由子类类常量覆盖。

回测依据：research/fish_bb_reversal_entry_study.md 第十~十四节；
          backtest/fish_bb_reversal_final_v1.py / fish_bb_reversal_atr_stop.py。

【数据契约】
- 进场只用已闭合 bar1：K 线取 get_bar1_series(...)，指标取 get_indicator() /
  get_indicator_series()（DataFactory bar1 冻结快照）；禁止 forming bar0 / 自算 talib。
- 出场形态也按 bar1 收盘判断；逐 tick 的 SL/保本/trail 交给引擎保护层，本模块不重复实现。
- 历史序列盼长度不足或指标缺失时一律 FAIL-CLOSED（不出信号 / 不强行出场）。

【规则摘要（做空为例，做多对称）】
1. 入场：过去 1~3 根有 bar b 收盘破 BB 上轨；在 b+1~b+3 首次回落到「回落根自己的上轨」下方；
   回落根 ADX∈[20,25)；M30 另需 BB 窄带（过去 100 根中位），H1 另需回落根阴线实体。
2. 到中轨：+DI 降 & -DI 升（近 3 根）且 |DI+ - DI-| ≤ 3 → 持有等下轨，否则离场。
3. 到下轨：观察 2 根，ADX 较触轨根放大 ≥ AMP 且中轨同向（|Δmid|/bandwidth ≥ 0.3%）
   → 续持到收盘反向穿越中轨 / ADX 连续 2 根回落 / 续持满 60 根；否则观察末离场。
4. 无时间止损；硬 SL = entry ∓ SL_ATR_MULT × ATR0 由 get_dynamic_sl_tp 挂服务器侧；
   引擎保护层（BE1 / 分批2平50% / 分批后 trail1.5 / 未分批 trail2.5）强制接管。
"""
import json
import logging
import math
import os
import threading
import time
from statistics import median

from core.bridge import OrderType

logger = logging.getLogger(__name__)


class FishBBCoreMixin:
    """M30/H1 共用的进出场实现（子类须提供 name / 参数类常量）。"""

    # ── 入场参数（子类可覆盖） ──
    ENTRY_MODE = "narrow"          # "narrow" = 滚动窄带；"yin" = 阴线实体
    ADX_MIN = 20.0
    ADX_MAX = 25.0
    BAND_LOOKBACK = 100
    BREAKOUT_LOOKBACK = 3          # b ∈ [i-3, i-1]
    ADX_PERIOD = 14

    # ── 出场参数 ──
    DI_CONV_WIN = 3
    DI_GAP_MAX = 3.0
    OBS_WIN = 2
    AMP = 2.0                      # H1 用 1.0
    MID_DIR_PCT = 0.003
    TREND_MAX_BARS = 60            # 续持段上限（回测同口径，非通用时间止损）
    SL_ATR_MULT = 4.0              # H1 用 3.0

    # ── 数据/状态 ──
    HIST_BARS = 160                # 100 根窄带中位 + 破轨回看 + claimed 回溯余量
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0
    STATE_MAX_AGE = 48 * 3600
    STATE_MAX_TICKETS = 50

    # ═══════════════ 状态持久化 ═══════════════

    def _fish_state_path(self) -> str:
        return os.path.join(self.STATE_DIR, f"{self.name}_exit_state.json")

    @staticmethod
    def _fish_touch(state: dict) -> None:
        state["saved_at"] = time.time()

    def _fish_load_state(self) -> None:
        try:
            path = self._fish_state_path()
            if not os.path.exists(path):
                return
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = time.time()
            restored = 0
            for t, st in (data.get("tickets") or {}).items():
                if not isinstance(st, dict):
                    continue
                if now - float(st.get("saved_at", 0)) > self.STATE_MAX_AGE:
                    continue
                self._exit_state[str(t)] = dict(st)
                restored += 1
            if restored:
                logger.info(f"[{self.name}] 恢复出场状态 {restored} 个 ticket")
        except Exception as e:  # noqa: BLE001 —— 状态恢复失败不阻塞交易
            logger.warning(f"[{self.name}] 出场状态读取失败（按无状态继续）: {e}")

    def _fish_flush_state(self, force: bool = False) -> None:
        try:
            now = time.time()
            with self._state_lock:
                if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                    return
                self._last_flush_ts = now
                cutoff = now - self.STATE_MAX_AGE
                for st in self._exit_state.values():
                    if not st.get("saved_at"):
                        st["saved_at"] = now
                stale = [t for t, st in self._exit_state.items()
                         if float(st.get("saved_at", 0)) < cutoff]
                for t in stale:
                    self._exit_state.pop(t, None)
                if len(self._exit_state) > self.STATE_MAX_TICKETS:
                    keep = sorted(self._exit_state.items(),
                                  key=lambda kv: float(kv[1].get("saved_at", 0)),
                                  reverse=True)[:self.STATE_MAX_TICKETS]
                    self._exit_state = dict(keep)
                path = self._fish_state_path()
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"strategy": self.name, "state_version": 1,
                               "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                               "tickets": self._exit_state,
                               "last_exit_detail": getattr(self, "_last_exit_detail", None)},
                              f, ensure_ascii=False)
                os.replace(tmp, path)
        except Exception as e:  # noqa: BLE001
            if not getattr(self, "_state_warned", False):
                self._state_warned = True
                logger.warning(f"[{self.name}] 出场状态落盘失败（继续运行）: {e}")

    # ═══════════════ 指标序列（bar1 权威快照） ═══════════════

    @staticmethod
    def _fish_finite(value) -> bool:
        try:
            return math.isfinite(float(value))
        except (TypeError, ValueError):
            return False

    def _fish_series(self, n: int | None = None):
        """返回按 bar1 对齐的 OHLC + BB/ADX/DI 序列（旧→新），缺一即 None。"""
        n = int(n or self.HIST_BARS)
        times = self.get_bar1_series("time", n)
        if len(times) < self.BAND_LOOKBACK + self.BREAKOUT_LOOKBACK + 1:
            return None
        opens = self.get_bar1_series("open", n)
        closes = self.get_bar1_series("close", n)
        bbs = self.get_indicator_series("bb", n)
        widths = self.get_indicator_series("bb_width", n)
        adx = self.get_indicator_series("adx", n)
        pdi = self.get_indicator_series("pdi", n)
        ndi = self.get_indicator_series("ndi", n)
        if min(len(opens), len(closes), len(bbs), len(widths),
               len(adx), len(pdi), len(ndi)) != len(times):
            return None
        up, mid, lo = [], [], []
        for b in bbs:
            if not isinstance(b, dict) or not all(k in b for k in ("upper", "mid", "lower")):
                return None
            if not (self._fish_finite(b["upper"]) and self._fish_finite(b["mid"])
                    and self._fish_finite(b["lower"])):
                return None
            up.append(float(b["upper"]))
            mid.append(float(b["mid"]))
            lo.append(float(b["lower"]))
        if not all(self._fish_finite(v) for v in widths + adx + pdi + ndi + closes + opens):
            return None
        return dict(times=[int(t) for t in times], open=[float(v) for v in opens],
                    close=[float(v) for v in closes], up=up, mid=mid, lo=lo,
                    bw=[float(v) for v in widths], adx=[float(v) for v in adx],
                    pdi=[float(v) for v in pdi], ndi=[float(v) for v in ndi])

    # ═══════════════ 入场 ═══════════════

    def _fish_entry_filter(self, d: dict, j: int, b: int, candidate: str):
        """回落根 j 的 ADX + 形态过滤；返回 (是否通过, 滚动带宽中位)。"""
        adx = d["adx"][j]
        if not (self.ADX_MIN <= adx < self.ADX_MAX):
            return False, None
        if self.ENTRY_MODE == "yin":
            # 回测口径（find_entries_h1_yin）：多空都要求回落根为阴线实体。
            # 文档早期写「做多对称阳线」未经单独验证，上线以回测口径为准。
            return d["close"][j] < d["open"][j], None
        window = d["bw"][max(0, b - self.BAND_LOOKBACK):b]
        med = median(window) if len(window) >= self.BAND_LOOKBACK // 2 else None
        return (med is not None and d["bw"][j] < med), med

    def _fish_generate_signal(self):
        d = self._fish_series()
        if d is None:
            return None
        L = len(d["times"]) - 1
        bar_ts = d["times"][L]
        if getattr(self, "_last_signal_bar_ts", None) == bar_ts:
            return None
        c, o = d["close"], d["open"]
        up, lo, bw, adx = d["up"], d["lo"], d["bw"], d["adx"]
        if not (self.ADX_MIN <= adx[L] < self.ADX_MAX):
            return None

        side = None
        breakout_i = None
        med_bw = None
        claimed: set[int] = set()   # 与回测一致：同一回落根只被第一个通过的破轨根消费
        # 与回测一致：b 从旧到新，第一次回落即消费该 b；被更早 b 消费过的回落根跳过
        # 多回看 3 根只为重建 claimed（哪些回落根已被更早的破轨根消费），
        # 真正的「可入场破轨根」仍限定在最近 BREAKOUT_LOOKBACK 根内。
        for b in range(L - self.BREAKOUT_LOOKBACK - 2, L):
            if b < self.ADX_PERIOD:
                continue
            short_break = c[b] > up[b]
            long_break = c[b] < lo[b]
            if not (short_break or long_break):
                continue
            candidate = "SHORT" if short_break else "LONG"
            for j in range(b + 1, L + 1):
                if (j - b) > self.BREAKOUT_LOOKBACK or j in claimed:
                    continue
                back = (c[j] < up[j]) if candidate == "SHORT" else (c[j] > lo[j])
                if not back:
                    continue
                ok, med = self._fish_entry_filter(d, j, b, candidate)
                if ok:
                    claimed.add(j)
                    if med is not None:
                        med_bw = med
                    if j == L and (L - b) <= self.BREAKOUT_LOOKBACK:
                        side, breakout_i = candidate, b
                break  # 首次回落已定位；过滤失败也不再用更晚的回落根
            if side:
                break
        if side is None:
            return None

        self._last_signal_bar_ts = bar_ts
        factors = ["BB-FALSE-BREAK", "PULLBACK-CONFIRM", "ADX-EDGE"]
        if self.ENTRY_MODE == "narrow":
            factors.append("ROLLING-NARROW-BAND")
        else:
            factors.append("REVERSAL-CANDLE")
        iv = {"adx": round(adx[L], 2), "atr": self._safe_atr(),
              "bb_upper": round(up[L], 2), "bb_mid": round(d["mid"][L], 2),
              "bb_lower": round(lo[L], 2), "bb_width": round(bw[L], 2),
              "breakout_close": round(c[breakout_i], 2), "breaking_band": "upper" if side == "SHORT" else "lower"}
        if med_bw is not None:
            iv["median_bandwidth"] = round(med_bw, 2)

        gates = {"long": [], "short": []}
        if side == "SHORT":
            gates["short"] = [
                self.gate("bb_breakout", "BB 上轨破轨", value=round(c[breakout_i], 2),
                          threshold=round(up[breakout_i], 2), pass_=True,
                          desc="收盘站上上轨后才找回落做空"),
                self.gate("pullback", "回落根收盘在上轨下", value=round(c[L], 2),
                          threshold=round(up[L], 2), pass_=c[L] < up[L],
                          desc="用回落根自己的上轨判断"),
                self.gate("adx", "ADX 边缘趋势区", value=round(adx[L], 2),
                          threshold=f"[{self.ADX_MIN},{self.ADX_MAX})",
                          pass_=self.ADX_MIN <= adx[L] < self.ADX_MAX,
                          desc="入场不看 DI"),
                self.gate("entry_filter", "窄带过滤" if self.ENTRY_MODE == "narrow" else "阴线实体过滤",
                          value=round(bw[L], 2) if self.ENTRY_MODE == "narrow" else round(c[L] - o[L], 2),
                          threshold=round(med_bw, 2) if med_bw is not None else 0.0,
                          pass_=True, desc="滚动100根中位 / 回落根阴线"),
            ]
        else:
            gates["long"] = [
                self.gate("bb_breakout", "BB 下轨破轨", value=round(c[breakout_i], 2),
                          threshold=round(lo[breakout_i], 2), pass_=True,
                          desc="收盘跌破下轨后才找回落做多"),
                self.gate("pullback", "回落根收盘在下轨上", value=round(c[L], 2),
                          threshold=round(lo[L], 2), pass_=c[L] > lo[L],
                          desc="用回落根自己的下轨判断"),
                self.gate("adx", "ADX 边缘趋势区", value=round(adx[L], 2),
                          threshold=f"[{self.ADX_MIN},{self.ADX_MAX})",
                          pass_=self.ADX_MIN <= adx[L] < self.ADX_MAX,
                          desc="入场不看 DI"),
                self.gate("entry_filter", "窄带过滤" if self.ENTRY_MODE == "narrow" else "阴线实体过滤",
                          value=round(bw[L], 2) if self.ENTRY_MODE == "narrow" else round(c[L] - o[L], 2),
                          threshold=round(med_bw, 2) if med_bw is not None else 0.0,
                          pass_=True, desc="滚动100根中位 / 回落根阳线"),
            ]
        return (OrderType.SELL if side == "SHORT" else OrderType.BUY,
                1 if side == "LONG" else 0, 1 if side == "SHORT" else 0,
                factors, [], iv, None, gates)

    def _safe_atr(self) -> float:
        try:
            atr = float(self.get_indicator("atr") or 0.0)
            return atr if math.isfinite(atr) and atr > 0 else 0.0
        except Exception:
            return 0.0

    # ═══════════════ 硬止损 / 分层出场 ═══════════════

    def _fish_sl_tp(self, direction, entry_price: float, atr_val=None, position_type="entry"):
        val = getattr(direction, "value", direction)
        is_buy = str(val).upper() in ("BUY", "OP_BUY", "LONG")
        atr = float(atr_val) if atr_val and float(atr_val) > 0 else self._safe_atr()
        if atr <= 0:
            atr = max(5.0, abs(float(entry_price)) * 0.005)  # 极端缺失兜底
        dist = self.SL_ATR_MULT * atr
        sl = float(entry_price) - dist if is_buy else float(entry_price) + dist
        return round(sl, 2), 0   # 只挂硬 SL；TP 由策略形态离场负责

    @staticmethod
    def _fish_is_buy(position) -> bool:
        return str(getattr(position, "order_type", "BUY")).upper() in ("BUY", "OP_BUY", "LONG")

    def _fish_new_state(self, position=None, entry_signal=None) -> dict:
        iv = {}
        if isinstance(entry_signal, dict):
            sig = entry_signal.get("signal")
            raw_iv = entry_signal.get("indicator_values")
            iv = dict(raw_iv) if isinstance(raw_iv, dict) else {}
            if sig is not None and position is None:
                sig_val = getattr(sig, "value", sig)
                position = type("P", (), {"order_type": str(sig_val)})()
        side = "LONG" if self._fish_is_buy(position) else "SHORT"
        bb = self.get_indicator("bb")
        bw0 = float(iv.get("bb_width") or 0.0)
        if bw0 <= 0 and isinstance(bb, dict):
            try:
                bw0 = float(bb["upper"]) - float(bb["lower"])
            except (KeyError, TypeError, ValueError):
                bw0 = 0.0
        st = {
            "side": side,
            "phase": "to_mid",
            "entry_bar_ts": None,
            "last_eval_bar": None,
            "atr0": float(iv.get("atr") or self._safe_atr() or 0.0),
            "bw0": bw0,
            "band_time": None,
            "band_adx": None,
            "band_mid": None,
            "trend_ts": None,
            "prev_close": None,
            "prev_mid": None,
            "prev_adx": None,
            "saved_at": time.time(),
        }
        return st

    def mark_extreme_entry(self, ticket, entry_signal=None):
        """成交回调：按真实入场快照冻结 ATR0/BB 宽度；幂等。"""
        t = str(ticket)
        if t in self._exit_state:
            return
        st = self._fish_new_state(None, entry_signal)
        try:
            cur = self.get_bar1_series("time", 1)
            if cur:
                st["entry_bar_ts"] = int(cur[-1])
        except Exception:
            pass
        self._exit_state[t] = st
        self._fish_touch(st)
        self._fish_flush_state(force=True)

    def _init_or_adopt(self, position) -> dict:
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is not None:
            return st
        st = self._fish_new_state(position, None)
        self._exit_state[t] = st
        self._fish_touch(st)
        self._fish_flush_state(force=True)
        logger.info(f"[{self.name}] 惰性初始化出场状态 Ticket={t} side={st['side']}")
        return st

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """分批由引擎保护层逐 tick 接管；本钩子保留契约，永不重复触发。"""
        self._init_or_adopt(position)
        return 0.0

    def _fish_finish(self, ticket: str, st: dict, d: dict, idx: int,
                     reason: str, extra: dict | None = None) -> bool:
        detail = {"exit_type": "fish_bb_reversal", "reason": reason,
                  "exit_price": round(float(d["close"][idx]), 2),
                  "exit_bar_ts": int(d["times"][idx]),
                  "phase": st.get("phase")}
        if extra:
            detail.update(extra)
        self._last_exit_detail = detail
        self._exit_state.pop(ticket, None)
        self._fish_flush_state(force=True)
        logger.info(f"[{self.name}] 形态离场 Ticket={ticket} {reason} "
                    f"@{detail['exit_price']} bar={detail['exit_bar_ts']}")
        return True

    def _fish_eval_exit(self, position, bid: float, ask: float) -> bool:
        ticket = str(getattr(position, "ticket", id(position)))
        st = self._init_or_adopt(position)
        d = self._fish_series()
        if d is None:
            return False
        L = len(d["times"]) - 1
        bar_ts = d["times"][L]
        if st.get("entry_bar_ts") is None:
            st["entry_bar_ts"] = bar_ts
            self._fish_touch(st)
        if bar_ts <= int(st["entry_bar_ts"]):
            return False
        if st.get("last_eval_bar") == bar_ts:
            return False
        st["last_eval_bar"] = bar_ts
        self._fish_touch(st)

        side = st.get("side") or ("LONG" if self._fish_is_buy(position) else "SHORT")
        st["side"] = side
        c, mid = d["close"], d["mid"]
        phase = st.get("phase", "to_mid")

        if phase == "to_mid":
            reached = (c[L] <= mid[L]) if side == "SHORT" else (c[L] >= mid[L])
            if not reached:
                self._fish_flush_state()
                return False
            if L < self.DI_CONV_WIN:
                return self._fish_finish(ticket, st, d, L, "mid_di_reject_no_history")
            if side == "SHORT":
                conv = (d["pdi"][L] < d["pdi"][L - self.DI_CONV_WIN]
                        and d["ndi"][L] > d["ndi"][L - self.DI_CONV_WIN])
            else:
                conv = (d["ndi"][L] < d["ndi"][L - self.DI_CONV_WIN]
                        and d["pdi"][L] > d["pdi"][L - self.DI_CONV_WIN])
            gap = abs(d["pdi"][L] - d["ndi"][L])
            if conv and gap <= self.DI_GAP_MAX:
                st["phase"] = "to_band"
                self._fish_touch(st)
                self._fish_flush_state(force=True)
                logger.info(f"[{self.name}] 中轨 DI 收敛放行 Ticket={ticket} gap={gap:.2f}")
            else:
                return self._fish_finish(ticket, st, d, L, "mid_di_reject",
                                         {"di_gap": round(gap, 2), "convergent": bool(conv)})
            self._fish_flush_state()
            return False

        if phase == "to_band":
            band_hit = (c[L] <= d["lo"][L]) if side == "SHORT" else (c[L] >= d["up"][L])
            if band_hit and st.get("band_time") is None:
                st["band_time"] = bar_ts
                st["band_adx"] = float(d["adx"][L])
                st["band_mid"] = float(mid[L])
                self._fish_touch(st)
                self._fish_flush_state(force=True)
                logger.info(f"[{self.name}] 触轨待观察 Ticket={ticket} band_ts={bar_ts}")
            bt = st.get("band_time")
            if bt is None:
                self._fish_flush_state()
                return False
            try:
                j = d["times"].index(int(bt))
            except ValueError:
                return self._fish_finish(ticket, st, d, L, "band_history_lost")
            if L - j < self.OBS_WIN:
                self._fish_flush_state()
                return False
            jo = min(j + self.OBS_WIN, L)
            amp = float(d["adx"][jo]) - float(st["band_adx"])
            dmid = float(d["mid"][jo]) - float(st["band_mid"])
            bw0 = float(st.get("bw0") or 0.0)
            fired = (amp >= self.AMP
                     and ((dmid < 0) if side == "SHORT" else (dmid > 0))
                     and (abs(dmid) / bw0 >= self.MID_DIR_PCT if bw0 > 0 else False))
            if not fired:
                return self._fish_finish(ticket, st, d, jo, "band_observe_exit",
                                         {"adx_amp": round(amp, 2), "mid_delta": round(dmid, 2)})
            st["phase"] = "trend"
            st["trend_ts"] = int(d["times"][jo])
            st["prev_close"] = float(d["close"][jo])
            st["prev_mid"] = float(d["mid"][jo])
            st["prev_adx"] = float(d["adx"][jo])
            self._fish_touch(st)
            self._fish_flush_state(force=True)
            logger.info(f"[{self.name}] 到轨趋势续持 Ticket={ticket} AMP={amp:.2f}")
            return False

        # phase == "trend"（窗口逐 bar 滑动，必须用时间戳定位，不能存数组下标）
        tts = st.get("trend_ts")
        if tts is None:
            st["phase"] = "to_band"
            return False
        try:
            ti = d["times"].index(int(tts))
        except ValueError:
            return self._fish_finish(ticket, st, d, L, "trend_history_lost")
        if L <= ti:
            return False
        prev_close = float(st.get("prev_close") or c[L - 1])
        prev_mid = float(st.get("prev_mid") or mid[L - 1])
        cross = ((c[L] > mid[L] and prev_close <= prev_mid) if side == "SHORT"
                 else (c[L] < mid[L] and prev_close >= prev_mid))
        fade = (L >= 2 and d["adx"][L] < d["adx"][L - 1] < d["adx"][L - 2])
        too_long = (L - int(ti)) >= self.TREND_MAX_BARS
        st["prev_close"], st["prev_mid"] = float(c[L]), float(mid[L])
        st["prev_adx"] = float(d["adx"][L])
        if cross or fade or too_long:
            reason = "trend_mid_cross" if cross else ("trend_adx_fade" if fade else "trend_max_hold")
            return self._fish_finish(ticket, st, d, L, reason)
        self._fish_flush_state()
        return False

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """形态离场钩子：中轨 DI 否决 / 到轨观察 / 趋势续持结束。"""
        try:
            return self._fish_eval_exit(position, bid, ask)
        except Exception as e:  # noqa: BLE001 —— 出场异常绝不阻断引擎主循环
            logger.warning(f"[{self.name}] 出场评估异常 Ticket="
                           f"{getattr(position, 'ticket', '?')}: {e}")
            return False

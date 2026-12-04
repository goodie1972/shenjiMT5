"""
fish_eaten v5.4 — BBI 均值回归 + H4 大势锚 + Stoch 武装出场（H1 周期）
================================================================
基于 backtest/bbi_mr_test_v2.py 多仓位并行回测结论，在 fish_eaten v4 引擎架构上
实现的 BBI 变体。与 v4 并存在线，不共享 fish_eaten_entry.py（打分逻辑内联）。

【与 v4 的核心差异】
  - 入场打分：BBI 版（BB 触轨 + Stoch(14,3,3) 钝化 + BBI 距离 a 背离），
    非 v4 的 RSI/MFI 衰竭打分（fish_eaten_entry.score_entry）。
  - 出场武装：Stoch 反向极端区武装（K&D 双双到 80/20），非 v4 的 RSI+MFI 双极端武装。
  - 周期：H1（v2 回测唯一盈利周期；M15/M30 并行后亏损放大——被阻塞信号是噪音）。
  - 时间止损：FIXED48（固定 48 根；ADAPTIVE 自适应均笔更优但总亏损更大）。

【回测依据】（0.02 手口径，含成本 $1/笔，多仓位并行 max_pos=5，2006~2026 全样本）
  H1 FIXED48 mp5: 1320 笔 / 胜率 59.0% / 净 +$1463 / 回撤 $967 / 均 K 线 32.8
    近3年: 167 笔 / +$1279 / 胜率 65.3%
    近1年:  47 笔 / +$1359 / 胜率 70.2%
  对照 mp1(串行): 809 笔 / +$1081 → 并行后利润 +$382（被阻塞信号是好信号）
  诚实披露：M15/M30 并行后亏损放大（M15 -$10223、M30 -$3389），仅 H1 适合本逻辑；
           数据源 parquet 与 DB 实盘最大偏差 $92（2.15%），绝对 PnL 不可外推实盘。

【入场逻辑】（内联实现，不依赖 fish_eaten_entry.py）
  硬门禁（全部满足才进入打分）：
    1. 15 <= ADX <= 45（趋势存在但非超强——避开无趋势和超强趋势反手）
    2. |+DI - -DI| >= 5（方向分歧足够，有可逆的动能）
    3. BB 触轨（多头 low <= 下轨+5 / 空头 high >= 上轨-5）
    4. Stoch(14,3,3) K&D 双双钝化（多头 K<=20 且 D<=20 / 空头 K>=80 且 D>=80）
  打分（满分 7，阈值 3）：
    +1  插针收回（low < 下轨 且 close > 下轨 / high > 上轨 且 close < 上轨）
    +1  Stoch 金叉离开（前根 K<=D、当前 K>D 且 K>20 / 死叉离开对称）
    +1  a 创 20 期新低/新高（a = close - BBI，衡量价格相对 BBI 的偏离极值）
    +2  背离（close 创新低 但 a 未创新低 → 底背离 / 对称为顶背离）
    +1  缩量（volume < vol_sma_20 * 0.9）
    +1  带宽收缩（bb_width < 前根 bb_width）
  硬条件：打分构成须含「背离(+2)」或「插针收回(+1)」，否则拒绝
         （把"纯指标回暖凑够 3 分"的弱信号挡掉，与 v4.2 同一设计哲学）

【出场逻辑】（Stoch 武装 + 两档出场，对齐 v4 钩子结构）
  ① 硬止损：max(ATR*3.0, 15.0) 宽止损兜底（get_dynamic_sl_tp）
  ② Stoch 武装：持仓后 Stoch K&D 双双到反向极端区
     （多头 K>=80 且 D>=80 / 空头 K<=20 且 D<=20）→ armed
  ③ 时间止损：未武装时持仓 >= 48 根 H1（=48h）→ 平仓
  ④ 首触发部分平仓（check_partial_exit）：armed + 任一离开极端区 + 收回轨内 → 平 50%
  ⑤ 吃鱼兜底（check_ema20_exit）：剩余仓 armed + 离开 + 收回轨内 → 全平
  ⑥ MFE 锁利：partial 后 MFE >= 1*ATR 且从峰值回撤 30% → 平剩余
  手数 < 0.01 时不拆分（PARTIAL_MIN_LOTS），退回整仓行为。

【v5.4 维护升级（2026-11-18，交易逻辑零改动，仅加诊断日志）】
  - generate_signal 每根新 bar 首 tick 输出门禁诊断（拒绝原因分布 + 指标快照），
    节流到 bar 级（同一 bar 内多次 tick 只累计不重复输出），详见 _diag_flush。
    v5.3 及以前：四硬门禁/打分不过时静默 return None，用户无法得知不开单原因。

【v5.3 维护修复（2026-11-09，交易逻辑零改动）】
  - 出场状态 _v5_state / _pending_remainder / _last_exit_detail 落盘至
    data/strategy_state/fish_eaten_v5_exit_state.json（原子写 + 15s 节流 +
    48h TTL + 50 票上限），修复整进程重启后 Stoch 武装 / 分批余仓接管 /
    MFE 峰值失忆导致出场失准（审核 S010）。
  - 移除 _verify_entry 无条件 return True 空壳（Athlete 无该方法时默认
    return True，行为完全等价；审核 S012）。
  - generate_signal 返回 8 元组自报结构化 gates，决策详情面板补齐
    ADX / ±DI / Stoch 钝化 / BBI 打分 / H4 锚的数值门禁（W9 / S008）。
  - magic 661305、入场规则、出场规则、全部参数均不变。

【纪律】
  - 确认性判定一律用已闭合 bar1（candles[-2]）；H4 锚只用已闭合 H4 bar。
  - 指标通过 get_indicator() + get_indicator_series() 获取（引擎 DataFactory 契约）。
  - Stoch(14,3,3) 使用引擎 DataFactory 计算值（SMA matype），与回测 EMA matype 有微小差异，
    策略逻辑（极端区/穿越）对此鲁棒；如需精确对齐可后续在 DataFactory 补 EMA matype 版本。
  - BBI 距离 a = close - bbi，bbi 由 DataFactory 预计算（(SMA3+SMA6+SMA12+SMA24)/4）。
  - 实时 F072 部分平仓后余仓换票号：_init_or_adopt 按手数匹配接管原出场状态（同 v4）。
  - 出场归因 _last_exit_detail 写入 indicator_snapshot（同 v4，引擎 main.py:2129 读取）。
"""
import json
import logging
import os
import threading
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v5.4"
STRATEGY_MAGIC = 661305
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v5.4", "magic": 661305, "date": "2026-11-18",
     "desc": ("门禁诊断日志（纯观测，交易逻辑零改动）：generate_signal 每根新 bar 的"
              "首个 tick 输出一条 INFO 诊断——该 bar 的拒绝原因分布（ADX带宽/DI差不足/"
              "BB未触轨/Stoch未钝化/形态分不足/打分不足/H4锚拒绝/指标缺失，tick 级累计）+ "
              "指标快照（ADX/DI差/close/BB轨/Stoch K,D/打分），消除'不开单却说不出原因'的"
              "观测盲区（既往 12 处日志全是事件型：信号/拒绝/平仓，门禁静默 return 无留痕）。"
              "magic / 入场规则 / 出场规则 / 全部参数均不变。")},
    {"version": "v5.3", "magic": 661305, "date": "2026-11-09",
     "desc": ("维护修复，交易逻辑零改动：① 出场状态 _v5_state / _pending_remainder / "
              "_last_exit_detail 落盘 data/strategy_state/fish_eaten_v5_exit_state.json"
              "（原子写 + 15s 节流 + 48h TTL + 50 票上限），修复整进程重启后 Stoch 武装、"
              "分批余仓接管、MFE 峰值失忆（审核 S010）；② 删除 _verify_entry 无条件 "
              "return True 空壳，Athlete 无该方法时默认行为等价（审核 S012）；"
              "③ generate_signal 改 8 元组自报结构化 gates，决策详情面板补齐 "
              "ADX / ±DI / Stoch 钝化 / BBI 打分 / H4 锚数值门禁（W9 / S008）。"
              "magic / 入场规则 / 出场规则 / 全部参数均不变。")},
    {"version": "v5.2", "magic": 661305, "date": "2026-10-31",
     "desc": ("入场容差 ATR 化：BB 触轨容差 固定5点 → 0.25×ATR（20年回测 PF 1.08→1.17、近3年 1.15→1.24；"
              "当前 ATR≈20 时数值不变，仅低波动期收紧）。出场档位：只吃引擎分批(2.0×ATR)，"
              "显式关闭引擎 BE/trail（PROTECTION_BE_TRIGGER_ATR=0 / PROTECTION_TRAIL_ATR=0），"
              "保留自身吃鱼/时间止损/MFE 锁利；20年回测 V21 +734点/PF1.23 vs 基线 +482/1.08。magic 不变（仅升版本）")},
    {"version": "v5.1", "magic": 661305, "date": "2026-10-20",
     "desc": ("BBI 均值回归版 fish_eaten v5 首次发布。入场打分内联实现（不依赖 "
              "fish_eaten_entry.py）：BB 触轨 + Stoch(14,3,3) 钝化硬门禁，"
              "插针/Stoch 穿越/a 极值/背离/缩量/带宽收缩 7 分制打分，"
              "REQUIRE_FORM 硬条件（须含背离或插针），阈值 3。"
              "出场用 Stoch 反向极端区武装（非 v4 的 RSI+MFI 武装），"
              "两档出场：首 50% partial + 剩余吃鱼兜底/MFE 锁利/时间止损。"
              "周期 H1（v2 多仓位并行回测唯一盈利周期）。"
              "回测：H1 FIXED48 mp5 1320 笔/59%/+$1463，近1年 47 笔/70.2%/+$1359。"
              "与 v4 并存在线，magic 661305，不共享打分模块。")},
]


class FishEatenV5Strategy(BaseStrategy):
    """Fish Eaten v5 — BBI 均值回归 + H4 大势锚 + Stoch 武装出场（H1）"""

    name = "fish_eaten_v5"
    default_timeframe = "H1"
    TIMEFRAME = "H1"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ── 入场门禁参数（与 bbi_mr_test_v2.py score_entry_bbi 一致）──
    ADX_MIN = 15.0
    ADX_MAX = 45.0
    DI_DIFF_MIN = 5.0
    STOCH_OS = 20               # Stoch 超卖线
    STOCH_OB = 80               # Stoch 超买线
    BB_ENTRY_OFFSET = 5.0       # BB 触轨容差（兜底；v5.2 起默认用 ATR 化）
    BB_ENTRY_ATR_MULT = 0.25    # v5.2：触轨容差 = 0.25×ATR（入场冻结前的 bar1 ATR）
    DIV_LOOKBACK = 10           # 背离回看根数
    BBI_A_LOOKBACK = 20         # a = close-bbi 的极值回看根数
    SCORE_MIN = 3               # 打分阈值
    REQUIRE_FORM = True         # 打分须含「背离」或「插针收回」

    # ── 出场参数 ──
    BB_EXIT_OFFSET = 5.0        # 收回轨内容差（与回测一致）
    TIME_STOP_BARS = 48         # FIXED48：未武装时 48 根 H1 时间止损

    # ── 两档部分出场 ──
    PARTIAL_FRAC = 0.50         # 首吃鱼触发平仓比例
    PARTIAL_MIN_LOTS = 1        # 持仓须 >= 1*0.01 手才拆分

    # ── MFE 锁利 ──
    LOCK_DD_PCT = 0.30          # 从峰值回撤 30% 锁利
    LOCK_MIN_ATR = 1.0          # MFE >= 1.0*ATR(入场冻结) 才启用

    # ── 引擎保护层档位（v5.2 回测结论：只保留分批）──
    PROTECTION_BE_TRIGGER_ATR = 0.0   # 关闭引擎保本（自身有吃鱼/MFE 锁利）
    PROTECTION_TRAIL_ATR = 0.0        # 关闭引擎 trail（20年回测三个窗口均为负）

    # ── 风控 ──
    FIXED_LOTS = 0.01
    MAX_SLIPPAGE = 30
    SL_ATR_MULT = 3.0
    SL_MIN = 15.0

    # ── H4 大势锚（与 v4 同源纯 Python 实现）──
    H4_ANCHOR_EMA_PERIOD = 20
    H4_ANCHOR_DI_PERIOD = 14
    H4_BAR_SECONDS = 4 * 3600
    H4_ANCHOR_MIN_BARS = 40

    # ── v5.3：出场状态持久化 ──
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0     # 节流：两次落盘最小间隔（秒）
    STATE_MAX_AGE = 48 * 3600       # 单 ticket 状态最长保留（秒）
    STATE_MAX_TICKETS = 50          # 最多保留的 ticket 数

    # 禁用 BaseStrategy 的默认出场
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    # v5.3：移除 _verify_entry 空壳。原本无条件 return True 不拦票，
    # Athlete 在策略无该方法时默认 return True，行为完全等价（S012）。

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._v5_state: dict = {}
        self._pending_remainder: Optional[dict] = None
        self._h4_anchor_cache: dict = {"key": None, "ema_dir": 0, "di_dir": 0}
        self._h4_anchor_warned = False
        self._series_warned = False
        # v5.4 门禁诊断状态（纯观测）
        self._diag_last_bar: Optional[int] = None
        self._diag_last_snap: Optional[dict] = None
        self._diag_rejects: dict = {}
        self._entry_lots: float = 0.02
        # v5.3 持久化基础设施
        self._state_lock = threading.Lock()
        self._last_flush_ts: float = 0.0
        self._state_warned = False
        self._load_state()

    # ═══════════════ v5.3 状态持久化 ═══════════════

    @staticmethod
    def _touch(state: dict) -> None:
        # 刷新状态活跃时间戳（TTL 从最后一次状态变更算起）。
        state["saved_at"] = time.time()

    def _state_path(self) -> str:
        return os.path.join(self.STATE_DIR, f"{self.name}_exit_state.json")

    def _load_state(self) -> None:
        # 重启后恢复出场状态；坏文件只警告，不让策略瘫痪。
        try:
            path = self._state_path()
            if not os.path.exists(path):
                return
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = time.time()
            n = 0
            for t, st in (data.get("tickets") or {}).items():
                try:
                    if now - float(st.get("saved_at", 0)) > self.STATE_MAX_AGE:
                        continue
                    self._v5_state[str(t)] = dict(st)
                    n += 1
                except (TypeError, ValueError):
                    continue
            pend = data.get("pending_remainder")
            if isinstance(pend, dict):
                self._pending_remainder = pend
            detail = data.get("last_exit_detail")
            if isinstance(detail, dict):
                self._last_exit_detail = detail
            if n:
                logger.info(f"[{self.name}] 恢复出场状态 {n} 个 ticket（v5.3 持久化）")
        except Exception as e:  # noqa: BLE001 —— 状态恢复失败不阻塞交易
            if not self._state_warned:
                self._state_warned = True
                logger.warning(f"[{self.name}] 出场状态文件读取失败（按无状态继续）: {e}")

    def _flush_state(self, force: bool = False) -> None:
        # 节流落盘。任何异常只警告一次，绝不影响交易主逻辑。
        try:
            now = time.time()
            with self._state_lock:
                if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                    return
                self._last_flush_ts = now
                cutoff = now - self.STATE_MAX_AGE
                for st in self._v5_state.values():
                    if not st.get("saved_at"):
                        st["saved_at"] = now
                stale = [t for t, st in self._v5_state.items()
                         if float(st.get("saved_at", 0)) < cutoff]
                for t in stale:
                    self._v5_state.pop(t, None)
                if len(self._v5_state) > self.STATE_MAX_TICKETS:
                    keep = sorted(self._v5_state.items(),
                                  key=lambda kv: float(kv[1].get("saved_at", 0)),
                                  reverse=True)[: self.STATE_MAX_TICKETS]
                    self._v5_state = dict(keep)
                payload = {
                    "strategy": self.name,
                    "state_version": 1,
                    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "tickets": self._v5_state,
                    "pending_remainder": self._pending_remainder,
                    "last_exit_detail": getattr(self, "_last_exit_detail", None),
                }
                path = self._state_path()
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False)
                os.replace(tmp, path)
        except Exception as e:  # noqa: BLE001
            if not self._state_warned:
                self._state_warned = True
                logger.warning(f"[{self.name}] 出场状态落盘失败（继续运行）: {e}")

    # ─────────────── 辅助 ───────────────

    def _get_bb(self) -> Optional[dict]:
        bb = self.get_indicator("bb")
        if isinstance(bb, dict) and "upper" in bb:
            return bb
        return None

    def _get_stoch(self) -> Optional[tuple[float, float]]:
        """从 get_indicator 读取 Stoch(14,3,3) 的 K/D 值"""
        stoch = self.get_indicator("stoch_14_3_3")
        if isinstance(stoch, dict) and "k" in stoch and "d" in stoch:
            return float(stoch["k"]), float(stoch["d"])
        return None

    # ─────────────── H4 大势锚（与 v4 同源）───────────────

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
        """Wilder +DI/-DI 末值。种子=前 period 根 TR/+-DM 之和，RMA 平滑。"""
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

    # ═══════════════ v5.4 门禁诊断（纯观测，零交易逻辑） ═══════════════

    def _diag_count(self, reason: str) -> None:
        """累计一个拒绝原因（调用方负责归一化类别）。"""
        self._diag_rejects[reason] = self._diag_rejects.get(reason, 0) + 1

    @staticmethod
    def _diag_classify(reasons: list) -> str:
        """把 _score_entry_bbi 的 reasons 归一化成门禁类别（数值变体合并）。"""
        last = reasons[-1] if reasons else "未知"
        table = {"ADX=": "ADX带宽", "DI差": "DI差不足", "未触BB轨": "BB未触轨",
                 "Stoch未钝化": "Stoch未钝化", "形态分不足": "形态分不足",
                 "得分": "打分不足"}
        for key, label in table.items():
            if last.startswith(key):
                return label
        return last[:20]

    def _diag_flush(self, bar_ts: int, snap: Optional[dict]) -> None:
        """新 bar 首 tick 打一条诊断：上一 bar 拒绝分布 + 指标快照（bar 级节流）。"""
        if bar_ts == self._diag_last_bar:
            return
        if self._diag_last_bar is not None and self._diag_rejects:
            s = self._diag_last_snap or {}
            parts = [f"{k}x{v}" for k, v in
                     sorted(self._diag_rejects.items(), key=lambda kv: -kv[1])]
            logger.info(
                f"[{self.name}] 诊断H1 {self._diag_last_bar} side={s.get('side', '?')} "
                f"ADX={s.get('adx', 0):.1f} DI差={s.get('di_diff', 0):.1f} "
                f"close={s.get('close', 0):.2f} "
                f"BB=[{s.get('bb_bot', 0):.2f},{s.get('bb_top', 0):.2f}] "
                f"Stoch K={s.get('sk', 0):.1f}/D={s.get('sd', 0):.1f} "
                f"score={s.get('score', '-')} 拒绝: {' '.join(parts)}"
            )
        self._diag_rejects = {}
        self._diag_last_bar = bar_ts
        self._diag_last_snap = snap

    def _check_h4_anchor(self, need_dir: int, bar1_time: int) -> tuple[bool, str]:
        """H4 大势锚：反手方向须与 EMA20 或 +-DI 判定的大势同向。
        只用已闭合 H4 bar（open+4h <= bar1_time），无未来函数。"""
        self._load_h4_data()
        h4 = self._h4_candles
        if not h4:
            return False, "H4锚无数据"
        cutoff = int(bar1_time)
        closed = [c for c in h4 if int(c.time) + self.H4_BAR_SECONDS <= cutoff]
        if len(closed) < self.H4_ANCHOR_MIN_BARS:
            if not self._h4_anchor_warned:
                self._h4_anchor_warned = True
                logger.warning(f"[{self.name}] H4锚已闭合bar不足({len(closed)})，拒绝入场")
            return False, "H4锚数据不足"
        last_closed_ts = int(closed[-1].time)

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
        """v5 入场：BBI 均值回归打分 + H4 大势锚"""
        candles = self.candles
        if len(candles) < 30:
            return None

        bar1 = candles[-2]

        # ── 当前指标（bar1）──
        bb = self._get_bb()
        adx = self.get_indicator("adx")
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        bbi = self.get_indicator("bbi")
        bb_width = self.get_indicator("bb_width")
        vol_sma = self.get_indicator("volume_sma_20")
        atr_val = self.get_indicator("atr")
        stoch_val = self._get_stoch()

        if any(v is None for v in [bb, adx, pdi, ndi, bbi, bb_width, stoch_val, atr_val]):
            self._diag_count("指标缺失")
            return None
        # v5.2：触轨容差 ATR 化（固定 5 点在低波动期过松）
        self._entry_tol = max(0.0, float(atr_val) * self.BB_ENTRY_ATR_MULT)

        sk, sd = stoch_val
        adx = float(adx)
        pdi = float(pdi)
        ndi = float(ndi)
        bbi = float(bbi)
        bb_width = float(bb_width)
        bb_top = float(bb["upper"])
        bb_bot = float(bb["lower"])

        # 方向判定（与 v4 / 回测一致：-DI > +DI 做多）
        side = "LONG" if ndi > pdi else "SHORT"

        # ── 历史序列 ──
        n_hist = max(self.BBI_A_LOOKBACK, self.DIV_LOOKBACK + 2, 2)
        stoch_series = self.get_indicator_series("stoch_14_3_3", 2)
        bb_width_series = self.get_indicator_series("bb_width", 2)
        bbi_series = self.get_indicator_series("bbi", self.BBI_A_LOOKBACK)
        closes = self.get_bar1_series("close", self.BBI_A_LOOKBACK)

        if len(closes) < 3 and not self._series_warned:
            self._series_warned = True
            logger.warning(f"[{self.name}] 指标历史序列不足({len(closes)}根)，"
                           f"背离/极值类判定会降级；请确认 indicator_snapshots 已回填")

        # 前根 Stoch（穿越检测用）
        sk_p = sd_p = None
        if len(stoch_series) >= 2:
            prev = stoch_series[-2]
            if isinstance(prev, dict) and "k" in prev and "d" in prev:
                sk_p = float(prev["k"])
                sd_p = float(prev["d"])

        # 前根 bb_width（带宽收缩用）
        bb_width_p = None
        if len(bb_width_series) >= 2:
            bb_width_p = float(bb_width_series[-2])

        # a 序列（close - bbi，对齐截取）
        m = min(len(bbi_series), len(closes))
        bbi_aligned = [float(x) for x in bbi_series[-m:]] if m > 0 else []
        closes_aligned = [float(x) for x in closes[-m:]] if m > 0 else []
        a_series = [c - b for c, b in zip(closes_aligned, bbi_aligned)]
        a_val = float(bar1.close) - bbi

        # ── 打分 ──
        res = self._score_entry_bbi(
            side, adx, pdi, ndi, sk, sd, sk_p, sd_p,
            bb_top, bb_bot, bb_width, bb_width_p,
            a_val, a_series, closes_aligned,
            float(bar1.close), float(bar1.low), float(bar1.high),
            float(getattr(bar1, 'volume', 0) or 0),
            float(vol_sma) if vol_sma is not None else 0.0,
        )
        if not res["pass"]:
            self._diag_flush(int(bar1.time), {
                "side": side, "adx": adx, "di_diff": abs(pdi - ndi),
                "close": float(bar1.close), "bb_top": bb_top, "bb_bot": bb_bot,
                "sk": sk, "sd": sd, "score": res.get("score"),
            })
            self._diag_count(self._diag_classify(res["reasons"]))
            return None

        # ── H4 大势锚 ──
        need_dir = 1 if side == "LONG" else -1
        anchor_ok, anchor_desc = self._check_h4_anchor(need_dir, int(bar1.time))
        if not anchor_ok:
            logger.info(f"[{self.name}] H4锚拒绝{side}: {anchor_desc} "
                        f"BBI分 {res['score']}/{res['max']} ADX={adx:.1f}")
            self._diag_count("H4锚拒绝")
            self._diag_last_snap = {
                "side": side, "adx": adx, "di_diff": abs(pdi - ndi),
                "close": float(bar1.close), "bb_top": bb_top, "bb_bot": bb_bot,
                "sk": sk, "sd": sd, "score": res.get("score"),
            }
            return None

        self._diag_flush(int(bar1.time), None)
        logger.info(f"[{self.name}] 信号做{side}: BBI分 {res['score']}/{res['max']} "
                    f"ADX={adx:.1f} Stoch K={sk:.1f}/D={sd:.1f} "
                    f"close={bar1.close:.2f} BBI={bbi:.2f} a={a_val:.2f} "
                    f"| {anchor_desc} | {' + '.join(res['reasons'])}")

        iv = {
            "adx": round(adx, 1), "pdi": round(pdi, 1), "ndi": round(ndi, 1),
            "stoch_k": round(sk, 1), "stoch_d": round(sd, 1),
            "bbi": round(bbi, 2), "bb_upper": round(bb_top, 2),
            "bb_lower": round(bb_bot, 2), "bb_width": round(bb_width, 2),
            "a": round(a_val, 2), "score": res["score"], "score_max": res["max"],
            "entry_tol": round(self._entry_tol, 2),
            "close": round(float(bar1.close), 2), "entry_bar": str(bar1.time),
            "h4_anchor": anchor_desc,
        }
        gate_list = [
            self.gate("adx_band", "ADX 趋势强度区间", value=round(adx, 1),
                      threshold=f"[{self.ADX_MIN:.0f},{self.ADX_MAX:.0f}]",
                      desc="趋势存在但非超强，避开无趋势与超强趋势反手",
                      pass_=self.ADX_MIN <= adx <= self.ADX_MAX),
            self.gate("di_diff", "±DI 方向分歧", value=round(abs(pdi - ndi), 1),
                      threshold=self.DI_DIFF_MIN,
                      desc=f"|+DI − -DI| 须 ≥ {self.DI_DIFF_MIN:.0f}",
                      pass_=abs(pdi - ndi) >= self.DI_DIFF_MIN),
            self.gate("stoch_dull", "Stoch 钝化", value=f"K={sk:.1f} D={sd:.1f}",
                      threshold="K,D ≤ 20（多）/ ≥ 80（空）",
                      desc="K 与 D 双双到达反向极端区", pass_=True),
            self.gate("score", "BBI 打分", value=res["score"],
                      threshold=self.SCORE_MIN,
                      desc=f"满分 {res['max']}；须含背离(+2)或插针收回(+1)",
                      pass_=bool(res["pass"])),
            self.gate("h4_anchor", "H4 大势锚", value=anchor_desc,
                      threshold=f"方向需{'多' if side == 'LONG' else '空'}同向",
                      desc="H4 已闭合 bar 的 EMA20 / DI 至少一项同向",
                      pass_=bool(anchor_ok)),
        ]
        if side == "LONG":
            return (OrderType.BUY, 1, 0, ["BBI-MR-LONG", "H4-ANCHOR"], [], iv,
                    None, {"long": gate_list, "short": []})
        return (OrderType.SELL, 0, 1, [], ["BBI-MR-SHORT", "H4-ANCHOR"], iv,
                None, {"long": [], "short": gate_list})

    def _score_entry_bbi(self, side: str, adx: float, pdi: float, ndi: float,
                         sk: float, sd: float, sk_p: Optional[float], sd_p: Optional[float],
                         bb_top: float, bb_bot: float, bb_width: float,
                         bb_width_p: Optional[float], a_val: float,
                         a_series: list, closes: list,
                         close: float, low: float, high: float,
                         volume: float, vol_ma: float) -> dict:
        """BBI 均值回归入场打分（内联实现，对齐 bbi_mr_test_v2.score_entry_bbi）。

        返回 {"pass": bool, "score": int, "max": int, "reasons": list}
        """
        long_side = (side == "LONG")
        MAX_SCORE = 7

        # ── 硬门禁 ──
        if not (self.ADX_MIN <= adx <= self.ADX_MAX):
            return {"pass": False, "score": 0, "max": MAX_SCORE,
                    "reasons": [f"ADX={adx:.1f}不在[{self.ADX_MIN:.0f},{self.ADX_MAX:.0f}]"]}

        di_diff = abs(pdi - ndi)
        if di_diff < self.DI_DIFF_MIN:
            return {"pass": False, "score": 0, "max": MAX_SCORE,
                    "reasons": [f"DI差={di_diff:.1f}<{self.DI_DIFF_MIN:.0f}"]}

        # BB 触轨
        tol = getattr(self, "_entry_tol", self.BB_ENTRY_OFFSET)
        if long_side:
            touch = low <= bb_bot + tol
        else:
            touch = high >= bb_top - tol
        if not touch:
            return {"pass": False, "score": 0, "max": MAX_SCORE, "reasons": ["未触BB轨"]}

        # Stoch 钝化
        stoch_extreme = (sk <= self.STOCH_OS and sd <= self.STOCH_OS) if long_side \
            else (sk >= self.STOCH_OB and sd >= self.STOCH_OB)
        if not stoch_extreme:
            return {"pass": False, "score": 0, "max": MAX_SCORE, "reasons": ["Stoch未钝化"]}

        # ── 打分 ──
        score = 0
        reasons = []
        has_div = False
        has_pierce = False

        # 插针收回
        if long_side:
            pierce = (low < bb_bot and close > bb_bot)
        else:
            pierce = (high > bb_top and close < bb_top)
        if pierce:
            score += 1
            reasons.append("插针收回")
            has_pierce = True

        # Stoch 穿越
        if sk_p is not None and sd_p is not None:
            if long_side and sk_p <= sd_p and sk > sd and sk > self.STOCH_OS:
                score += 1
                reasons.append("Stoch金叉离开")
            elif (not long_side) and sk_p >= sd_p and sk < sd and sk < self.STOCH_OB:
                score += 1
                reasons.append("Stoch死叉离开")

        # a 创极值
        if len(a_series) >= 5:
            a_min = min(a_series)
            a_max = max(a_series)
            if long_side and a_val <= a_min:
                score += 1
                reasons.append("a创20期新低")
            elif (not long_side) and a_val >= a_max:
                score += 1
                reasons.append("a创20期新高")

        # 背离（close 创新低/高 但 a 未创新低/高）
        if len(closes) >= 4 and len(a_series) >= 4:
            # closes[:-1] 排除当前根，找极值
            closes_prev = closes[:-1]
            a_prev = a_series[:-1]
            if long_side:
                j = min(range(len(closes_prev)), key=lambda i: closes_prev[i])
                if closes[-1] < closes_prev[j] and a_series[-1] > a_prev[j]:
                    score += 2
                    reasons.append("底背离")
                    has_div = True
            else:
                j = max(range(len(closes_prev)), key=lambda i: closes_prev[i])
                if closes[-1] > closes_prev[j] and a_series[-1] < a_prev[j]:
                    score += 2
                    reasons.append("顶背离")
                    has_div = True

        # 缩量
        if vol_ma > 0 and volume < vol_ma * 0.9:
            score += 1
            reasons.append("缩量")

        # 带宽收缩
        if bb_width_p is not None and bb_width < bb_width_p:
            score += 1
            reasons.append("带宽收缩")

        # ── 形态分硬条件 ──
        if self.REQUIRE_FORM and not (has_div or has_pierce):
            return {"pass": False, "score": score, "max": MAX_SCORE,
                    "reasons": reasons + ["形态分不足:无背离/插针"]}

        if score < self.SCORE_MIN:
            return {"pass": False, "score": score, "max": MAX_SCORE,
                    "reasons": reasons + [f"得分{score}<{self.SCORE_MIN}"]}

        return {"pass": True, "score": score, "max": MAX_SCORE, "reasons": reasons}

    # ─────────────── SL/TP ───────────────

    def get_dynamic_sl_tp(self, direction: str, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        """宽止损兜底，无止盈（Stoch 武装出场管理）"""
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if atr_val <= 0:
            atr_val = 10.0
        stop_dist = max(atr_val * self.SL_ATR_MULT, self.SL_MIN)
        if direction == "BUY":
            return round(entry_price - stop_dist, 2), 0
        else:
            return round(entry_price + stop_dist, 2), 0

    # ─────────────── 出场状态 ───────────────

    def mark_extreme_entry(self, ticket: int | str):
        """延迟初始化（同 v4：引擎无 pos 上下文调用此钩子，真正初始化在 _init_or_adopt）。"""
        return

    def _init_or_adopt(self, position) -> dict:
        """初始化或接管出场状态（幂等）。实时 F072 部分平仓后余仓换票号时按手数接管。"""
        ticket = str(getattr(position, 'ticket', id(position)))
        st = self._v5_state.get(ticket)
        if st is not None:
            return st

        pend = self._pending_remainder
        vol = float(getattr(position, 'volume', 0) or 0)
        if pend is not None:
            expect = pend["orig_volume"] * (1.0 - self.PARTIAL_FRAC)
            if abs(vol - expect) <= 0.011:
                st = dict(pend["state"])
                st["adopted"] = True
                self._touch(st)
                self._v5_state[ticket] = st
                self._pending_remainder = None
                self._flush_state(force=True)
                logger.info(f"[{self.name}] 余仓状态接管 Ticket={ticket} vol={vol} "
                            f"(原 {pend['orig_ticket']} {pend['orig_volume']})")
                return st
            self._pending_remainder = None
            self._flush_state(force=True)

        self._v5_state[ticket] = {
            "stoch_armed": False,
            "entry_bar": len(self.candles),
            "time_stop_fired": False,
            "partial_done": False,
            "mfe": 0.0,
            "entry_atr": self.get_indicator("atr") or 10.0,
        }
        self._touch(self._v5_state[ticket])
        self._flush_state(force=True)
        return self._v5_state[ticket]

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

    def _update_stoch_state(self, state: dict, is_buy: bool, sk: float, sd: float) -> None:
        """Stoch 反向极端区武装跟踪（替代 v4 的 RSI+MFI 武装）。"""
        if state["stoch_armed"]:
            return
        if is_buy:
            # 多头：Stoch 到超买区（K>=80 且 D>=80）→ armed
            if sk >= self.STOCH_OB and sd >= self.STOCH_OB:
                state["stoch_armed"] = True
        else:
            # 空头：Stoch 到超卖区（K<=20 且 D<=20）→ armed
            if sk <= self.STOCH_OS and sd <= self.STOCH_OS:
                state["stoch_armed"] = True

    def _stoch_trigger(self, is_buy: bool, sk: float, sd: float,
                       bb: dict, close: float) -> tuple[bool, bool]:
        """吃鱼触发条件：任一离开极端区 + 收盘收回轨内。返回 (one_left, close_cond)"""
        if is_buy:
            one_left = (sk < self.STOCH_OB or sd < self.STOCH_OB)
            close_cond = (close < float(bb["upper"]) - self.BB_EXIT_OFFSET)
        else:
            one_left = (sk > self.STOCH_OS or sd > self.STOCH_OS)
            close_cond = (close > float(bb["lower"]) + self.BB_EXIT_OFFSET)
        return one_left, close_cond

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """首触发部分平仓：Stoch armed + 离开极端区 + 收回轨内 -> 平 PARTIAL_FRAC。"""
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._init_or_adopt(position)
        self._update_mfe(state, position, bid, ask)
        self._touch(state)
        self._flush_state()  # MFE 峰值节流落盘
        if state.get("partial_done"):
            return 0.0

        vol = float(getattr(position, 'volume', 0) or 0)
        if vol < 0.01 * self.PARTIAL_MIN_LOTS:
            return 0.0

        stoch_val = self._get_stoch()
        bb = self._get_bb()
        if stoch_val is None or bb is None:
            return 0.0
        sk, sd = stoch_val
        close = self.candles[-1].close if self.candles else None
        if close is None:
            return 0.0

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        armed_before = bool(state["stoch_armed"])
        self._update_stoch_state(state, is_buy, sk, sd)
        self._touch(state)
        self._flush_state(force=armed_before != bool(state["stoch_armed"]))
        if not state["stoch_armed"]:
            return 0.0

        one_left, close_cond = self._stoch_trigger(is_buy, sk, sd, bb, close)
        if not (one_left and close_cond):
            return 0.0

        state["partial_done"] = True
        state["orig_volume"] = vol
        self._touch(state)
        self._pending_remainder = {
            "orig_ticket": ticket, "orig_volume": vol, "state": dict(state),
        }
        self._flush_state(force=True)
        logger.info(f"[{self.name}] P0部分平仓 {self.PARTIAL_FRAC * 100:.0f}% Ticket={ticket} "
                    f"Stoch K={sk:.1f}/D={sd:.1f} close={close:.2f} vol={vol} "
                    f"MFE={state['mfe']:.2f}")
        return self.PARTIAL_FRAC

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """出场：时间止损（未武装）+ 吃鱼兜底 + MFE 锁利（已分批）"""
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._init_or_adopt(position)

        stoch_val = self._get_stoch()
        bb = self._get_bb()
        if stoch_val is None or bb is None:
            return False
        sk, sd = stoch_val
        close = self.candles[-1].close if self.candles else None
        if close is None:
            return False

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        armed_before = bool(state["stoch_armed"])
        self._update_mfe(state, position, bid, ask)
        self._update_stoch_state(state, is_buy, sk, sd)
        self._touch(state)
        self._flush_state(force=armed_before != bool(state["stoch_armed"]))

        # ── 时间止损：未武装时持仓 >= 48 根 → 平仓 ──
        if not state["stoch_armed"] and not state["time_stop_fired"]:
            bars_held = len(self.candles) - state["entry_bar"]
            if bars_held >= self.TIME_STOP_BARS:
                state["time_stop_fired"] = True
                logger.info(f"[{self.name}] 时间止损: 持仓 {bars_held} 根 H1 "
                            f"Stoch 未武装, 平仓")
                self._last_exit_detail = {
                    "exit_type": "time_stop",
                    "bars_held": bars_held,
                }
                self._v5_state.pop(ticket, None)
                self._flush_state(force=True)
                return True

        # ── 吃鱼兜底（armed + 离开极端区 + 收回轨内 → 全平）──
        if state["stoch_armed"]:
            one_left, close_cond = self._stoch_trigger(is_buy, sk, sd, bb, close)
            if one_left and close_cond:
                logger.info(f"[{self.name}] 吃鱼出场 {'BUY' if is_buy else 'SELL'}: "
                            f"Stoch K={sk:.1f}/D={sd:.1f} close={close:.2f} "
                            f"partial_done={state.get('partial_done', False)}")
                self._last_exit_detail = {
                    "exit_type": "fish_exit",
                    "stoch_k": round(sk, 1),
                    "stoch_d": round(sd, 1),
                    "partial_done": state.get("partial_done", False),
                }
                self._v5_state.pop(ticket, None)
                self._flush_state(force=True)
                return True

        # ── MFE 回撤锁利（仅已分批的剩余仓位）──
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
                    self._v5_state.pop(ticket, None)
                    self._flush_state(force=True)
                    return True

        return False

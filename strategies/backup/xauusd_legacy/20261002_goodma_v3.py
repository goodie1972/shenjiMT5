"""
GoodMA v3.1_hold_observation — 还原原版：60MA 整根方向 + 触穿回买（单仓、固定 SL/TP）+ 持仓观察日志
====================================
来源: https://github.com/Yumerain/EA-MQL4  Experts/GoodMA.mq4（2026-09-27 取原码逐条对比）

与 v2.2 的差异（每条均对应原版实证 + 回测四口径验证；沿袭自 v3_orig，本版未改）：
  1. 方向标记：bar1 **整根在 60MA 一侧**（high/low 同侧）+ 严格斜率（原版语义），
     替代 v2.2 的 close-only 方向
  2. 入场：实时价**回穿 60MA 即入**（原版 bid<=maDir 多 / >=maDir 空），
     删掉 v2.2 发明的 0.3$ 窄带 —— 0.3$ 对 ATR 中位 18.7$ 是 0.016×ATR 精度要求，
     即"上线 0 成交"的零信号根因（带内全历史仅 5 次、v2.2 上线后 0 次）
  3. 删掉 v2.2 发明的 gap>=0.5 趋势强度过滤（原版无此过滤；它不是瓶颈——
     gap 条件全样本通过率 72%，但与 0.3$ 窄带组合后双通过为 0）
  4. **单仓**：自有持仓 >=1 即不开新仓（原版 OrdersCount>0 拦截；本引擎多策略并存，
     按本策略 magic 计数——原版按 symbol 计在单 EA 独占图表语境下等价）
  5. 固定 SL=$20 / TP=$50（原版 SL=200 / TP=500 点，Point=0.1 读法 ≈ $20/$50）；
     修死参数——v2.2 的 ATR 版因引擎调用 get_dynamic_sl_tp 不传 atr_val，
     恒走 atr=10 兜底，实盘一直是 $20/$35
  6. 出场仅服务器侧 SL/TP（原版注释声称"反转平仓"但源码未实现；
     v2.2 docstring 的"方向反转K线平仓"说法不实，v3 更正）

v3.1_hold_observation（2026-10-02）—— **仅新增持仓观察日志，策略语义零改动**：
  1. 新增 _log_hold_status()：持仓期间每 30 分钟或每换根一条 INFO，
     打印 浮盈($，按持仓实际手数折算) / 距 SL 价距 / 距 TP 价距 / 持仓时长 ——
     消除「持仓期零日志、用户以为引擎死了」的观测盲区（2026-10-02 出场 Bug
     报告 P2-1：goodma 全天 0 条日志，用户等不到动作手动平仓）。
  2. check_ema20_exit 返回值恒 False 不变（原版仅服务器侧 SL/TP）；
     不改参数/入场/出场 → **无需四口径重验**，F1_orig 结论继续有效。
  3. 出场变体实验（保本 / peak≥1×ATR 回吐 50%）另行在
     backtest/goodma_experiments.py 跑四口径+FollowAve，PASS 才生成候选文件。
  ⚠ 部署注意：与现役 20260927_goodma_v2.py 同 name="goodma" 并存时 scanner 按
  文件名排序取先出现者（20260927 < 20261002 → v2 胜出，v3 记 Duplicate 跳过），
  启用本文件须先把 v2 归档 strategies/backup/（主理人 6 步流程处理）。

回测依据: backtest/goodma_experiments.py 变体 F1_orig（16 变体×4 口径，2026-09-27）
  H1全样本   59 笔 / +41.25 / PF 1.05
  H1窗口(>=09-11) 8 笔 / +11.25 / PF 1.11
  M30全样本  83 笔 / +230.00 / PF 1.21
  M30窗口    10 笔 / +10.00 / PF 1.07
  → 四口径全正 = 16 变体中唯一 PASS；隔离变体 F2(5仓)/F3(TP35)/F4(移植方向) 各自 FAIL，
    原版三组件（单仓/TP50/整根方向）逐一被证明有效。
  ⚠ 已知局限：H1 利润薄（扣 $0.5/笔后约 +11）；无实盘锚点（上线至今 0 成交）；
    cross 入场在回测中按 OHLC 触达近似、实盘按实时 tick（实盘口径更优）。

部署口径（2026-09-27 双方案裁决，方案一执行）：
  部署到 **M30** 作主周期 —— F1 本身四口径全正（M30 主 +230/+10，H1 副周期 +41/+11），
  主副互换后仍满足 FollowAve。方案二（F5 + 趋势中继门禁：DI 同向/ADX≤32/ADX≤25/
  H4 同向/组合，共 5 门禁）四口径验证未通过（H1_full 全部仍为负，−46~−11），
  按预注册触发条件切换方案一；方案二记录归档于 .workbuddy/memory/2026-09-27.md。

作者: goodie1972
data源: all指标从 DataFactory TA-Lib read（get_indicator 单值 + 跨轮次记忆 prev）
"""
import logging
import time
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

STRATEGY_VERSION = "v3.1_hold_observation"
STRATEGY_MAGIC = 880401
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v3.1_hold_observation", "magic": 880401, "date": "2026-10-02",
     "desc": ("仅新增持仓观察日志（每 30 分钟或每换根一条：浮盈/距SL/距TP/持仓时长），"
              "出场逻辑零改动（check_ema20_exit 仍无条件 return False，原版仅服务器侧 SL/TP）。"
              "动机：2026-10-02 用户「价格回来了却没动作」报告 P2-1——持仓期零日志加重"
              "『引擎是不是死了』的疑虑。不改策略语义，F1_orig 四口径结论继续有效。"
              "部署须先归档 20260927_goodma_v2.py（scanner 同名先到先得）。")},
    {"version": "v3_orig", "magic": 880401, "date": "2026-09-27",
     "desc": ("还原原版 GoodMA.mq4（GitHub Yumerain/EA-MQL4 逐条对比）：方向改 bar1 整根在 "
              "MA 一侧+严格斜率；入场改实时价回穿 MA 即入（删 0.3$ 窄带与 gap0.5——"
              "零信号根因）；新增单仓拦截；固定 SL$20/TP$50 修死参数。回测 F1_orig "
              "16变体×4口径唯一四口径全正")},
    {"version": "v2.2", "magic": 880401, "date": "2026-09-11",
     "desc": ("🔴 修第二层死因：_get_prev_sma 对 get_cache() 返回的 dict 调 getattr"
              "('_indicator_cache') 永远 None → 回退用当前值近似 → 间距永远 0 → 永远"
              "\"趋势强度不足\"跳过。v2.2 改跨轮次记忆：记录每根已闭合 bar1 的 SMA 值，"
              "换根时旧值即 prev（纯记忆非自算，不依赖 DB sma_60 历史积累；启动后首个 H1 "
              "周期内方向判定不可用属正常）。")},
    {"version": "v2", "magic": 880401, "date": "2026-09-11",
     "desc": ("🔴 修上线 23 天零开仓：依赖的 DataFactory 动态键 sma_60 不在指标白名单，"
              "get_indicator 返回 None 后静默 return，入场逻辑从未执行。fail-loud：关键指标"
              "缺失打 warning（限一次）。配合 DataFactory v9（SMA 补 37/60）修复。")},
    {"version": "v1", "magic": 880401, "date": "2026-08-19",
     "desc": "初始移植：Yumerain/EA-MQL4 GoodMA.mq4 60MA 方向 + 回踩入场"},
]


class GoodMAStrategy(BaseStrategy):
    """GoodMA v3.1 — 原版忠实：60MA 整根方向 + 触穿回买 + 单仓 + 固定 SL/TP + 持仓观察日志"""

    name = "goodma"
    default_timeframe = "M30"
    TIMEFRAME = "M30"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ── 参数（与回测 F1_orig 逐项一致）──
    DIR_MA_PERIOD = 60        # 方向/入场均线周期（原版 DirMaPeriod=60）
    SL_USD = 20.0             # 固定止损美元（原版 SL=200 点，Point=0.1 读法）
    TP_USD = 50.0             # 固定止盈美元（原版 TP=500 点）

    # ── 持仓观察日志节流（v3.1 新增）──
    HOLD_LOG_INTERVAL = 1800  # 同一票最短 30 分钟一条；换根（bar1 变化）额外触发

    # ── 固定手数（原版 Lots=0.01）──
    FIXED_LOTS = 0.01

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._last_direction: Optional[str] = None
        self._indicator_warned = False
        self._sma_track: dict = {}   # period -> {bar1_time, cur, prev}（v2.2 跨轮次记忆）
        # v3.1：持仓观察日志节流 {ticket -> (上次日志 epoch, 上次 bar1 时间)}
        self._hold_log_state: dict = {}

    def _warn_indicator_missing(self, detail: str):
        """fail-loud：关键指标缺失只警告一次（历史教训：静默 return 导致 23 天零开仓）"""
        if not self._indicator_warned:
            self._indicator_warned = True
            logger.warning(f"[{self.name}] 关键指标缺失，入场判定无法进行: {detail} "
                           f"（检查 DataFactory 指标白名单，需 >=v9）")

    # ─────────────── 辅助 ───────────────

    def _get_sma(self, period: int) -> Optional[float]:
        return self.get_indicator(f"sma_{period}")

    def _get_prev_sma(self, period: int, bar1_time, cur_val: float) -> Optional[float]:
        """上一根已闭合 bar1 的 SMA（v2.2 跨轮次记忆；get_indicator 仅返回单值）。
        启动后首个 K 线周期内 prev 不可得（属正常），此后完全自洽。"""
        st = self._sma_track.get(period)
        if st is None or st.get("bar1_time") != bar1_time:
            prev = st.get("cur") if st else None
            self._sma_track[period] = {"bar1_time": bar1_time, "cur": cur_val, "prev": prev}
            return prev
        st["cur"] = cur_val
        return st.get("prev")

    def _own_position_count(self) -> int:
        """本策略（同 magic）当前持仓数。原版按 symbol 计数（单 EA 独占图表），
        本引擎多策略并存 → 按 magic 计；查询失败按有仓处理（fail-closed 防重复开仓）。"""
        try:
            positions = self.bridge.get_positions()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[{self.name}] get_positions 失败，按有仓处理: {e}")
            return 1
        return sum(1 for p in positions if p.magic == self.magic)

    # ─────────────── 入场逻辑 ───────────────

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < self.DIR_MA_PERIOD + 5:
            return None

        bar1 = candles[-2]        # 已闭合 K 线（方向判定：整根在 MA 哪一侧）
        live = candles[-1].close  # 实时价（bar0 close，逐 tick 更新 ≈ 原版 lastTick.bid）

        # 60 SMA
        ma = self._get_sma(self.DIR_MA_PERIOD)
        if ma is None or ma <= 0:
            self._warn_indicator_missing(f"sma_{self.DIR_MA_PERIOD} 不可用")
            return None
        ma_prev = self._get_prev_sma(self.DIR_MA_PERIOD, bar1.time, ma)
        if ma_prev is None or ma_prev <= 0:
            self._warn_indicator_missing(
                f"sma_{self.DIR_MA_PERIOD} 前值未积累（启动后首个 K 线周期内正常，等待换根）")
            return None

        # ── 方向标记（原版）：bar1 整根在 MA 一侧 + 严格斜率 ──
        # 多：bar1 最低价 >= MA 且最高价 >= MA 且 MA 上行
        # 空：bar1 最高价 <= MA 且最低价 <= MA 且 MA 下行
        if ma > ma_prev and bar1.low >= ma and bar1.high >= ma:
            direction = "UP"
        elif ma < ma_prev and bar1.high <= ma and bar1.low <= ma:
            direction = "DOWN"
        else:
            self._last_direction = None
            return None
        self._last_direction = direction

        # ── 单仓拦截（原版 CalcForOpen: openCount>0 不开新仓）──
        if self._own_position_count() >= 1:
            return None

        # ── 入场（原版）：实时价回穿 MA 即入，无带宽限制 ──
        if direction == "UP" and live <= ma:
            logger.info(f"[{self.name}] 原版做多: 实时价 {live:.2f} 回穿 MA{self.DIR_MA_PERIOD}"
                        f"={ma:.2f}（方向 UP，bar1 整根在上方）")
            return (OrderType.BUY, 1, 0, ["ORIG-FULLBAR-MA60", "ORIG-CROSS"], [], {})
        if direction == "DOWN" and live >= ma:
            logger.info(f"[{self.name}] 原版做空: 实时价 {live:.2f} 回穿 MA{self.DIR_MA_PERIOD}"
                        f"={ma:.2f}（方向 DOWN，bar1 整根在下方）")
            return (OrderType.SELL, 0, 1, [], ["ORIG-FULLBAR-MA60", "ORIG-CROSS"], {})

        logger.debug(f"[{self.name}] 方向 {direction}，等待回穿: 实时价 {live:.2f} / MA {ma:.2f}")
        return None

    # ─────────────── SL/TP ───────────────

    def get_dynamic_sl_tp(self, direction: str, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        """固定 SL/TP（原版 200/500 点语义）。

        v3 修死参数：引擎调用不传 atr_val（main.py:2422/2474），v2.2 的 ATR 版恒走
        atr=10 兜底（实盘一直 $20/$35）。v3 显式常数 $20/$50，与回测 F1_orig 同口径。
        """
        if direction == OrderType.BUY:
            return entry_price - self.SL_USD, entry_price + self.TP_USD
        return entry_price + self.SL_USD, entry_price - self.TP_USD

    # ─────────────── 出场 ───────────────

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """策略侧不出场——仅服务器侧 SL/TP（与原版一致；原版"反转平仓"仅存在于注释，
        源码未实现 OrderClose）。

        v3.1：仅在此追加持仓观察日志（每 30 分钟或每换根一条），返回值恒 False 不变。
        """
        self._log_hold_status(position, bid, ask)
        return False

    def _log_hold_status(self, position, bid: float, ask: float) -> None:
        """v3.1：持仓观察日志 —— 浮盈 / 距 SL / 距 TP / 持仓时长（节流：30 分钟或换根）。

        纯观测，不参与任何出场判定；数据口径与引擎/PaperBridge 一致：
        浮盈 = 价差 × 持仓实际手数 × 100。
        """
        try:
            now = time.time()
            bar1_time = None
            if len(self.candles) >= 2:
                bar1_time = self.candles[-2].time
            last_ts, last_bar = self._hold_log_state.get(position.ticket, (0.0, None))
            if now - last_ts < self.HOLD_LOG_INTERVAL and bar1_time == last_bar:
                return
            self._hold_log_state[position.ticket] = (now, bar1_time)
            # 内存护栏：异常残留（票号集合过大）时整体重置（观察日志丢失一条可接受）
            if len(self._hold_log_state) > 500:
                self._hold_log_state = {position.ticket: (now, bar1_time)}

            is_buy = position.order_type in ("OP_BUY", "BUY")
            price = bid if is_buy else ask
            volume = position.volume if (position.volume and position.volume > 0) else self.FIXED_LOTS
            dist = (price - position.open_price) if is_buy else (position.open_price - price)
            pnl_usd = dist * volume * 100
            # 距 SL/TP 价距（正数=还有多少空间；None=未设置）
            if is_buy:
                sl_dist = price - position.stop_loss if position.stop_loss else None
                tp_dist = position.take_profit - price if position.take_profit else None
            else:
                sl_dist = position.stop_loss - price if position.stop_loss else None
                tp_dist = price - position.take_profit if position.take_profit else None
            # 持仓时长：优先真实开仓时间（open_time），解析失败用首次日志时刻近似
            hold_str = "?"
            raw = str(getattr(position, "open_time", "") or "")
            try:
                hold_str = f"{max(0, now - int(raw)) / 3600:.1f}h"
            except (ValueError, TypeError):
                pass
            _fmt = lambda v: f"{v:.2f}" if v is not None else "未设置"
            logger.info(
                f"[{self.name}] HoldStatus ticket={position.ticket} "
                f"{'BUY' if is_buy else 'SELL'} 入场={position.open_price:.2f} 现价={price:.2f} "
                f"浮盈=${pnl_usd:.2f} 距SL={_fmt(sl_dist)} 距TP={_fmt(tp_dist)} "
                f"持仓={hold_str}（策略侧仅服务器SL/TP出场）"
            )
        except Exception as e:  # noqa: BLE001 —— 观测日志绝不允许影响出场判定
            logger.warning(f"[{self.name}] HoldStatus 日志失败: {e}")

    def mark_extreme_entry(self, ticket: int | str):
        pass

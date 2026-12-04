"""
m15_followave v1.7 — M15 Stoch+BBI+BB 趋势跟踪策略（带 Trailing Stop）
====================================================
v1.7 改进（2026-10-14，P0 出场状态持久化修复）：
- 🔴 修复出场状态失忆 bug（引擎重启丢失 peak/trail_peak/partial_atr 等）
- 出场状态持久化至 data/strategy_state/m15_followave_exit_state.json
- 新增 _load_state()/_flush_state() 方法，重启后惰性恢复出场状态
- 持久化字段：exit_count/trail_peak/last_bar_time/touched_bb_extreme/partial_done/partial_atr
- 15s 节流写入，48h TTL 过期清理，最多保留 50 个 ticket
- 参考 ema_regime_m30 v2 实现模式（同款持久化基础设施）
====================================================
核心逻辑：
- 趋势方向：±DI 门禁确认（|+DI - -DI| > 2）+ 方向（+DI > -DI 做多，-DI > +DI 做空）
- 入场：BBI 上方 + Stoch 金叉穿越 + K < 80 + 价格 ≥ BB 中轨
- 出场优先级（多头，空头对称）：
  ⓪ 分批止盈（v1.5，引擎层可选钩子）：已闭合 bar1 收盘达 入场价±3.0×ATR(入场冻结) → 先平 50%
  ① 超买死叉止盈：曾触 BB 上轨(high≥bb_top-3) + Stoch K>80 死叉
  ② 趋势反转止盈：close < BBI 且 bb_mid_direction==down（BB中轨/SMA20 斜率作趋势过滤），连续 3 根
  ③ BB 硬止损：已完成 K 线收盘跌破 BB 下轨
  ④ Trailing Stop：4.0×ATR 从已完成 K 线最高点回撤锁利
- 所有信号基于已完成 K 线（candles[-2]），避免未完成 K 线噪音

时间周期：M15

v1.2 改进：
- bbi_dir 修正：改用 get_indicator("bb_mid_direction")，趋势反转出场真正生效
- 新增超买死叉止盈：曾触 BB 上轨 + K>80 死叉 → 主动止盈（优先级最高）
- 新增 Trailing Stop：4.0×ATR（M15 优化）
- 出场优先级调整：止盈在前，止损在后
- Stoch 止盈参数与入场参数分离（80/20 vs 70/30）

v1.3 改进（2026-09-06，基于库内全样本 M15 8790 根 + M30 5419 根回测）：
- 【P1 唯一采纳的策略改动】入场阈值 STOCH_K_OVERBOUGHT/OS 由 70/30 放宽回 80/20。
  依据：70/30 是 v1.1 为"对称性"引入、无回测依据；v1.0 原为 80/20。
  全样本回测（方向源沿用 v1.2 的 bb_mid_direction）：M15 +562.8→+684.7（PF 1.25→1.29），
  M30 +332.3→+507.9（PF 1.16→1.22）。两周期同向为正，且利润不再依赖少数大赢单
  （M30 去 Top3 由 +4.6 升至 +169.2）。
- 【P0 方向源：经 A/B 验证后撤销切换】曾尝试改读 DataFactory v6 新增的真实
  bbi_direction（BBI 方向），但全样本 A/B 表明：同 80/20 阈值下，真实 BBI 方向在
  M15 反亏 +462.8（proxy+80/20 +684.7 → real+80/20 +221.9），仅 M30 多 +54.6
  （+507.9 → +562.5），综合两周期净亏约 +408。故 v1.3 维持 v1.2 的 bb_mid_direction
  （BB 中轨/SMA20 斜率）作趋势反转过滤——它在本策略上 empirically 更优，且消除了
  "回测用 BBI/实盘用 SMA20"的口径分裂（现两者统一为 bb_mid_direction）。
- 其余候选（出场层数、趋势反转确认根数、止盈阈值、移动止损倍数）未通过跨周期
  一致性检验：M15 的增益全部由 M30 恶化换来，判定过拟合，一律不采纳。
- 详见 strategies/docs/strategies/followave_improvement_analysis.md

v1.4 改进（2026-09-10，入场质量专题回测）：
- 【唯一采纳】±DI 幅度门禁 DI_GATE 由 5 放宽到 2（±DI 方向判断不变，只放宽"幅度"门槛）。
  依据：入场质量对照实验（出场引擎锁定 v1.3、只替换入场，隔离变量）表明 di_diff>5
  在 M15 上过紧（正是 M15 噪声大、假信号多的成因），放宽到 >2 后全样本两周期同步"三赢"：
    M15 +1526.7→+1943.4（PF 1.26→1.31，Top5 占净利 77%→61%）
    M30  +879.6→+1288.2（PF 1.19→1.25，Top5 占净利 134%→93%）
  分段稳健性（防过拟合）：M15 三子窗口（前半/后半/近两周）全为正（Δ+240/+177/+3）；
  M30 净正但增益前置（前半 Δ+445、后半 Δ-36、近两周仅 19 笔样本过小判为噪声）。
  >2 在 M15/M30 全部六个子窗口上均不劣于 >3，故取阈值 2。
- 经实测排除的非采纳候选：DI 金叉/死叉替代门禁（PF 升但总利润腰斩 ~70%）、
  CCI>-100（no-op，被现有入场条件完全覆盖）、CCI>100 强阈值、20根新高突破/ HH+HL
  （仅利 M30 而伤 M15，跨周期不一致）。
- 报告：tmp/followave_entry_quality_findings.md；脚本：backtest/followave_entry_quality.py(+round2/3)

v1.5 改进（2026-09-10，分批止盈专题回测）：
- 【唯一采纳】新增分批止盈：已闭合 bar1 收盘达 入场价 ± 3.0×ATR（ATR 取入场时冻结值）时
  先平掉 50%，剩余仓位继续按 ①~④ 管理；每笔仅触发一次（partial_done 守卫）。
  依据：方案A 对照实验（入场锁 v1.4，出场在原 v1.3 规则上只叠加分批止盈，每笔仍记 1 条
  交易、PnL 取"分批+剩余"混合值）表明 "3.0×ATR 平 50%" 是参数前沿上的双周期最优——
  几乎零代价地压低利润集中度：
    M15 全样本 +1943.4→+1885.4（-3%）PF 1.31→1.30，Top5 占净利 61%→51%，去Top5 +768→+921
    M30 全样本 +1288.2→+1404.7（+9%）PF 1.25→1.28，Top5 占净利 93%→75%，去Top5 +90→+354
  两周期合计 PnL 反升 +59，胜率同步改善（M15 43.9%→47%，M30 47.0%→~50%）。
- 落地形态（引擎通用能力，非策略私有）：引擎 v3 在常规出场前调用策略可选钩子
  check_partial_exit(pos,bid,ask)->比例(0~1)，按手数部分平仓（实时走 F072、纸面由 PaperBridge
  结算），部分平仓单独成一条成交记录（ticket 加 "p1" 后缀、exit_reason=partial_tp）。
  全局开关 RuntimeConfig.partial_exit_enabled（默认开），关闭即完全禁用分批止盈。
- 已实测排除：分批后收紧剩余仓位 trailing（M30 亮眼但 M15 -325，重演"收紧 trailing 伤 M15"）、
  保本止损（M15/M30 双负且集中度反恶化）、1.0ATR 平仓（代价最大）、1.5ATR 平 50%（M15 -207）。
- 报告：tmp/followave_partial_tp_findings.md；脚本：backtest/followave_partial_tp.py(+_sweep/_seg)

v1.6 改进（2026-09-27，P0 归因修复——交易行为零变化）：
- 出场八分支（①stoch止盈 / ②趋势反转 / ③BB硬止损 / ④trailing × 多空两向）在 return True 前
  补写 self._last_exit_detail = {"exit_type": ..., ...}，引擎 main.py 读取后写入 trades.exit_detail
- mark_extreme_entry 入场时清空 _last_exit_detail，防上一笔的旧值贴到非策略出场（如订单 SL）
- 背景：实盘 M15 118 笔 / M30 77 笔出场归因恒空，后续调参盲飞；修法与 sanqing v12 同款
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

STRATEGY_VERSION = "v1.7"
STRATEGY_MAGIC = 661401
STRATEGY_LEGACY_MAGICS: list[int] = []
STRATEGY_CHANGELOG = [
    {"version": "v1.7", "magic": 661401, "date": "2026-10-14",
     "desc": ("P0 出场状态持久化修复：_exit_state（exit_count/trail_peak/last_bar_time/"
              "touched_bb_extreme/partial_done/partial_atr）落盘至 data/strategy_state/"
              "m15_followave_exit_state.json（原子写+15s节流+48h清理），重启后惰性恢复。"
              "修复引擎重启导致 trail_peak 失忆、chandelier 阈值抬高的 bug。"
              "参考 ema_regime_m30 v2 实现模式")},
    {"version": "v1.6", "magic": 661401, "date": "2026-09-27",
     "desc": ("P0 归因修复（交易行为零变化）：出场八分支补写 _last_exit_detail"
              "（exit_type: stoch_cross_tp/trend_reversal/bb_hard_stop/trail_stop + partial 标记），"
              "mark_extreme_entry 入场清空防串值；修复实盘 118 笔出场无归因")},
    {"version": "v1", "magic": 661401, "date": "2026-08-21",
     "desc": "首次发布：M15 Stoch+BBI+BB 趋势跟踪，±DI门禁，无 trailing stop"},
    {"version": "v1.1", "magic": 661401, "date": "2026-08-27",
     "desc": "修复：K线级出场确认、BBI斜率启用、穿越检测、阈值70/30对称"},
    {"version": "v1.2", "magic": 661401, "date": "2026-08-28",
     "desc": "bbi_dir修正(get_indicator)、新增超买死叉止盈(K>80/触BB上轨)、新增Trailing Stop(4.0×ATR/M15优化)、出场优先级调整"},
    {"version": "v1.3", "magic": 661401, "date": "2026-09-06",
     "desc": ("P1 入场阈值 70/30 放宽回 80/20（撤销 v1.1 无回测依据的收紧），全样本回测 "
              "M15 +562.8→+684.7、M30 +332.3→+507.9，双周期同向为正且利润不依赖少数大赢单；"
              "P0 方向源切换(bb_mid_direction→真实bbi_direction)经 A/B 验证后撤销：真实 BBI 方向 "
              "在 M15 净亏 +462.8、仅 M30 多 +54.6，综合净亏，故维持 bb_mid_direction(SMA20斜率) "
              "作趋势反转过滤。其余候选未通过跨周期一致性检验(判过拟合)不采纳")},
    {"version": "v1.4", "magic": 661401, "date": "2026-09-10",
     "desc": ("±DI 幅度门禁 DI_GATE 5→2（入场质量对照实验，出场锁定 v1.3）：全样本 "
              "M15 +1526.7→+1943.4 PF1.26→1.31 Top5占77%→61%、M30 +879.6→+1288.2 "
              "PF1.19→1.25 Top5占134%→93%，两周期同步三赢；M15 分段三窗口全正(Δ+240/+177/+3)稳健，"
              "M30 增益前置(前半+445/后半-36/近两周19笔噪声)。>2 在六个子窗口均不劣于 >3 故取 2。"
              "实测排除 DI 金叉替代门禁/CCI>-100/CCI>100/20根突破/HH+HL 等候选(伤利或跨周期不一致)")},
    {"version": "v1.5", "magic": 661401, "date": "2026-09-10",
     "desc": ("新增分批止盈（引擎通用钩子 check_partial_exit）：已闭合 bar1 收盘达 入场价±3.0×ATR"
              "（ATR 入场冻结）时先平 50%，剩余仓位继续按原规则管理。方案A 对照实验（入场锁 v1.4，"
              "出场只叠加分批，每笔记 1 条混合 PnL）显示双周期几乎零代价降集中度："
              "M15 +1943.4→+1885.4(-3%) PF1.31→1.30 Top5 61%→51% 去Top5 +768→+921；"
              "M30 +1288.2→+1404.7(+9%) PF1.25→1.28 Top5 93%→75% 去Top5 +90→+354；合计 PnL +59。"
              "实测排除 剩余仓位收紧 trailing/保本止损/1.0ATR平仓/1.5ATR平50% 等候选。"
              "落地依赖引擎 v3 部分出场钩子 + PaperBridge v2 部分平仓；开关 partial_exit_enabled")},
]


class M15FollowAveStrategy(BaseStrategy):
    """M15 FollowAve — Stoch+BBI+BB 趋势跟踪（带 Trailing Stop）"""

    name = "m15_followave"
    default_timeframe = "M15"
    TIMEFRAME = "M15"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ── 参数（回测确定）──
    DI_GATE = 2               # ±DI 差值门禁（v1.4：5→2，放宽过紧的幅度门槛）
    EXIT_CONFIRM_BARS = 3     # 出场确认 K 线数
    TRAIL_ATR = 4.0           # 4.0×ATR trailing stop（M15 回测优化）

    # ── 分批止盈（v1.5）──
    PARTIAL_TP_ATR = 3.0      # 触及 入场价±3.0×ATR（入场冻结）时部分止盈
    PARTIAL_TP_FRAC = 0.50    # 部分止盈平仓比例（50%）
    PARTIAL_TP_MIN_LOTS = 1   # 持仓须 ≥ 1×最小手数(0.01) 才可拆分（v5 引擎 remain=0 兜底，0.01 手亦放行）

    # ── Stoch ──
    # 入场阈值 80/20（v1.3）：v1.1 收紧为 70/30 时无回测依据，v1.3 撤销该收紧恢复 v1.0 原值。
    # 全样本实盘口径回测双周期同向为正，是本轮唯一通过跨周期一致性检验的改动。
    STOCH_K_OVERBOUGHT = 80   # 入场超买阈值（K<80 才允许做多）
    STOCH_K_OVERSOLD = 20     # 入场超卖阈值（K>20 才允许做空）
    STOCH_EXIT_OVERBOUGHT = 80  # 止盈超买阈值（K>80 死叉止盈做多）
    STOCH_EXIT_OVERSOLD = 20    # 止盈超卖阈值（K<20 金叉止盈做空）

    # ── BB 触碰容差 ──
    BB_EXTREME_TOLERANCE = 3  # 接近 BB 上/下轨多少点算"触碰过"

    # ── 风控 ──
    FIXED_LOTS = 0.01
    MAX_SLIPPAGE = 30

    # ── v1.7：出场状态持久化 ──
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0     # 节流：两次落盘最小间隔（秒）
    STATE_MAX_AGE = 48 * 3600       # 单 ticket 状态最长保留（秒）
    STATE_MAX_TICKETS = 50          # 最多保留的 ticket 数

    # 禁用 BaseStrategy 的默认出场
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    @staticmethod
    def _verify_entry(signal, tick_price, latest, item=None):
        """入场验证：检查当前价格与 K 线方向是否一致"""
        direction = signal.get("direction", "BUY")
        bbi = latest.get("bbi", 0)
        bb = latest.get("bb") or {}
        bb_mid = bb.get("mid", 0)
        candles = latest.get("candles", [])

        # 检查 K 线方向
        candle_trending_up = False
        candle_trending_down = False
        if len(candles) >= 2:
            # 当前未完成 K 线 (candles[-1]) 和前一已完成 K 线 (candles[-2])
            curr = candles[-1]
            prev = candles[-2]
            # 检查当前 K 线是否在上涨 (收盘价 > 开盘价)
            if hasattr(curr, 'close') and hasattr(curr, 'open'):
                candle_trending_up = curr.close > curr.open
                candle_trending_down = curr.close < curr.open
            # 或者检查连续两根 K 线
            if not candle_trending_up and not candle_trending_down:
                candle_trending_up = curr > prev  # 假设支持比较
            elif hasattr(curr, 'close'):
                candle_trending_up = curr.close > prev.close
                candle_trending_down = curr.close < prev.close

        if direction == OrderType.BUY:
            # 多头入场：价格必须在 BBI 上方
            if bbi and tick_price < bbi:
                logger.info(f"[M15FollowAve] 拒绝 BUY 入场：价格 {tick_price:.2f} < BBI {bbi:.2f}")
                return False
            # 价格必须在 BB 中轨上方
            if bb_mid and tick_price < bb_mid:
                logger.info(f"[M15FollowAve] 拒绝 BUY 入场：价格 {tick_price:.2f} < BB中轨 {bb_mid:.2f}")
                return False
            # K 线方向必须上涨（或至少不强烈下跌）
            if candle_trending_down and not candle_trending_up:
                logger.info(f"[M15FollowAve] 拒绝 BUY 入场：K 线方向下跌")
                return False
        else:
            # 空头入场：价格必须在 BBI 下方
            if bbi and tick_price > bbi:
                logger.info(f"[M15FollowAve] 拒绝 SELL 入场：价格 {tick_price:.2f} > BBI {bbi:.2f}")
                return False
            # 价格必须在 BB 中轨下方
            if bb_mid and tick_price > bb_mid:
                logger.info(f"[M15FollowAve] 拒绝 SELL 入场：价格 {tick_price:.2f} > BB中轨 {bb_mid:.2f}")
                return False
            # K 线方向必须下跌（或至少不强烈上涨）
            if candle_trending_up and not candle_trending_down:
                logger.info(f"[M15FollowAve] 拒绝 SELL 入场：K 线方向上涨")
                return False

        return True

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._exit_state: dict = {}
        self._last_exit_detail: Optional[dict] = None   # v1.6：出场归因（引擎读取写入 trades.exit_detail）
        # v1.7 持久化基础设施
        self._state_lock = threading.Lock()
        self._last_flush_ts: float = 0.0
        self._state_warned = False
        self._load_state()

    # ─────────────── 辅助 ───────────────

    # ═══════════════ v1.7 状态持久化 ═══════════════

    def _state_path(self) -> str:
        return os.path.join(self.STATE_DIR, f"{self.name}_exit_state.json")

    def _load_state(self) -> None:
        """重启后恢复出场状态。坏文件只警告，不让策略瘫痪。"""
        try:
            path = self._state_path()
            if not os.path.exists(path):
                return
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            tickets = data.get("tickets") or {}
            now = time.time()
            n = 0
            for t, st in tickets.items():
                try:
                    if now - float(st.get("saved_at", 0)) > self.STATE_MAX_AGE:
                        continue
                    self._exit_state[str(t)] = {
                        "exit_count": int(st.get("exit_count", 0)),
                        "trail_peak": (float(st["trail_peak"]) if st.get("trail_peak") is not None else None),
                        "last_bar_time": st.get("last_bar_time"),
                        "touched_bb_extreme": bool(st.get("touched_bb_extreme", False)),
                        "partial_done": bool(st.get("partial_done", False)),
                        "partial_atr": (float(st["partial_atr"]) if st.get("partial_atr") is not None else None),
                        "saved_at": float(st.get("saved_at", now)),
                    }
                    n += 1
                except (KeyError, TypeError, ValueError):
                    continue
            if n:
                logger.info(f"[{self.name}] 恢复出场状态 {n} 个 ticket（v1.7 持久化）")
        except Exception as e:  # noqa: BLE001 —— 状态恢复失败不阻塞交易
            if not self._state_warned:
                self._state_warned = True
                logger.warning(f"[{self.name}] 出场状态文件读取失败（按无状态继续）: {e}")

    def _flush_state(self, force: bool = False) -> None:
        """节流落盘。任何异常只警告一次，绝不影响交易主逻辑。"""
        try:
            now = time.time()
            with self._state_lock:
                if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                    return
                self._last_flush_ts = now
                # 清理过期 ticket
                cutoff = now - self.STATE_MAX_AGE
                stale = [t for t, st in self._exit_state.items()
                         if float(st.get("saved_at", 0)) < cutoff]
                for t in stale:
                    self._exit_state.pop(t, None)
                # 超量保护：保留最近的
                if len(self._exit_state) > self.STATE_MAX_TICKETS:
                    keep = sorted(self._exit_state.items(),
                                  key=lambda kv: float(kv[1].get("saved_at", 0)),
                                  reverse=True)[: self.STATE_MAX_TICKETS]
                    self._exit_state = dict(keep)
                payload = {
                    "strategy": self.name,
                    "state_version": 1,
                    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "tickets": self._exit_state,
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

    # ─────────────── 辅助（继续）───────────────

    def _get_bb(self) -> Optional[dict]:
        bb = self.get_indicator("bb")
        if isinstance(bb, dict) and "mid" in bb:
            return bb
        return None

    def _compute_stoch_completed(self) -> Optional[tuple]:
        """已完成 K 线的 Stoch(5,3,3)，返回 (k_curr, d_curr, k_prev, d_prev)。

        curr = bar1(已闭合)，prev = bar2。均由 DataFactory 基于已闭合 K 线预算
        （stoch_5_3_3 取当前；stoch_k_prev/stoch_d_prev 取前一根），不再自算。
        """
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

    # ─────────────── 入场逻辑 ───────────────

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 30:
            return None

        # 使用已完成 K 线（candles[-2]）
        completed = candles[-2]
        close = completed.close
        bbi = self.get_indicator("bbi")
        bb = self._get_bb()
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")

        if any(v is None for v in [bbi, pdi, ndi, bb]):
            return None

        # 计算已完成 K 线的 Stoch 穿越检测
        stoch_vals = self._compute_stoch_completed()
        if stoch_vals is None:
            return None
        stoch_k, stoch_d, stoch_k_prev, stoch_d_prev = stoch_vals

        bb_mid = bb.get("mid", 0)

        # ── ±DI 门禁（v1.4：幅度门槛放宽到 2；方向仍由下方 pdi/ndi 大小决定）──
        di_diff = abs(pdi - ndi)
        if di_diff <= self.DI_GATE:
            return None

        # ── 多头：+DI > -DI, 价格>BBI, Stoch金叉穿越, K<80, 价格>=BB中轨 ──
        if pdi > ndi:
            golden_cross = (stoch_k > stoch_d and stoch_k_prev <= stoch_d_prev)
            if close > bbi and golden_cross and stoch_k < self.STOCH_K_OVERBOUGHT and close >= bb_mid:
                logger.info(f"[{self.name}] 信号做多: +DI={pdi:.1f} > -DI={ndi:.1f} "
                            f"BBI={bbi:.2f} StochK={stoch_k:.1f} close={close:.2f}")
                return (OrderType.BUY, 1, 0, ["FOLLOWAVE-LONG"], [], {
                    "bbi": round(bbi, 2), "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
                    "pdi": round(pdi, 1), "ndi": round(ndi, 1), "bb_mid": round(bb_mid, 2)
                })

        # ── 空头：-DI > +DI, 价格<BBI, Stoch死叉穿越, K>20, 价格<=BB中轨 ──
        else:
            death_cross = (stoch_k < stoch_d and stoch_k_prev >= stoch_d_prev)
            if close < bbi and death_cross and stoch_k > self.STOCH_K_OVERSOLD and close <= bb_mid:
                logger.info(f"[{self.name}] 信号做空: -DI={ndi:.1f} > +DI={pdi:.1f} "
                            f"BBI={bbi:.2f} StochK={stoch_k:.1f} close={close:.2f}")
                return (OrderType.SELL, 0, 1, [], ["FOLLOWAVE-SHORT"], {
                    "bbi": round(bbi, 2), "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
                    "pdi": round(pdi, 1), "ndi": round(ndi, 1), "bb_mid": round(bb_mid, 2)
                })

        return None

    # ─────────────── SL/TP ───────────────

    def get_dynamic_sl_tp(self, direction: str, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        """宽止损兜底（BB 下轨止损更灵敏，但用 ATR 兜底）"""
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if atr_val <= 0:
            atr_val = 10.0
        stop_dist = max(atr_val * 3.0, 30.0)
        if direction == OrderType.BUY:
            return round(entry_price - stop_dist, 2), 0
        else:
            return round(entry_price + stop_dist, 2), 0

    # ─────────────── 出场逻辑 ───────────────

    def mark_extreme_entry(self, ticket: int | str):
        """引擎告知入场已成交，初始化出场状态（幂等：已有状态不覆盖）

        partial_atr 在入场时冻结 ATR（回测口径 c[eb-1]['atr']），供分批止盈算触发距离，
        避免 ATR 随时间漂移导致触发价不一致。
        """
        self._last_exit_detail = None   # v1.6：新仓出生即清空，防上一笔出场归因串到本笔
        if str(ticket) in self._exit_state:
            return
        self._exit_state[str(ticket)] = {
            "exit_count": 0,
            "trail_peak": None,
            "last_bar_time": None,
            "touched_bb_extreme": False,
            "partial_done": False,
            "partial_atr": self.get_indicator("atr"),
            "saved_at": time.time(),  # v1.7 持久化时间戳
        }
        self._flush_state(force=True)  # v1.7 立即落盘

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """分批止盈（引擎可选钩子）：返回平仓比例 0~1（0 = 不动作）。

        规则（与 backtest/followave_partial_tp.py 的 pt_levels=((3.0, 0.50),) 同口径）：
        已闭合 bar1 收盘达 入场价 ± PARTIAL_TP_ATR×ATR(入场冻结) 时平掉 PARTIAL_TP_FRAC。
        触发判定用已闭合 K 线（未形成 bar 不参与），每笔仅触发一次（partial_done 守卫）。
        """
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._exit_state.get(ticket)
        if state is None or state.get("partial_done"):
            return 0.0

        candles = self.candles
        if not candles or len(candles) < 3:
            return 0.0
        close = candles[-2].close          # 已闭合 bar1，无重绘

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        entry = getattr(position, 'open_price', None)
        if not entry or entry <= 0:
            return 0.0

        # 手数不足以拆分（需 ≥ PARTIAL_TP_MIN_LOTS 个最小手数）→ 放弃分批，交由常规出场
        if float(getattr(position, 'volume', 0) or 0) < 0.01 * self.PARTIAL_TP_MIN_LOTS:
            return 0.0

        atr = state.get("partial_atr")
        if atr is None or atr <= 0:
            atr = self.get_indicator("atr")       # 兜底：入场时缓存未就绪则此刻补抓
            if atr is None or atr <= 0:
                return 0.0
            state["partial_atr"] = atr

        dist = self.PARTIAL_TP_ATR * atr
        reached = (close - entry) >= dist if is_buy else (entry - close) >= dist
        if not reached:
            return 0.0

        state["partial_done"] = True
        self._flush_state(force=True)  # v1.7 分批止盈落盘
        logger.info(f"[{self.name}] 分批止盈 {self.PARTIAL_TP_FRAC * 100:.0f}% "
                    f"{'LONG' if is_buy else 'SHORT'}: entry={entry:.2f} close={close:.2f} "
                    f"触发={self.PARTIAL_TP_ATR}×ATR({atr:.2f})={dist:.2f}")
        return self.PARTIAL_TP_FRAC

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """趋势反转出场 + BB 硬止损 + Trailing Stop（全部基于已完成 K 线）"""
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._exit_state.get(ticket)
        if state is None:
            return False

        candles = self.candles
        if not candles or len(candles) < 3:
            return False

        # 使用已完成 K 线（candles[-2]）
        completed = candles[-2]
        completed_time = completed.time
        close = completed.close
        high = completed.high
        low = completed.low

        # 同一根已完成 K 线只处理一次，避免重复触发
        if state.get("last_bar_time") == completed_time:
            return False

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))

        bbi = self.get_indicator("bbi")
        bb = self._get_bb()
        if bbi is None or bb is None:
            return False

        bb_bot = bb.get("lower", 0)
        bb_top = bb.get("upper", 0)
        atr_val = self.get_indicator("atr") or 10.0

        # BBI 斜率方向（直接从 DataFactory 缓存读取）
        # 趋势方向过滤用 bb_mid_direction（BB 中轨 = SMA20 斜率）。
        # 注：这不是真实 BBI 方向。全样本 A/B 显示，M15 上用 SMA20 方向作趋势反转过滤
        # 比真实 bbi_direction 多 +462.8 PnL（proxy+80/20 +684.7 vs real+80/20 +221.9），
        # M30 上真实方向仅多 +54.6；综合两周期保留 proxy 方向。DataFactory v6 已新增
        # 名实相符的 bbi_direction，但本策略 v1.3 维持 bb_mid_direction。
        bbi_dir = self.get_indicator("bb_mid_direction") or "flat"

        # 标记已处理此 K 线
        state["last_bar_time"] = completed_time

        # Stoch 穿越（用于超买/超卖止盈）
        stoch_vals = self._compute_stoch_completed()

        if is_buy:
            # 更新 trailing peak（用已完成 K 线的 high）
            if state["trail_peak"] is None or high > state["trail_peak"]:
                state["trail_peak"] = high
                self._flush_state(force=True)  # v1.7 峰值更新落盘

            # 标记是否触碰过 BB 上轨（high 接近上轨即算）
            if high >= bb_top - self.BB_EXTREME_TOLERANCE:
                state["touched_bb_extreme"] = True

            # ① 超买死叉止盈：曾触 BB 上轨 + Stoch K>80 死叉
            if state["touched_bb_extreme"] and stoch_vals is not None:
                k_curr, d_curr, k_prev, d_prev = stoch_vals
                if k_curr < d_curr and k_prev >= d_prev and k_curr > self.STOCH_EXIT_OVERBOUGHT:
                    logger.info(f"[{self.name}] 超买死叉止盈 LONG: StochK={k_curr:.1f} 死叉 "
                                f"K>{self.STOCH_EXIT_OVERBOUGHT} 曾触BB上轨={bb_top:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "stoch_cross_tp", "side": "LONG",
                        "k": round(k_curr, 2), "d": round(d_curr, 2),
                        "partial": bool(state.get("partial_done"))}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True

            # ② 趋势反转止盈：close < BBI + BBI 斜率向下，连续 N 根
            if close < bbi and bbi_dir == "down":
                state["exit_count"] += 1
            else:
                state["exit_count"] = 0

            if state["exit_count"] >= self.EXIT_CONFIRM_BARS:
                logger.info(f"[{self.name}] 趋势反转 LONG: close={close:.2f} < BBI={bbi:.2f} "
                            f"BBI斜率={bbi_dir} 连续{state['exit_count']}根")
                self._last_exit_detail = {
                    "exit_type": "trend_reversal", "side": "LONG",
                    "close": round(close, 2), "bbi": round(bbi, 2),
                    "bars": state["exit_count"],
                    "partial": bool(state.get("partial_done"))}
                self._flush_state(force=True)  # v1.7 出场前落盘
                return True

            # ③ BB 硬止损（已完成 K 线收盘低于下轨）
            if close < bb_bot:
                logger.info(f"[{self.name}] BB硬止损 LONG: close={close:.2f} < BB下轨={bb_bot:.2f}")
                self._last_exit_detail = {
                    "exit_type": "bb_hard_stop", "side": "LONG",
                    "close": round(close, 2), "bb": round(bb_bot, 2),
                    "partial": bool(state.get("partial_done"))}
                self._flush_state(force=True)  # v1.7 出场前落盘
                return True

            # ④ Trailing stop：从最高点回撤 4.0×ATR（M15 优化）
            if self.TRAIL_ATR > 0 and state["trail_peak"] is not None:
                trail_stop = state["trail_peak"] - self.TRAIL_ATR * atr_val
                if close < trail_stop:
                    logger.info(f"[{self.name}] Trailing LONG: close={close:.2f} < "
                                f"peak={state['trail_peak']:.2f} - {self.TRAIL_ATR}×ATR={trail_stop:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "trail_stop", "side": "LONG",
                        "close": round(close, 2), "peak": round(state["trail_peak"], 2),
                        "atr": round(atr_val, 2), "mult": self.TRAIL_ATR,
                        "partial": bool(state.get("partial_done"))}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True

        else:  # SHORT
            # 更新 trailing peak（用已完成 K 线的 low）
            if state["trail_peak"] is None or low < state["trail_peak"]:
                state["trail_peak"] = low
                self._flush_state(force=True)  # v1.7 峰值更新落盘

            # 标记是否触碰过 BB 下轨（low 接近下轨即算）
            if low <= bb_bot + self.BB_EXTREME_TOLERANCE:
                state["touched_bb_extreme"] = True

            # ① 超卖金叉止盈：曾触 BB 下轨 + Stoch K<20 金叉
            if state["touched_bb_extreme"] and stoch_vals is not None:
                k_curr, d_curr, k_prev, d_prev = stoch_vals
                if k_curr > d_curr and k_prev <= d_prev and k_curr < self.STOCH_EXIT_OVERSOLD:
                    logger.info(f"[{self.name}] 超卖金叉止盈 SHORT: StochK={k_curr:.1f} 金叉 "
                                f"K<{self.STOCH_EXIT_OVERSOLD} 曾触BB下轨={bb_bot:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "stoch_cross_tp", "side": "SHORT",
                        "k": round(k_curr, 2), "d": round(d_curr, 2),
                        "partial": bool(state.get("partial_done"))}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True

            # ② 趋势反转止盈：close > BBI + BBI 斜率向上，连续 N 根
            if close > bbi and bbi_dir == "up":
                state["exit_count"] += 1
            else:
                state["exit_count"] = 0

            if state["exit_count"] >= self.EXIT_CONFIRM_BARS:
                logger.info(f"[{self.name}] 趋势反转 SHORT: close={close:.2f} > BBI={bbi:.2f} "
                            f"BBI斜率={bbi_dir} 连续{state['exit_count']}根")
                self._last_exit_detail = {
                    "exit_type": "trend_reversal", "side": "SHORT",
                    "close": round(close, 2), "bbi": round(bbi, 2),
                    "bars": state["exit_count"],
                    "partial": bool(state.get("partial_done"))}
                self._flush_state(force=True)  # v1.7 出场前落盘
                return True

            # ③ BB 硬止损（已完成 K 线收盘高于上轨）
            if close > bb_top:
                logger.info(f"[{self.name}] BB硬止损 SHORT: close={close:.2f} > BB上轨={bb_top:.2f}")
                self._last_exit_detail = {
                    "exit_type": "bb_hard_stop", "side": "SHORT",
                    "close": round(close, 2), "bb": round(bb_top, 2),
                    "partial": bool(state.get("partial_done"))}
                self._flush_state(force=True)  # v1.7 出场前落盘
                return True

            # ④ Trailing stop：从最低点回撤 4.0×ATR（M15 优化）
            if self.TRAIL_ATR > 0 and state["trail_peak"] is not None:
                trail_stop = state["trail_peak"] + self.TRAIL_ATR * atr_val
                if close > trail_stop:
                    logger.info(f"[{self.name}] Trailing SHORT: close={close:.2f} > "
                                f"peak={state['trail_peak']:.2f} + {self.TRAIL_ATR}×ATR={trail_stop:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "trail_stop", "side": "SHORT",
                        "close": round(close, 2), "peak": round(state["trail_peak"], 2),
                        "atr": round(atr_val, 2), "mult": self.TRAIL_ATR,
                        "partial": bool(state.get("partial_done"))}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True

        return False
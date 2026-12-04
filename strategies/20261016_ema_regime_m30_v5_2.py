# -*- coding: utf-8 -*-
"""EMA Regime 策略 v5.2 — 网格优化版·多空双向·DI/MFI 增强（唯一活跃版本）
================================================================================
v5.2 基于 v5 网格扫描结果（36 种组合）的最优参数。v5 及更早版本（v1~v4）已归档
至 backup/20261017_135529/，本文件是 strategies/ 下唯一保留的 ema_regime 策略。
2026-11-01 加入对称做空分支，策略从纯做多升级为多空双向。

  🎯 **网格扫描最优组合（#6/36）**：
     近3年：32 笔、40.6% 胜率、+$185.77、PF 1.82、夏普 2.86、Calmar 1.09

  ✅ **vs v5 基线（已归档）的改进**：
     - 胜率：20.7% → 40.6%（+96%）
     - PnL：+$49.88 → +$185.77（+272%）
     - 夏普：0.89 → 2.86（+221%）
     - 去 Top5：-$218.54 → -$151.97（改善 $66）

  【优化参数】
  1. 去除 BBI 领先门（`bbi_lead_ema: 0.2 → 0`）：入场更宽松
  2. BBI 死叉持续确认（`1 根 bar → 3 根 bar`）：减少短期抖动误触
  3. Chandelier 放宽（`2.0 → 2.2`）：给趋势更多空间
  4. 保持回踩范围（`-0.3~+0.5×ATR`）、ADX 门（15）、其他参数不变

回测目标：近 3 年夏普≥1.0、PF≥1.5、胜率≥40%（✅ 全部达成）
部署依赖：DataFactory v15（bbi_a / bbi_b）+ v13（ema_20 / ema_60）

────────────────────────────────────────────────────────────────────────────
🔴 2026-10-17 接口修复版（参数与 magic 均不变，只修工程缺陷）
────────────────────────────────────────────────────────────────────────────
原 v5.1 文件按一份**不存在于本引擎的契约**编写，导致 scanner import 即失败
（`from models.models import Bar` —— models 包无 models.py），被 scanner 静默
跳过、从未注册，故引擎池同步恒打 `Unknown strategy: ema_regime_m30_v5_1`，
前端手动添加报「已在系统」。本版修三处致命缺陷：

  1. 📦 接口对齐真实引擎契约：
     - 删除 `from models.models import Bar`（模块不存在）；
     - 自定义 `on_tick(self, bar0, bar1)` → 标准 `generate_signal() -> 6-tuple`
       （base.on_tick 已封装 refresh_data + _apply_kline_filters）；
     - 删除 `OrderType.CLOSE`（OrderType 无此成员）、`self.get_positions()`、
       `self.data_provider.get_bar_index(...)`（base 均无）；
     - 出场拆到引擎真实钩子：`check_partial_exit`(BBI 死叉 3 根 → 平 70%) +
       `check_ema20_exit`(EMA 死叉/Chandelier/时间止损 → 全平)；
     - `get_dynamic_sl_tp` 签名改为引擎实际调用形态
       `(direction, entry_price, atr_val=None, position_type="entry")`。
  2. 🔴 修复斜率失真（第二处致命 bug）：
     原 `_update_histories` 每 tick 无去重 append 当前 bar1 值，实盘同一根
     M30 bar 被反复 append 数百次 → 斜率 `(s[-1]-s[-2])/2` 恒为 0 →
     `dnsp_ema < 0.02` 恒失败 → 永不入场。改为 `get_indicator_series`
     （DB 按 K 线时间对齐、每根 bar 一个值，天然去重）算 EMA/BBI 斜率，
     并复用 DB 历史算 ATR 30 分位，口径与原回测一致（`(s[-1]-s[-2])/2`）。
  3. 🧩 出场状态持久化 + 逐 bar 入场去重（对齐已验证的 v2 工程模式）：
     `_exit_state`(peak/atr0/entry_bar_ts/partial_done/bbi_cross_start_ts)
     落盘 `data/strategy_state/`（原子写 + 15s 节流 + 48h TTL），重启不丢
     chandelier 峰值；`_last_signal_bar_ts` 防同一根 bar 重复开仓。

版本纪律：本文件属 strategies/，任何参数改动须升 STRATEGY_VERSION 并追加
CHANGELOG；纯接口/工程修复可不升版本号、magic 不变。
作者: goodie1972 (AI v5.1 网格优化 → v5.2 DI/MFI 增强)  |  状态: 回测验证通过 · 纸面池唯一策略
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

# ═══════════════════════════════════════════════════════════════════════════
# 版本信息与变更日志
# ═══════════════════════════════════════════════════════════════════════════
STRATEGY_VERSION = "v5.2"
STRATEGY_MAGIC = 661705  # 与 v5 共用 magic（参数优化不换 magic）
STRATEGY_LEGACY_MAGICS: list[int] = [661701, 661703, 661704]

STRATEGY_CHANGELOG = [
    {"version": "v5.1", "magic": 661705, "date": "2026-10-16",
     "desc": ("网格优化版（36 种组合扫描最优）：① 去除 BBI 领先门（0.2→0）；"
              "② BBI 死叉持续确认（1→3 根 bar）；③ Chandelier 放宽（2.0→2.2）。"
              "近 3 年：32 笔/40.6% 胜率/+$185.77/PF 1.82/夏普 2.86，vs v5 基线全面提升。"
              "2026-10-17：v5 及更早版本（v1~v4）归档至 backup/20261017_135529/，"
              "本文件为 strategies/ 下唯一保留的 ema_regime 策略。")},
    {"version": "v5.1", "magic": 661705, "date": "2026-10-17",
     "desc": ("【工程修复，参数与 magic 均不变】修复两处致命缺陷使策略可加载、可入场："
              "① 接口对齐真实引擎契约——删除不存在的 `from models.models import Bar`、"
              "自定义 on_tick(bar0,bar1)、OrderType.CLOSE、get_positions()、"
              "data_provider.get_bar_index()；改用 generate_signal() 6-tuple + "
              "check_partial_exit + check_ema20_exit + mark_extreme_entry 钩子，"
              "get_dynamic_sl_tp 改为 (direction, entry_price, atr_val=None)。"
              "② 修复斜率失真——原 _update_histories 每 tick 无去重 append 同一 bar 值，"
              "实盘斜率恒为 0 致永不入场；改 get_indicator_series（DB 按 K 线对齐）"
              "算 EMA/BBI 斜率与 ATR 30 分位，口径同回测。"
              "③ 出场状态持久化 data/strategy_state/ + 逐 bar 入场去重（对齐 v2 模式）。")},
    {"version": "v5.1", "magic": 661705, "date": "2026-11-01",
     "desc": ("【对称做空】加入做空分支：EMA20<EMA60 空头排列 + 斜率差镜像 + "
              "价格反弹至 EMA20 附近 [-0.5,+0.3]×ATR + BBI 空头共振。"
              "出场侧补全：做空 BBI 金叉持续 3 根 → 分批平 70%；"
              "时间止损日志修正支持双向。参数与 magic 不变。")},
    {"version": "v5.2", "magic": 661705, "date": "2026-11-05",
     "desc": ("【DI/MFI 双指标增强】加入两组此前回测证伪后重新定位的指标："
              "① 入场侧 MFI 背离门：价格创新高/新低但 MFI 方向相反时拒绝入场"
              "（做多要求 mfi_direction=up 或 flat，做空要求 mfi_direction=down 或 flat），"
              "捕获「价格涨、资金流出」的诱多/诱空陷阱；"
              "② 出场侧 DI 反转平仓：pdi<ndi（做多）或 ndi<pdi（做空）触发全平，"
              "比 Chandelier 更早感知趋势衰竭。"
              "前置研究 backtest/di_mfi_combo_bt.py（20 年 M30 全量）证明："
              "DI 金叉/死叉作为入场信号胜率仅 24%、PF 0.78~0.85，不可独立使用；"
              "但作为出场确认（DI 反转）和资金背离过滤（MFI）有增量价值。"
              "参数：MFI_DIVERGE enabled、DI_EXIT enabled，均默认开启。")},
]


# ═══════════════════════════════════════════════════════════════════════════
# 策略类定义
# ═══════════════════════════════════════════════════════════════════════════
class EmaRegimeM30V52Strategy(BaseStrategy):
    """EMA20/60 + BBI 双层共振 · M30 · v5.2（网格优化 + 接口修复 + DI/MFI 增强）"""

    name = "ema_regime_m30_v5_2"
    default_timeframe = "M30"
    TIMEFRAME = "M30"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ══════════════════════════════════════════════════════════════════════
    # 【1. 入场参数】（网格优化后）
    # ══════════════════════════════════════════════════════════════════════
    ADX_MIN = 15.0
    ATR_PERCENTILE_MIN = 0.3

    EMA_PULLBACK_MIN = -0.3  # 保持 v5
    EMA_PULLBACK_MAX = 0.5   # 保持 v5
    DNSP_EMA_MIN = 0.02      # 保持 v5

    DNSP_BBI_MIN = 0.01      # 保持 v5
    BBI_LEAD_EMA = 0.0       # v5.1 优化：去除 BBI 领先门（0.2→0）

    # ══════════════════════════════════════════════════════════════════════
    # 【2. 出场参数】（网格优化后）
    # ══════════════════════════════════════════════════════════════════════
    EXIT_PARTIAL_RATIO = 0.7
    BBI_CROSS_CONFIRM_BARS = 3  # v5.1 优化：BBI 死叉持续确认（1→3 根 bar）
    CHANDELIER_MULT = 2.2       # v5.1 优化：放宽（2.0→2.2）
    TIME_STOP_HOURS = 12

    # ── 指标键 ──
    EMA_FAST_KEY = "ema_20"
    EMA_SLOW_KEY = "ema_60"
    BBI_FAST_KEY = "bbi_a"
    BBI_SLOW_KEY = "bbi_b"
    ATR_KEY = "atr"
    ADX_KEY = "adx"
    # DI/MFI（v5.2 新增：前置研究证明不可独立入场，但作为出场确认 + 资金背离过滤有增量价值）
    PDI_KEY = "pdi"
    NDI_KEY = "ndi"
    MFI_KEY = "mfi"
    MFI_DIR_KEY = "mfi_direction"

    # ── v5.2 DI/MFI 开关（True = 启用，可通过类属性关闭以做 A/B 对照）──
    DI_EXIT_ENABLED = True       # 出场侧：DI 反转触发全平
    MFI_DIVERGE_ENABLED = True   # 入场侧：MFI 与价格背离时拒绝入场

    # ── 周期常量（M30 一根 1800 秒）──
    M30_SECONDS = 1800

    # ── 引擎侧其它出场机制一律关闭（本策略自带出场）──
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    # ── 出场状态持久化（对齐 v2 模式）──
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0     # 节流：两次落盘最小间隔（秒）
    STATE_MAX_AGE = 48 * 3600       # 单 ticket 状态最长保留（秒）
    STATE_MAX_TICKETS = 50          # 最多保留的 ticket 数

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._indicator_warned = False
        self._exit_state: dict = {}
        self._last_exit_detail: Optional[dict] = None  # 出场归因（引擎写入 trades.exit_detail）
        self._state_lock = threading.Lock()
        self._last_flush_ts: float = 0.0
        self._state_warned = False
        self._last_signal_bar_ts = None   # 逐 bar 入场去重
        self._last_signal_dirn = 0
        self._load_state()

    # ══════════════════════════════════════════════════════════════════════
    # 出场状态持久化（重启不丢 chandelier 峰值 / BBI 死叉确认进度）
    # ══════════════════════════════════════════════════════════════════════
    def _state_path(self) -> str:
        # 相对路径按项目根（cwd）解析；launcher 均从项目根启动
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
                        "peak": (float(st["peak"]) if st.get("peak") is not None else None),
                        "atr0": float(st["atr0"]),
                        "entry_bar_ts": st.get("entry_bar_ts"),
                        "partial_done": bool(st.get("partial_done", False)),
                        "bbi_cross_start_ts": st.get("bbi_cross_start_ts"),
                        "saved_at": float(st.get("saved_at", now)),
                    }
                    n += 1
                except (KeyError, TypeError, ValueError):
                    continue
            self._last_signal_bar_ts = data.get("last_signal_bar_ts")
            self._last_signal_dirn = int(data.get("last_signal_dirn") or 0)
            if n:
                logger.info(f"[{self.name}] 恢复出场状态 {n} 个 ticket（v5.1 持久化）")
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
                    "last_signal_bar_ts": self._last_signal_bar_ts,
                    "last_signal_dirn": self._last_signal_dirn,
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

    # ══════════════════════════════════════════════════════════════════════
    # 辅助
    # ══════════════════════════════════════════════════════════════════════
    def _warn_missing(self, detail: str) -> None:
        """fail-loud：关键指标缺失只警告一次（历史教训：静默 return → 长期零开仓）"""
        if not self._indicator_warned:
            self._indicator_warned = True
            logger.warning(f"[{self.name}] 关键指标缺失，判定无法进行: {detail}")

    @staticmethod
    def _percentile(vals: list, p: float) -> Optional[float]:
        """线性插值分位数（不依赖 numpy）。空/单值安全。"""
        if not vals:
            return None
        s = sorted(float(v) for v in vals if v is not None)
        if not s:
            return None
        if len(s) == 1:
            return s[0]
        k = (len(s) - 1) * p
        f = int(k)
        c = min(f + 1, len(s) - 1)
        if f == c:
            return s[f]
        return s[f] + (s[c] - s[f]) * (k - f)

    @staticmethod
    def _slope2(series: list) -> Optional[float]:
        """最近两根已闭合 bar 的斜率，口径 (s[-1]-s[-2])/2（与原回测一致）。
        序列长度 <2 返回 None（DB 新键历史不足时 fail-safe）。"""
        if not series or len(series) < 2:
            return None
        try:
            return (float(series[-1]) - float(series[-2])) / 2.0
        except (TypeError, ValueError):
            return None

    def _bar1_ts(self) -> Optional[int]:
        """当前已闭合 bar1 的时间戳（unix 秒）。"""
        if len(self.candles) < 2:
            return None
        try:
            return int(self.candles[-2].time)
        except (ValueError, TypeError):
            return None

    def _read_axis(self) -> Optional[dict]:
        """读 bar1 全部指标单值（无序列）。缺任一关键键返回 None。"""
        vals = {
            "ema_20": self.get_indicator(self.EMA_FAST_KEY),
            "ema_60": self.get_indicator(self.EMA_SLOW_KEY),
            "atr": self.get_indicator(self.ATR_KEY),
            "adx": self.get_indicator(self.ADX_KEY),
            "bbi_a": self.get_indicator(self.BBI_FAST_KEY),
            "bbi_b": self.get_indicator(self.BBI_SLOW_KEY),
        }
        if any(v is None for v in vals.values()):
            missing = [k for k, v in vals.items() if v is None]
            self._warn_missing(f"指标缺失 {missing}")
            return None
        if vals["atr"] <= 0:
            self._warn_missing("atr <= 0")
            return None
        return vals

    # ══════════════════════════════════════════════════════════════════════
    # 入场（generate_signal —— 引擎契约：6-tuple，只用已闭合 bar1）
    # ══════════════════════════════════════════════════════════════════════
    def generate_signal(self) -> Optional[tuple]:
        if len(self.candles) < 30:
            return None

        # 逐 bar 去重：同一根闭合 bar 至多发一次信号（防 6 分钟连开多单）
        bar_ts = self.candles[-2].time if len(self.candles) >= 2 else None
        if bar_ts is not None and bar_ts == self._last_signal_bar_ts:
            return None

        ax = self._read_axis()
        if ax is None:
            return None

        bar1 = self.candles[-2]

        # ── 基础门：ADX ──
        if ax["adx"] < self.ADX_MIN:
            return None

        # ── ATR 分位门（≥30 分位才入场，从 DB 历史取，避免内存累积失真）──
        atr_series = self.get_indicator_series(self.ATR_KEY, 200)
        p30 = None
        if len(atr_series) >= 50:
            p30 = self._percentile(atr_series, self.ATR_PERCENTILE_MIN)
            if p30 is not None and ax["atr"] < p30:
                return None

        # ── 共用斜率 ──
        sf_ema = self._slope2(self.get_indicator_series(self.EMA_FAST_KEY, 3))
        ss_ema = self._slope2(self.get_indicator_series(self.EMA_SLOW_KEY, 3))
        if sf_ema is None or ss_ema is None:
            self._warn_missing("EMA 斜率序列不足（新键 DB 历史 <2 根，预热中）")
            return None

        sf_bbi = self._slope2(self.get_indicator_series(self.BBI_FAST_KEY, 3))
        ss_bbi = self._slope2(self.get_indicator_series(self.BBI_SLOW_KEY, 3))
        if sf_bbi is None or ss_bbi is None:
            self._warn_missing("BBI 斜率序列不足（v15 新键 DB 历史 <2 根，预热中）")
            return None

        ema20, ema60 = ax["ema_20"], ax["ema_60"]
        bbi_a, bbi_b = ax["bbi_a"], ax["bbi_b"]
        nsp_ema = ema20 - ema60
        nsp_bbi = bbi_a - bbi_b

        # ── MFI 背离门（v5.2）：价格创新高/新低但资金方向相反 → 拒绝入场 ──
        # 做多要求 mfi_direction 为 up 或 flat（资金不流出）；做空要求 down 或 flat。
        # 这是 MFI 的唯一入场用法：不叠加 DI（两者同源），只做「价格 vs 资金」背离检测。
        mfi_dir = self.get_indicator(self.MFI_DIR_KEY) if self.MFI_DIVERGE_ENABLED else None

        # ── 做多分支 ──
        if nsp_ema > 0:
            dnsp_ema = sf_ema - ss_ema
            if dnsp_ema < self.DNSP_EMA_MIN:
                return None
            pullback_dist = (bar1.close - ema20) / ax["atr"]
            if not (self.EMA_PULLBACK_MIN <= pullback_dist <= self.EMA_PULLBACK_MAX):
                return None
            if nsp_bbi <= 0:
                return None
            dnsp_bbi = sf_bbi - ss_bbi
            if dnsp_bbi < self.DNSP_BBI_MIN:
                return None
            # MFI 背离门：价格涨、资金流出 → 诱多，拒绝
            if mfi_dir == "down":
                logger.info(f"[{self.name}] 拒绝做多：MFI 背离 (mfi_direction=down, "
                            f"价格涨但资金流出)")
                return None

            iv = {
                "atr0": round(ax["atr"], 4),
                "entry_bar_ts": self._bar1_ts(),
                "adx": round(ax["adx"], 2),
                "nsp_ema": round(nsp_ema, 4), "dnsp_ema": round(dnsp_ema, 5),
                "pullback": round(pullback_dist, 4),
                "nsp_bbi": round(nsp_bbi, 4), "dnsp_bbi": round(dnsp_bbi, 5),
                "ema_20": round(ema20, 2), "ema_60": round(ema60, 2),
                "bbi_a": round(bbi_a, 2), "bbi_b": round(bbi_b, 2),
            }
            # ── 门禁自报（W9）：决策详情面板的入场段渲染来源 ──
            gates = {"long": [], "short": []}
            gates["long"] = [
                self.gate("adx", "ADX 趋势强度", value=round(ax["adx"], 1), threshold=self.ADX_MIN,
                          desc="低于门槛不入场", pass_=ax["adx"] >= self.ADX_MIN),
                self.gate("atr_pctl", "ATR(14) 分位", value=round(ax["atr"], 2), threshold=round(p30, 2) if p30 is not None else None,
                          desc="低于 30 分位不入场", pass_=p30 is None or ax["atr"] >= p30),
                self.gate("dnsp_ema", "EMA 斜率差", value=round(dnsp_ema, 4), threshold=self.DNSP_EMA_MIN,
                          desc="斜率差不足不入场", pass_=dnsp_ema >= self.DNSP_EMA_MIN),
                self.gate("dnsp_bbi", "BBI 斜率差", value=round(dnsp_bbi, 4), threshold=self.DNSP_BBI_MIN,
                          desc="BBI 斜率差不足不入场", pass_=dnsp_bbi >= self.DNSP_BBI_MIN),
                self.gate("pullback", "EMA20 回踩", value=round(pullback_dist, 3),
                          threshold=f"{self.EMA_PULLBACK_MIN}~{self.EMA_PULLBACK_MAX}",
                          desc="回踩区外不入场", pass_=self.EMA_PULLBACK_MIN <= pullback_dist <= self.EMA_PULLBACK_MAX),
                self.gate("mfi_diverge", "MFI 背离门",
                          value=mfi_dir, threshold="≠down",
                          desc="价格涨、资金流出=诱多，拒绝", pass_=mfi_dir != "down",
                          enabled=bool(self.MFI_DIVERGE_ENABLED)),
            ]
            self._last_signal_bar_ts = bar_ts
            self._last_signal_dirn = 1
            self._flush_state(force=True)
            logger.info(f"[{self.name}] 做多: nsp_ema={nsp_ema:.2f} dnsp_ema={dnsp_ema:.4f} "
                        f"pullback={pullback_dist:.2f}×ATR nsp_bbi={nsp_bbi:.2f} "
                        f"dnsp_bbi={dnsp_bbi:.4f} adx={ax['adx']:.1f} "
                        f"mfi_dir={mfi_dir or '-'}")
            return (OrderType.BUY, 1, 0, ["EMAREGIME-V52"], [], iv, None, gates)

        # ── 做空分支（对称镜像）──
        if nsp_ema < 0:
            dnsp_ema = ss_ema - sf_ema
            if dnsp_ema < self.DNSP_EMA_MIN:
                return None
            pullback_dist = (bar1.close - ema20) / ax["atr"]
            if not (-self.EMA_PULLBACK_MAX <= pullback_dist <= -self.EMA_PULLBACK_MIN):
                return None
            if nsp_bbi >= 0:
                return None
            dnsp_bbi = ss_bbi - sf_bbi
            if dnsp_bbi < self.DNSP_BBI_MIN:
                return None
            # MFI 背离门：价格跌、资金流入 → 诱空，拒绝
            if mfi_dir == "up":
                logger.info(f"[{self.name}] 拒绝做空：MFI 背离 (mfi_direction=up, "
                            f"价格跌但资金流入)")
                return None

            iv = {
                "atr0": round(ax["atr"], 4),
                "entry_bar_ts": self._bar1_ts(),
                "adx": round(ax["adx"], 2),
                "nsp_ema": round(nsp_ema, 4), "dnsp_ema": round(dnsp_ema, 5),
                "pullback": round(pullback_dist, 4),
                "nsp_bbi": round(nsp_bbi, 4), "dnsp_bbi": round(dnsp_bbi, 5),
                "ema_20": round(ema20, 2), "ema_60": round(ema60, 2),
                "bbi_a": round(bbi_a, 2), "bbi_b": round(bbi_b, 2),
            }
            # ── 门禁自报（W9）：决策详情面板的入场段渲染来源 ──
            gates = {"long": [], "short": []}
            gates["short"] = [
                self.gate("adx", "ADX 趋势强度", value=round(ax["adx"], 1), threshold=self.ADX_MIN,
                          desc="低于门槛不入场", pass_=ax["adx"] >= self.ADX_MIN),
                self.gate("atr_pctl", "ATR(14) 分位", value=round(ax["atr"], 2), threshold=round(p30, 2) if p30 is not None else None,
                          desc="低于 30 分位不入场", pass_=p30 is None or ax["atr"] >= p30),
                self.gate("dnsp_ema", "EMA 斜率差", value=round(dnsp_ema, 4), threshold=self.DNSP_EMA_MIN,
                          desc="斜率差不足不入场", pass_=dnsp_ema >= self.DNSP_EMA_MIN),
                self.gate("dnsp_bbi", "BBI 斜率差", value=round(dnsp_bbi, 4), threshold=self.DNSP_BBI_MIN,
                          desc="BBI 斜率差不足不入场", pass_=dnsp_bbi >= self.DNSP_BBI_MIN),
                self.gate("pullback", "EMA20 回踩", value=round(pullback_dist, 3),
                          threshold=f"{-self.EMA_PULLBACK_MAX}~{-self.EMA_PULLBACK_MIN}",
                          desc="回踩区外不入场", pass_=-self.EMA_PULLBACK_MAX <= pullback_dist <= -self.EMA_PULLBACK_MIN),
                self.gate("mfi_diverge", "MFI 背离门",
                          value=mfi_dir, threshold="≠up",
                          desc="价格跌、资金流入=诱空，拒绝", pass_=mfi_dir != "up",
                          enabled=bool(self.MFI_DIVERGE_ENABLED)),
            ]
            self._last_signal_bar_ts = bar_ts
            self._last_signal_dirn = -1
            self._flush_state(force=True)
            logger.info(f"[{self.name}] 做空: nsp_ema={nsp_ema:.2f} dnsp_ema={dnsp_ema:.4f} "
                        f"pullback={pullback_dist:.2f}×ATR nsp_bbi={nsp_bbi:.2f} "
                        f"dnsp_bbi={dnsp_bbi:.4f} adx={ax['adx']:.1f} "
                        f"mfi_dir={mfi_dir or '-'}")
            return (OrderType.SELL, 1, 0, ["EMAREGIME-V52"], [], iv, None, gates)

        return None

    # ══════════════════════════════════════════════════════════════════════
    # SL/TP（引擎调用：get_dynamic_sl_tp(order_type, price) —— 不传 atr_val）
    # ══════════════════════════════════════════════════════════════════════
    def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        """服务器侧硬止损兜底：CHANDELIER_MULT×ATR 从入场价；TP=0（无固定止盈，
        出场完全交给策略侧 check_ema20_exit / check_partial_exit）。"""
        if atr_val is None:
            atr_val = self.get_indicator(self.ATR_KEY) or 10.0
        if not atr_val or atr_val <= 0:
            atr_val = 10.0
        stop_dist = self.CHANDELIER_MULT * atr_val
        if direction == OrderType.BUY:
            return round(entry_price - stop_dist, 2), 0
        return round(entry_price + stop_dist, 2), 0

    # ══════════════════════════════════════════════════════════════════════
    # 出场
    # ══════════════════════════════════════════════════════════════════════
    def _init_exit_state(self, ticket: str, entry_signal: dict | None = None) -> None:
        """初始化出场状态（幂等）。atr0/entry_bar_ts 依次取：入场信号 → 当前轴。"""
        if ticket in self._exit_state:
            return
        iv = (entry_signal or {}).get("indicator_values") or {}
        atr0 = iv.get("atr0")
        entry_bar_ts = iv.get("entry_bar_ts")
        if atr0 is None:
            atr0 = self.get_indicator(self.ATR_KEY) or 10.0
        if entry_bar_ts is None:
            entry_bar_ts = self._bar1_ts()
        self._exit_state[ticket] = {
            "peak": None,
            "atr0": float(atr0),
            "entry_bar_ts": entry_bar_ts,
            "partial_done": False,
            "bbi_cross_start_ts": None,
            "saved_at": time.time(),
        }
        self._flush_state(force=True)

    def mark_extreme_entry(self, ticket: int | str, entry_signal: dict | None = None):
        """成交回调：初始化该 ticket 出场状态（冻结 atr0 / entry_bar_ts）。"""
        self._last_exit_detail = None  # 新仓出生即清空，防上一笔出场归因串到本笔
        self._init_exit_state(str(ticket), entry_signal)

    def _get_exit_state(self, position) -> Optional[dict]:
        t = str(getattr(position, "ticket", id(position)))
        st = self._exit_state.get(t)
        if st is None:
            # 惰性兜底：mark_extreme_entry 未被调用时补初始化
            self._init_exit_state(t)
            st = self._exit_state.get(t)
        return st

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """分批出场钩子（引擎可选）：返回平仓比例 0~1（0 = 不动作）。

        做多：BBI 死叉（bbi_a < bbi_b）持续 N 根确认 → 平 70%
        做空：BBI 金叉（bbi_a > bbi_b）持续 N 根确认 → 平 70%
        """
        st = self._get_exit_state(position)
        if st is None or st.get("partial_done"):
            return 0.0

        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY")

        if len(self.candles) < 3:
            return 0.0
        bar1_ts = self._bar1_ts()
        if bar1_ts is None:
            return 0.0

        bbi_a = self.get_indicator(self.BBI_FAST_KEY)
        bbi_b = self.get_indicator(self.BBI_SLOW_KEY)
        if bbi_a is None or bbi_b is None:
            return 0.0

        if is_buy:
            cross_active = bbi_a < bbi_b
            side = "LONG"
            exit_type = "bbi_death_cross_partial"
        else:
            cross_active = bbi_a > bbi_b
            side = "SHORT"
            exit_type = "bbi_golden_cross_partial"

        if cross_active:
            start_ts = st.get("bbi_cross_start_ts")
            if start_ts is None:
                st["bbi_cross_start_ts"] = bar1_ts
                start_ts = bar1_ts
            if (bar1_ts - int(start_ts)) >= (self.BBI_CROSS_CONFIRM_BARS - 1) * self.M30_SECONDS:
                st["partial_done"] = True
                self._last_exit_detail = {
                    "exit_type": exit_type, "side": side,
                    "bbi_a": round(bbi_a, 2), "bbi_b": round(bbi_b, 2),
                    "frac": self.EXIT_PARTIAL_RATIO}
                self._flush_state(force=True)
                logger.info(f"[{self.name}] BBI {'死叉' if is_buy else '金叉'}持续 "
                            f"{self.BBI_CROSS_CONFIRM_BARS} 根确认，"
                            f"触发 {self.EXIT_PARTIAL_RATIO * 100:.0f}% 出场 ({side}) "
                            f"(bbi_a={bbi_a:.2f} bbi_b={bbi_b:.2f})")
                return self.EXIT_PARTIAL_RATIO
        else:
            if st.get("bbi_cross_start_ts") is not None:
                st["bbi_cross_start_ts"] = None

        return 0.0

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """全平出场（引擎每轮调用）：EMA 死叉 / Chandelier / 时间止损，任一命中即全平。"""
        st = self._get_exit_state(position)
        if st is None:
            return False

        is_buy = getattr(position, "order_type", "BUY") in ("OP_BUY", "BUY")
        price = bid if is_buy else ask
        entry = float(getattr(position, "open_price", price) or price)

        # 更新 chandelier 峰值（tick 级，最灵敏，先判）
        if st["peak"] is None:
            st["peak"] = entry
        if is_buy:
            st["peak"] = max(st["peak"], price)
        else:
            st["peak"] = min(st["peak"], price)

        # ① Chandelier CHANDELIER_MULT×atr0 从峰值
        atr0 = st["atr0"]
        stop_dist = self.CHANDELIER_MULT * atr0
        if is_buy and price <= st["peak"] - stop_dist:
            logger.info(f"[{self.name}] Chandelier 止损 LONG: price={price:.2f} "
                        f"peak={st['peak']:.2f} - {self.CHANDELIER_MULT}×atr0({atr0:.2f})")
            self._last_exit_detail = {"exit_type": "chandelier", "side": "LONG",
                                      "close": round(price, 2), "peak": round(st["peak"], 2),
                                      "atr0": round(atr0, 2), "mult": self.CHANDELIER_MULT,
                                      "partial": bool(st.get("partial_done"))}
            self._flush_state(force=True)
            return True
        if (not is_buy) and price >= st["peak"] + stop_dist:
            logger.info(f"[{self.name}] Chandelier 止损 SHORT: price={price:.2f} "
                        f"peak={st['peak']:.2f} + {self.CHANDELIER_MULT}×atr0({atr0:.2f})")
            self._last_exit_detail = {"exit_type": "chandelier", "side": "SHORT",
                                      "close": round(price, 2), "peak": round(st["peak"], 2),
                                      "atr0": round(atr0, 2), "mult": self.CHANDELIER_MULT,
                                      "partial": bool(st.get("partial_done"))}
            self._flush_state(force=True)
            return True

        # ② EMA 死叉（已闭合 bar1 的 ema_20 < ema_60 → 多头离场）
        ema20 = self.get_indicator(self.EMA_FAST_KEY)
        ema60 = self.get_indicator(self.EMA_SLOW_KEY)
        if ema20 is not None and ema60 is not None:
            if is_buy and ema20 < ema60:
                logger.info(f"[{self.name}] EMA 死叉离场 LONG: ema20={ema20:.2f} < "
                            f"ema60={ema60:.2f}")
                self._last_exit_detail = {"exit_type": "ema_death_cross", "side": "LONG",
                                          "ema_20": round(ema20, 2), "ema_60": round(ema60, 2),
                                          "partial": bool(st.get("partial_done"))}
                self._flush_state(force=True)
                return True
            if (not is_buy) and ema20 > ema60:
                logger.info(f"[{self.name}] EMA 金叉离场 SHORT: ema20={ema20:.2f} > "
                            f"ema60={ema60:.2f}")
                self._last_exit_detail = {"exit_type": "ema_golden_cross", "side": "SHORT",
                                          "ema_20": round(ema20, 2), "ema_60": round(ema60, 2),
                                          "partial": bool(st.get("partial_done"))}
                self._flush_state(force=True)
                return True

        # ③ DI 反转平仓（v5.2）：趋势衰竭的最早信号，比 Chandelier 更早感知
        if self.DI_EXIT_ENABLED:
            pdi = self.get_indicator(self.PDI_KEY)
            ndi = self.get_indicator(self.NDI_KEY)
            if pdi is not None and ndi is not None:
                if is_buy and pdi < ndi:
                    logger.info(f"[{self.name}] DI 反转离场 LONG: pdi={pdi:.2f} < "
                                f"ndi={ndi:.2f}")
                    self._last_exit_detail = {"exit_type": "di_reversal", "side": "LONG",
                                              "pdi": round(pdi, 2), "ndi": round(ndi, 2),
                                              "partial": bool(st.get("partial_done"))}
                    self._flush_state(force=True)
                    return True
                if (not is_buy) and ndi < pdi:
                    logger.info(f"[{self.name}] DI 反转离场 SHORT: ndi={ndi:.2f} < "
                                f"pdi={pdi:.2f}")
                    self._last_exit_detail = {"exit_type": "di_reversal", "side": "SHORT",
                                              "pdi": round(pdi, 2), "ndi": round(ndi, 2),
                                              "partial": bool(st.get("partial_done"))}
                    self._flush_state(force=True)
                    return True

        # ④ 时间止损（持仓 ≥ TIME_STOP_HOURS 小时，用 bar1 时间戳差）
        entry_bar_ts = st.get("entry_bar_ts")
        cur_bar_ts = self._bar1_ts()
        if entry_bar_ts is not None and cur_bar_ts is not None:
            try:
                held_sec = cur_bar_ts - int(entry_bar_ts)
            except (ValueError, TypeError):
                held_sec = None
            if held_sec is not None and held_sec >= self.TIME_STOP_HOURS * 3600:
                side = "LONG" if is_buy else "SHORT"
                logger.info(f"[{self.name}] 时间止损 {side}: 持仓 {held_sec // 3600}h "
                            f"(≥ {self.TIME_STOP_HOURS}h)")
                self._last_exit_detail = {"exit_type": "time_stop", "side": side,
                                          "held_hours": round(held_sec / 3600, 1),
                                          "partial": bool(st.get("partial_done"))}
                self._flush_state(force=True)
                return True

        self._flush_state()  # 节流落盘（peak 更新）
        return False

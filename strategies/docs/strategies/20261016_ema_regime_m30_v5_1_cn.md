# EMA Regime 双层共振顺势策略 · v5.1

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | ema_regime_m30_v5_1 |
| 版本 | v5.1 |
| Magic | 661705（与 v5 共用） |
| 接管 Legacy Magics | 661701, 661703, 661704 |
| 周期 | M30 |
| 方向 | 仅多头（Long-only） |
| 最大持仓 | 见 runtime_config.json |
| 文件 | `strategies/20261016_ema_regime_m30_v5_1.py` |
| 状态持久化 | `data/strategy_state/ema_regime_m30_v5_1_exit_state.json` |
| 回测脚本 | `backtest/ema_regime_v5_grid.py`、`backtest/ema_regime_v5_1_dual_period.py`、`backtest/ema_regime_v5_1_yearly.py` |

## 策略定位

EMA Regime 是 **EMA20/60 + BBI 双层共振的多头趋势跟踪策略**。核心思想：均线层（EMA20>EMA60 且快线斜率差拉开）与震荡能量层（BBI 双线同向发散）同时确认"上升趋势正在加速"，再叠加 ADX 趋势门 + ATR 30 分位波动门 + 回踩定位，只在趋势回踩位入场。出场采用三段结构：BBI 死叉分批、EMA 死叉全平、Chandelier 峰值跟踪与时间止损兜底。

v5.1 是 v5 网格扫描（36 种组合）的**最优组合 #6**，也是 `strategies/` 下唯一保留的 ema_regime 版本（v1~v4 已归档至 `backup/20261017_135529/`）。

近 3 年验证结果（vs v5 基线）：

| 指标 | v5 | v5.1 | 变化 |
|------|-----|------|------|
| 笔数 | — | 32 | — |
| 胜率 | 20.7% | **40.6%** | +96% |
| 净 PnL | +$49.88 | **+$185.77** | +272% |
| 夏普 | 0.89 | **2.86** | +221% |
| PF | — | 1.82 | — |
| Calmar | — | 1.09 | — |
| 去 Top5 PnL | -$218.54 | -$151.97 | 改善 $66 |

回测目标（近 3 年夏普≥1.0、PF≥1.5、胜率≥40%）**全部达成**。

## 入场逻辑

全部条件基于已闭合 bar1（`candles[-2]`），禁止用 forming bar0：

1. **ADX 门**：ADX ≥ 15（趋势市判定）。
2. **ATR 波动门**：当前 ATR ≥ 近 200 根历史 ATR 的 30 分位（样本 ≥50 才启用，线性插值分位数）。低波动环境不入场。
3. **L1 均线层（EMA20/60）**：
   - 方向：`ema_20 > ema_60`（只顺势做多）；
   - 斜率差：`dnsp_ema = slope(ema_20) − slope(ema_60) ≥ 0.02`，斜率口径 `(s[-1]−s[-2])/2`（与回测一致，基于 `get_indicator_series` 的 DB 对齐序列，每根 bar 一个值天然去重）；
   - 回踩定位：`(close − ema_20) / ATR ∈ [−0.3, +0.5]`，只在回踩均线附近上车，不追高。
4. **L2 震荡能量层（BBI 双线）**：
   - 方向：`bbi_a > bbi_b`；
   - 斜率差：`dnsp_bbi = slope(bbi_a) − slope(bbi_b) ≥ 0.01`；
   - v5.1 已**去除 BBI 领先门**（`BBI_LEAD_EMA: 0.2 → 0`），入场更宽松。
5. **逐 bar 去重**：同一根闭合 bar1 至多发一次信号（`_last_signal_bar_ts` 守卫，且立即落盘防重启重复入场）。

## 出场逻辑

| 出场方式 | 触发条件 | 动作 | 优先级 |
|---------|---------|------|--------|
| 硬止损(SL) | 服务器侧 2.2×ATR（从入场价） | 全平兜底 | 1（最高） |
| BBI 死叉分批 | `bbi_a < bbi_b` 持续 3 根闭合 bar 确认 | 平 70%（每 ticket 仅一次） | 2 |
| EMA 死叉 | 闭合 bar1 上 `ema_20 < ema_60` | 全平 | 3 |
| Chandelier | `price ≤ peak − 2.2×atr0`（tick 级峰值） | 全平 | 3 |
| 时间止损 | 持仓 ≥ 12 小时（bar1 时间戳差） | 全平 | 3 |

引擎侧其它出场机制（`breakeven` / `profit_drawdown` / `trailing_stop`）全部关闭，出场完全由策略自有钩子接管（`check_partial_exit` + `check_ema20_exit`），无固定 TP（`get_dynamic_sl_tp` 返回 TP=0）。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| ADX_MIN | 15.0 | 趋势门槛（保持 v5） |
| ATR_PERCENTILE_MIN | 0.3 | ATR 分位门下限 |
| EMA_PULLBACK_MIN / MAX | −0.3 / +0.5 | 回踩范围（×ATR，保持 v5） |
| DNSP_EMA_MIN | 0.02 | EMA 斜率差门槛（保持 v5） |
| DNSP_BBI_MIN | 0.01 | BBI 斜率差门槛（保持 v5） |
| BBI_LEAD_EMA | 0.0 | **v5.1：去除** BBI 领先门（原 0.2） |
| EXIT_PARTIAL_RATIO | 0.7 | BBI 死叉分批出场比例 |
| BBI_CROSS_CONFIRM_BARS | 3 | **v5.1：** 死叉持续确认（原 1 根） |
| CHANDELIER_MULT | 2.2 | **v5.1：** 放宽（原 2.0），给趋势更多空间 |
| TIME_STOP_HOURS | 12 | 时间止损小时数 |

## v5.1 优化要点（网格扫描 #6/36）

1. **去除 BBI 领先门**（0.2→0）：入场更宽松，笔数与胜率显著提升。
2. **BBI 死叉持续确认**（1→3 根 bar）：减少短期抖动误触发分批出场。
3. **Chandelier 放宽**（2.0→2.2）：让利润奔跑，降低被波动洗出的概率。
4. 回踩范围、ADX 门及其余参数保持不变。

## 2026-10-17 工程修复（参数与 magic 不变）

原 v5.1 按一份不存在于本引擎的契约编写，scanner import 即失败被静默跳过。本次修复三处致命缺陷：

1. **接口对齐引擎契约**：删除 `from models.models import Bar`、自定义 `on_tick(bar0,bar1)`、`OrderType.CLOSE`、`get_positions()`、`data_provider.get_bar_index()`；改用标准 `generate_signal()` 6-tuple + `check_partial_exit` / `check_ema20_exit` / `mark_extreme_entry` 钩子；`get_dynamic_sl_tp` 对齐引擎实际签名。
2. **修复斜率失真**：原 `_update_histories` 每 tick 无去重 append，实盘同一根 M30 bar 被重复累积数百次 → 斜率恒为 0 → 永不入场。改用 `get_indicator_series`（DB 按 K 线时间对齐）计算 EMA/BBI 斜率与 ATR 30 分位，口径与原回测一致。
3. **出场状态持久化**：`_exit_state`（peak/atr0/entry_bar_ts/partial_done/bbi_cross_start_ts）落盘 `data/strategy_state/`（原子写 + 15s 节流 + 48h TTL + 最多 50 ticket），重启不丢 Chandelier 峰值与死叉确认进度。

## 部署说明

### 前置条件

- DataFactory v15+（提供 `bbi_a` / `bbi_b` 键）
- DataFactory v13+（提供 `ema_20` / `ema_60` 键）
- `atr`、`adx` 由 EA F043 直供或 TA-Lib 回退，常态可用
- 新键 DB 历史不足 2 根时斜率返回 None，策略处于预热等待（fail-safe，不误入场）

### 引擎契约

- `generate_signal()` 返回 6-tuple（`OrderType.BUY, score_long, score_short, factors_long, factors_short, indicator_values`），仅做多
- 信号基于 bar1（`candles[-2]`，已闭合）
- 出场走 `check_partial_exit`（BBI 死叉 70% 分批）+ `check_ema20_exit`（全平三条件）
- 硬止损由 `get_dynamic_sl_tp` 挂服务器侧 2.2×ATR，TP=0
- 关键指标缺失时 fail-loud：仅警告一次，不静默瘫痪

### runtime_config.json 池条目

```json
{
  "ema_regime_m30_v5_1": {
    "file": "20261016_ema_regime_m30_v5_1",
    "class": "EmaRegimeM30V51Strategy",
    "timeframe": "M30",
    "magic": 661705,
    "enabled": true
  }
}
```

## 风险提示

- 近 3 年仅 32 笔，样本量小，统计指标（夏普 2.86）存在过拟合风险；去 Top5 后 PnL 仍为负（−$151.97），**盈利高度依赖少数大趋势行情**。
- 仅做多：单边下跌年份零贡献，需与空头/均值回归策略（如 fish_eaten）互补持仓。
- ATR 30 分位门在极低波动的趋势初段可能错过入场（与 ADX 门叠加后入场条件较严）。
- 12h 时间止损在周末流动性差时段可能恰逢低点离场。
- 版本纪律：任何参数改动须升 `STRATEGY_VERSION` 并追加 CHANGELOG；纯工程修复保持 v5.1 与 magic 不变。

<!-- MANUAL-CONTENT-BELOW -->

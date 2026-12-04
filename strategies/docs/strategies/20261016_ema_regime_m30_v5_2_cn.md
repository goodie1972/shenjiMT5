---
name: ema_regime_m30_v5_2
magic: 661705
type: 趋势
display: EMA Regime M30 v5.2 — EMA/BBI 双层共振（多空双向）
desc: M30 顺势。EMA20/60 + BBI 双层共振判方向与斜率，ADX≥15 与 ATR 30 分位双门、EMA20 回踩定位入场；v5.2 增 MFI 背离门与 DI 反转出场，出场含 BBI 交叉分批 70%、Chandelier 2.2×ATR 与 12h 时间止损
desc_en: M30 trend following. EMA20/60 and BBI dual-layer resonance with ADX≥15, ATR 30th-percentile gate and EMA20 pullback entry; v5.2 adds an MFI divergence gate and DI-reversal exit, plus BBI-cross 70% partial, 2.2xATR Chandelier and 12h time stop
display_en: EMA Regime M30 v5.2 — EMA/BBI Dual-Layer Resonance (Long & Short)
---

# EMA Regime · M30 · v5.2

> 本文对应当前在线版本 `strategies/20261016_ema_regime_m30_v5_2.py`（STRATEGY_VERSION=v5.2，magic 661705），
> 是 `strategies/` 下唯一保留的 ema_regime 版本。v5.1 说明文档描述的是仅多头的旧版本，不适用于本文件。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | ema_regime_m30_v5_2 |
| 版本 | v5.2 |
| Magic | 661705（legacy 661701 / 661703 / 661704） |
| 周期 | M30 |
| 方向 | 多空双向（v5.1 于 2026-11-01 加对称做空） |
| 最大持仓 | 1（见 runtime_config.json） |
| 文件 | `strategies/20261016_ema_regime_m30_v5_2.py` |
| 状态持久化 | `data/strategy_state/ema_regime_m30_v5_2_exit_state.json` |
| 回测脚本 | `backtest/ema_regime_v5_grid.py`、`backtest/di_mfi_combo_bt.py` |
| 状态 | 在线运行（纸面池） |

## 策略定位

均线层（EMA20 > EMA60 且快线斜率差拉开）与震荡能量层（BBI 双线同向发散）**同时确认趋势正在加速**，再叠加 ADX 趋势门 + ATR 30 分位波动门 + 回踩定位，只在趋势回踩位入场，不追高。出场为多段结构：BBI 交叉分批、EMA 交叉全平、DI 反转全平、Chandelier 峰值跟踪、时间止损兜底。

v5.1 是 36 组网格扫描的最优组合 #6；v5.2（2026-11-05）加入 MFI 背离门与 DI 反转出场。前置研究 `backtest/di_mfi_combo_bt.py`（20 年 M30 全量）证明 DI 金叉/死叉**作为入场信号**胜率仅 24%、PF 0.78~0.85，不可独立使用；但作为出场确认（DI 反转）和资金背离过滤（MFI）有增量价值。

## 入场逻辑

### BUY（做多）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 门 | `ADX ≥ 15` |
| ② | ATR 波动门 | 当前 ATR ≥ 近 200 根 ATR 的 30 分位（样本 ≥50 才启用，线性插值） |
| ③ | EMA 方向 | `ema_20 > ema_60` |
| ④ | EMA 斜率差 | `dnsp_ema = slope(ema_20) − slope(ema_60) ≥ 0.02`，口径 `(s[-1]−s[-2])/2` |
| ⑤ | 回踩定位 | `(close − ema_20)/ATR ∈ [−0.3, +0.5]` |
| ⑥ | BBI 共振 | `bbi_a > bbi_b` 且 `dnsp_bbi ≥ 0.01` |
| ⑦ | MFI 背离门（v5.2） | `mfi_direction` 不得为 `down`（价格涨、资金流出视为诱多） |
| ⑧ | 逐 bar 去重 | 同一根闭合 bar1 至多发一次信号，且立即落盘防重启重复入场 |

### SELL（做空）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 门 | `ADX ≥ 15` |
| ② | ATR 波动门 | 同多头 |
| ③ | EMA 方向 | `ema_20 < ema_60` |
| ④ | EMA 斜率差 | 镜像 `dnsp_ema = slope(ema_60) − slope(ema_20) ≥ 0.02` |
| ⑤ | 回踩定位 | 镜像区间 `[−0.5, +0.3]×ATR` |
| ⑥ | BBI 共振 | `bbi_a < bbi_b` 且镜像斜率差 `≥ 0.01` |
| ⑦ | MFI 背离门（v5.2） | `mfi_direction` 不得为 `up`（价格跌、资金流入视为诱空） |
| ⑧ | 逐 bar 去重 | 同多头 |

全部指标经 `get_indicator()` / `get_indicator_series()` 读取（DB 按 K 线时间对齐，每根 bar 一个值天然去重），历史序列用于斜率与 ATR 分位，禁止每 tick 在内存 append 同一根 bar。`generate_signal` 返回 8 元组，第 8 项自报 6 条带数值门禁（adx / atr_pctl / dnsp_ema / dnsp_bbi / pullback / mfi_diverge）。

## 出场逻辑

| 优先级 | 出场方式 | 触发条件 | 动作 |
|---|---|---|---|
| 1 | 服务器硬止损 | `2.2×ATR` 从入场价，TP=0 | 全平兜底 |
| 2 | BBI 交叉分批 | 做多 `bbi_a < bbi_b` / 做空 `bbi_a > bbi_b` 持续 3 根闭合 bar | 平 70%（每票一次） |
| 3 | EMA 交叉 | 做多 `ema_20 < ema_60` / 做空 `ema_20 > ema_60` | 全平 |
| 4 | DI 反转（v5.2） | 做多 `pdi < ndi` / 做空 `ndi < pdi` | 全平，比 Chandelier 更早感知趋势衰竭 |
| 5 | Chandelier | 做多 `price ≤ peak − 2.2×atr0` / 做空 `price ≥ peak + 2.2×atr0`（tick 级峰值） | 全平 |
| 6 | 时间止损 | 持仓 ≥ 12 小时（按 bar1 时间戳差） | 全平 |

引擎侧其它出场机制（`breakeven` / `profit_drawdown` / `trailing_stop`）全部关闭，出场完全由策略自有钩子 `check_partial_exit` + `check_ema20_exit` 接管，无固定 TP。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| ADX_MIN | 15.0 | 趋势门槛 |
| ATR_PERCENTILE_MIN | 0.3 | ATR 分位门下限（近 200 根） |
| EMA_PULLBACK_MIN / MAX | −0.3 / +0.5 | 做多回踩范围（×ATR），做空镜像 |
| DNSP_EMA_MIN | 0.02 | EMA 斜率差门槛 |
| DNSP_BBI_MIN | 0.01 | BBI 斜率差门槛 |
| BBI_LEAD_EMA | 0.0 | v5.1 去除 BBI 领先门（原 0.2） |
| EXIT_PARTIAL_RATIO | 0.7 | BBI 交叉分批比例 |
| BBI_CROSS_CONFIRM_BARS | 3 | 交叉持续确认根数（v5.1 由 1 改 3） |
| CHANDELIER_MULT | 2.2 | 峰值回吐倍数（v5.1 由 2.0 放宽）兼服务器硬止损 |
| TIME_STOP_HOURS | 12 | 时间止损小时数 |
| DI_EXIT_ENABLED | True | v5.2 DI 反转出场开关 |
| MFI_DIVERGE_ENABLED | True | v5.2 MFI 背离门开关 |

## 回测依据

v5.1 网格扫描最优组合 #6/36（近 3 年，源码 docstring 与旧版文档一致）：

| 指标 | v5 基线 | v5.1 | 变化 |
|------|--------:|-----:|-----:|
| 笔数 | — | 32 | — |
| 胜率 | 20.7% | 40.6% | +96% |
| 净 PnL | +$49.88 | +$185.77 | +272% |
| 夏普 | 0.89 | 2.86 | +221% |
| PF | — | 1.82 | — |
| Calmar | — | 1.09 | — |
| 去 Top5 PnL | −$218.54 | −$151.97 | 改善 $66 |

近 3 年目标（夏普 ≥1.0、PF ≥1.5、胜率 ≥40%）全部达成。v5.2 的 DI/MFI 增强来自 20 年 M30 全量研究，属结构性增量，**没有单独重新跑过多仓位并行前向回测**，故上线后仍按纸面观察处理。

## 部署与契约

- `generate_signal()` 返回 8 元组；信号基于已闭合 bar1，出场可用实时价（Chandelier 用 tick 级 peak）。
- 出场状态 `_exit_state`（peak / atr0 / entry_bar_ts / partial_done / bbi_cross_start_ts）原子写 + 15s 节流 + 48h TTL + 最多 50 票，重启不丢 Chandelier 峰值与交叉确认进度。
- 修复史：v5.1 曾因每 tick 无去重 append 同一 bar 导致斜率恒为 0、永不入场；改用 `get_indicator_series` 后口径与回测一致。
- 指标来源遵循 DataFactory v19：EA/DF 直供优先、TA-Lib 兜底，同一根 bar 冻结为一份权威快照。

## 已知限制

- 去 Top5 净利仍为负（−$151.97），利润对少数大趋势单有依赖。
- 依赖 `bbi_a/bbi_b`、`ema_20/ema_60` 等 DB 历史序列；新键预热不足 2 根时斜率序列会拒绝入场（日志有 `预热中` 提示）。
- v5.2 的 MFI 方向来自 DataFactory；若 EA 未提供该键，MFI 背离门等效放宽（不 fail-closed）。
- 回测基准仅覆盖 v5.1 多头版本；做空分支与 v5.2 增强尚无同等口径的前向验证。

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v5.2 | 2026-11-05 | 加入 MFI 背离入场门与 DI 反转出场（前置研究 `backtest/di_mfi_combo_bt.py`），参数与 magic 不变 |
| v5.1 | 2026-11-01 | 对称做空分支：EMA/BBI 镜像、回踩区间镜像、BBI 金叉分批 70%、时间止损双向支持 |
| v5.1 | 2026-10-17 | 工程修复：接口对齐真实引擎契约（6-tuple + 三钩子）、斜率改用 `get_indicator_series`、出场状态落盘 |
| v5.1 | 2026-10-16 | 网格 #6 最优：去 BBI 领先门、BBI 交叉确认 1→3 根、Chandelier 2.0→2.2 |
| v5 及更早 | 2026-10-17 归档 | v1~v4 移至 `backup/20261017_135529/` |

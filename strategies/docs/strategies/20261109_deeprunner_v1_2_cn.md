---
name: deeprunner
magic: 661903
type: 趋势
display: DeepRunner v1.2 — 趋势 + 量能确认顺势
desc: M30 顺势。EMA20/60 排列 + ADX≥20 + ADX 上升 + 量能突增确认，只在趋势确立瞬间进场；量能退潮 + BB 缩窄离场，3.5×ATR 宽 trailing
desc_en: M30 trend following. EMA20/60 alignment, ADX≥20 and rising, volume surge confirmation; entry at trend establishment, exit on volume fade plus BB contraction with a 3.5xATR wide trailing
display_en: DeepRunner v1.2 — Trend + Volume Momentum
category: 趋势
comfort_zone_cn: ADX≥20 且上升；EMA20/60 多头或空头排列；量能突增确认瞬间；3.5×ATR 宽 trailing
comfort_zone_en: ADX>=20 and rising; EMA20/60 aligned in trend direction; volume surge at entry; 3.5xATR wide trailing
---

# DeepRunner 趋势+量能顺势策略 · v1.2

> **状态：纸面前向验证（2026-10-30）**。v1.2（2026-11-09）仅补门禁自报，交易逻辑零改动。v1.1 只增加“ADX 上升”入场门与
> `PARTIAL_TRAIL_ATR=2.5`；其余入场、止损、trailing、magic 661903 均不变。
> 尚未达到实盘上线门槛。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | deeprunner |
| 版本 | v1.2 |
| Magic | 661903 |
| 周期 | M30 |
| 最大持仓 | 见 runtime_config.json |
| 文件 | `strategies/20261109_deeprunner_v1_2.py` |
| 状态持久化 | `data/strategy_state/deeprunner_exit_state.json` |
| 回测脚本 | `backtest/deeprunner_combo_bt.py` + `backtest/deeprunner_protection_bt.py` |

## 策略定位

DeepRunner 是从 deepreturn（BB 极端 + MFI 极端 → 反转）转型而来的**顺势策略**。核心思想：大趋势（EMA20/60 排列 + ADX≥20）+ 大量能（突增确认）→ 顺势进场；量能退潮且 BB 敞口缩窄 → 离场。本质是"趋势 + 动能确认顺势"。

这一转型的验证结果：
- deepreturn（反转）全样本 PnL = **-5224**（反转在黄金无效）
- deeprunner（顺势）全样本 PnL = **+1631**（顺势在黄金有效）

## 入场逻辑

1. **趋势判定**：bar1 的 EMA20 > EMA60（多头）或 EMA20 < EMA60（空头），且 ADX ≥ 20。
2. **趋势确立瞬间**：bar1 趋势方向 ≠ bar2 趋势方向（前一根不成立或方向不同），只在趋势刚成立时进场。通过 `get_indicator_series` 取 EMA20/EMA60/ADX 序列回读 bar2 值，无未来函数。
3. **ADX 上升（v1.1）**：bar1 ADX 必须严格高于 bar2 ADX；历史 ADX 不足时 FAIL-CLOSED。
4. **量能确认（突增模式 C）**：bar1 的 volume > 前 3 根 bar 的 volume 均值 × 1.5。无量趋势不可信。
5. **逐 bar 去重**：同一根闭合 bar1 至多发一次信号（`_last_signal_bar_ts` 守卫）。

## 出场逻辑

| 出场方式 | 触发条件 | 优先级 |
|---------|---------|--------|
| 硬止损(SL) | 服务器 2.0×ATR 兜底 | 1（最高） |
| ATR trailing | chandelier：peak - close > 3.5×ATR（多）/ close - trough > 3.5×ATR（空） | 2 |
| 最大持仓 | 持仓满 96 根 M30（48h） | 3 |
| 量能+BB 出场 | VOLR < 0.7 且 BB 敞口缩窄（双满足） | 4 |

引擎保护层同时逐 tick 执行：分批止盈 2.0×ATR / 50%、保本 1.0×ATR；
**v1.1 分批后余仓 trail = 2.5×ATR**（策略类常量 `PARTIAL_TRAIL_ATR` 覆盖全局 1.5）。

出场哲学：**等动能枯竭才走**，不提前锁利。3.5×ATR 宽 trailing 让利润跑，量能退潮 + BB 缩窄是趋势动能衰减的结构性信号。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| ADX_MIN | 20.0 | ADX≥20 才视为趋势市 |
| ADX 上升门 | 开启 | v1.1：ADX(bar1) > ADX(bar2)，不足则拒绝 |
| SURGE_MULT | 1.5 | 量能突增倍率：vol > 前3均值×1.5 |
| SURGE_LOOKBACK | 3 | 突增回看根数 |
| VOLR_LO | 0.7 | 量能退潮阈值：VOLR<0.7 视为退潮 |
| VOL_SMA_PERIOD | 20 | VOLR 分母 = vol 的 SMA20 |
| HARD_SL_ATR | 2.0 | 服务器硬止损倍数 |
| TRAIL_ATR | 3.5 | chandelier trailing 倍数（从1.5放宽到3.5是决定性改进） |
| PARTIAL_TRAIL_ATR | 2.5 | v1.1：分批后余仓 trail 倍数 |
| MAX_HOLD_BARS | 96 | 最大持仓根数（48h） |

## v1.1 纸面前向验证依据

保护层对齐回测（M30 OHLC 合成 tick 近似，非逐 tick 成交回放）：

| 口径 | 独立交易 | 净利 | PF | 2021–2025 PF | 2026 PF |
|------|---------:|-----:|---:|-------------:|--------:|
| 当前保护层 v1 | 1,193 | +321.16 | 1.053 | 0.986 | 1.220 |
| v1.1（ADX 上升 + 分批 trail 2.5） | 1,121 | +840.83 | 1.154 | 1.091 | 1.489 |

生产库小样本（2026-04 以来）：v1 19–20 笔 PF 1.27；v1.1 19 笔 PF 1.533。
样本仍小，且研究层与生产库成交量源存在差异，故只做纸面观察。

## 优化历程

### 第一轮：27 组合全量扫描

量能 3 种 × 进场 3 种 × 离场 3 种 = 27 组：

| 维度 | 定义 A | 定义 B | 定义 C |
|------|--------|--------|--------|
| 量能 | VOLR≥1.5 | 滚动100根分位top20% | 突增(当前>前3均值×1.5) |
| 进场 | 趋势确认即进 | 回踩EMA20±0.3×ATR | 放量突破近20根高低点 |
| 离场 | 量退潮+BB缩窄(双满足) | 任一即走 | 阶梯(量退减半,双满足全平) |

全样本最优：C/A/A（突增+确认进+双满足走），但全样本仅 +26，近1年 +234。

### 第二轮：参数放宽突破

固定最优框架 C/A/A，放宽 trailing/SL/量能阈值：

| 配置 | 笔数 | 胜率 | PnL | 回撤 | 夏普 | PF | 均K线 |
|------|------|------|-----|------|------|------|------|
| trail=1.5, volr_lo=1.0 | 1295 | 37.4% | +26 | 650 | 0.04 | 1.01 | 6.8 |
| trail=2.5, volr_lo=1.0 | 1248 | 37.8% | +810 | 620 | 1.23 | 1.16 | 7.5 |
| **trail=3.5, volr_lo=0.7** | **1202** | **38.5%** | **+1631** | **615** | **1.79** | **1.21** | **8.6** |

关键发现：trailing 1.5→3.5 是决定性改进（PnL +26→+1631, Sharpe 0.04→1.79）；volr_lo 1.0→0.7 进一步改善。进场 B（回踩）全部失败，确认进场 A 最优。

### 第三轮：四口径验证

用 parquet 近5年/近3年 + DB 实盘期数据（market_data.db）重跑最优配置：

| 口径 | 笔数 | 胜率 | 净PnL | 回撤 | 夏普 | PF | 均K线 |
|------|------|------|-------|------|------|------|------|
| parquet 全样本 | 1202 | 38.5% | +1631 | 615 | 1.79 | 1.21 | 8.6 |
| parquet 近5Y | 364 | 43.7% | +981 | 450 | 1.31 | 1.27 | 8.2 |
| parquet 近3Y | 215 | 46.5% | +1075 | 251 | 1.50 | 1.39 | 9.0 |
| DB 6个月 | 20 | 50.0% | +476 | 115 | 1.32 | 1.96 | 14.6 |

核心结论：
- **数据越近胜率/PF越高**（38.5%→50%, PF 1.21→1.96）
- **均持有越长**（8.6→14.6根），趋势延续性增强
- **DB与parquet同期方向一致**，数据可信
- 策略是近年黄金高波动结构性行情受益者

## 三策略对比：DeepRunner vs FollowAve vs FishEaten

### 本质区别

| 维度 | deeprunner（新） | followave v1.9 | fish_eaten v4/v5 |
|------|------------------|----------------|-------------------|
| **本质** | 趋势+动能确认顺势 | 均线系趋势跟踪 | 均值回归（逆势） |
| **方向判定** | EMA20/60排列+ADX≥20 | BBI上下方+±DI方向+ADX≥20门禁 | H4大势锚定方向，小周期逆势抄 |
| **量能角色** | **核心入场条件**：放量确认动能 | 不参与，仅ADX间接体现强度 | 不参与 |
| **入场** | 趋势确立瞬间+量能在（确认进） | Stoch金叉/死叉+价格站上BBI与BB中轨 | BB触轨+Stoch钝化+BBI距离极值（三重打分） |
| **出场** | **量能退潮+BB缩窄**（动能衰减即走）+3.5×ATR trailing | 2.0×ATR半仓止盈→保本→余仓Trail1.5×ATR+超买死叉/破BBI | 吃鱼出场：Stoch armed+收回轨内→半仓，再全平 |
| **持仓周期** | 约9–15根M30（0.5–1天） | 分批，均持8–10根M30 | H1周期，回归即走，偏短 |
| **行情偏好** | 高波动单边趋势（近年黄金） | 中等强度趋势市 | 震荡/回归行情 |
| **与deeprunner差异** | — | 入场靠价格结构，deeprunner靠量能确认；出场followave提前锁利，deeprunner等动能枯竭 | 方向完全相反：fish_eaten逆势抄回归，deeprunner顺势追动能 |

一句话概括：**deeprunner 追"量"，followave 追"价"，fish_eaten 抄"回归"**。

### 组合互补性

- deeprunner 与 followave 同为 M30 顺势，相关性较高，是分散性短板。
- fish_eaten 是真正的负相关对冲：ADX 上限门禁（v5 是 [15, ADX_MAX]）与 deeprunner 的 ADX≥20 下限门禁错开，震荡市才进场。
- 三者在行情维度上互补：deeprunner/followave 吃趋势市、fish_eaten 吃震荡市。

## 部署说明

### 前置条件

- DataFactory v13+（提供 `ema_20`、`ema_60` 由 TA-Lib 计算，不进 `_EA_CACHE_KEYS`）
- `bb_width` / `bb_width_direction` 由 DataFactory 计算
- `volume_sma_20` 由 EA F043 提供（不可用时从 candles 手算兜底）

### 引擎契约

- `generate_signal()` 成功分支返回 8-tuple（前 6 项 `OrderType.BUY/SELL, score_long, score_short, factors_long, factors_short, indicator_values`，第 7 项 `None` 占位、第 8 项自报 4 条结构化 gates：趋势门 / 趋势新成立 / ADX 上升 / 量能突增）
- 信号基于 bar1（`candles[-2]`，已闭合），禁止用 forming bar0
- 信号层出场走 `check_ema20_exit`；分批/保本/余仓 trailing 由引擎保护层逐 tick 执行
- 硬止损由 `get_dynamic_sl_tp` 挂服务器侧 2.0×ATR
- 出场状态持久化 `data/strategy_state/deeprunner_exit_state.json`（原子写 + 15s 节流 + 48h TTL）

### runtime_config.json 池条目

```json
{
  "deeprunner": {
    "file": "20261109_deeprunner_v1_2",
    "class": "DeepRunnerStrategy",
    "timeframe": "M30",
    "magic": 661903,
    "enabled": true
  }
}
```

### 热重载参数

以下参数可通过 `dashboard/runtime_config.json` 热重载（前缀 `deeprunner_`）：

| 配置键 | 默认值 | 说明 |
|--------|--------|------|
| `deeprunner_adx_min` | 20.0 | ADX 趋势门槛 |
| `deeprunner_surge_mult` | 1.5 | 量能突增倍率 |
| `deeprunner_volr_lo` | 0.7 | 量能退潮阈值 |
| `deeprunner_trail_atr` | 3.5 | chandelier trailing 倍数 |
| `deeprunner_hard_sl_atr` | 2.0 | 硬止损倍数 |
| `deeprunner_max_hold_bars` | 96 | 最大持仓根数 |

## 风险提示

- 全样本（20年）PnL 为正但胜率仅 38.5%，盈利依赖少数大趋势行情。
- 近 3-5 年结构性转正，但全历史仍有亏损年份。实盘参考 3Y 口径，风控准备 5Y 回撤。
- 与 followave 相关性较高，同池运行时注意仓位重叠风险。
- trailing 3.5×ATR 宽松，单笔回撤可能较大（均持有 8-15 根 M30）。

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v1.2 | 2026-11-09 | 维护修复：`generate_signal` 成功分支改 8 元组，第 8 项自报结构化 gates（趋势门 / 趋势新成立 / ADX 上升 / 量能突增），决策详情面板不再显示「未记录」；交易逻辑、参数、magic 661903 全部不变。 |
| v1.1 | 2026-10-30 | 新增 ADX 上升入场门（FAIL-CLOSED）、分批后余仓 trail 2.5×ATR。 |
| v1 | 2026-10-21 | 首次发布：趋势 + 量能确认顺势。 |

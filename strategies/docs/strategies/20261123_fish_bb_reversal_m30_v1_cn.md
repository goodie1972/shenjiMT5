---
name: fish_bb_reversal_m30
magic: 880701
type: 反转
display: Fish BB 假突破反转 M30 — 破轨回落 + 中轨 DI 收敛
desc: M30 布林带假突破均值回归。过去 1~3 根收盘破轨后首根回落根收回自己轨道内侧，ADX[20,25) + 滚动 100 根窄带过滤入场（入场不看 DI）；到中轨要求两 DI 相向收敛且差值≤3 才持有；到另一轨观察 2 根，ADX 放大≥2 且中轨同向才续持。无时间止损，硬 SL 4×ATR0 + 引擎保护层全套接管
desc_en: M30 Bollinger false-breakout mean reversion. Enter on the first 1–3 bar reclaim of a broken band with ADX [20,25) and a rolling 100-bar narrow-band filter (no DI at entry); at the middle band require both DIs converging within 3 points to hold; at the opposite rail observe 2 bars and continue only if ADX rises by at least 2 and the middle band aligns. No time stop; 4×ATR0 hard SL plus the full engine protection layer
display_en: Fish BB False-Break Reversal M30 — Rail Reclaim + Mid-Band DI Confluence
category: 价值回归
comfort_zone_cn: BB 窄带（带宽 < 过去 100 根中位）；ADX 20~25 边缘趋势区；破轨后 1~3 根内收盘回落
comfort_zone_en: Narrow BB (bandwidth below the 100-bar median); ADX 20–25 edge-trend zone; close back inside within 1–3 bars of the breakout
---

# Fish BB 假突破反转 · M30 · v1

> 2026-11-23 上线，纸面池观察。本策略与原 `fish_eaten_v5`（magic 661305）是**独立的两套逻辑**，不是其改版；原策略已按版本纪律下线，新 magic 不接管旧持仓。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | fish_bb_reversal_m30 |
| 版本 / Magic | v1 / **880701** |
| 周期 / 最大持仓 | M30 / 1 |
| 文件 | `strategies/20261123_fish_bb_reversal_m30_v1.py` |
| 共用逻辑 | `strategies/fish_bb_core.py`（`FishBBCoreMixin`，与 H1 版同一份逻辑，仅参数不同） |
| 状态持久化 | `data/strategy_state/fish_bb_reversal_m30_exit_state.json`（原子写 + 15s 节流 + 48h TTL） |
| 指标来源 | DataFactory bar1 权威快照：`bb` / `bb_width` / `adx` / `pdi` / `ndi` / `atr` |
| 回测脚本 | `backtest/fish_bb_reversal_final_v1.py`、`backtest/fish_bb_reversal_atr_stop.py` |
| 规则规格 | `research/fish_bb_reversal_M30_strategy.md`；总报告 `research/fish_bb_reversal_entry_study.md` |
| 状态 | 已上线（纸面池观察中） |

## 策略定位

价格冲出 BB 上/下轨后 1~3 根内收盘回到**回落根自己的轨道内侧**，视为假突破衰竭，反手做均值回归。到中轨时用 DI 结构过滤真假；到目标轨后若 ADX 放大且中轨定向，说明趋势重启，则续持吃趋势。M30 用**滚动窄带**过滤（带宽 < 过去 100 根中位，无前视），H1 版改用阴线实体过滤。

**入场只看 K 线 + BB + ADX，不看 DI**；DI 只在持仓触及中轨那一刻才参与判定。全部判据基于已闭合 bar1（bar1 权威快照），不使用 forming bar、不读 tick、不自算 TA-Lib。

## 入场逻辑（bar1 收盘确认，下一根开盘成交）

### BUY（做多）

| # | 条件 | 说明 |
|---|---|---|
| ① | 破轨 | 过去 1~3 根某 bar `b` 满足 `close[b] < lower[b]`（收盘跌破 BB 下轨） |
| ② | 回落确认 | `b` 之后首根 `i`（≤3 根）满足 `close[i] > lower[i]`，即收回**回落根自己的**下轨内侧；同一破轨段只认首根，已被占用的回落根不重复入场 |
| ③ | ADX 边缘区 | `20 ≤ ADX[i] < 25`；数据证明 <20 反而差，不是越低越好 |
| ④ | 滚动窄带 | `bandwidth[i] < median(bandwidth[i-100..i-1])`，回看窗口不含当前根，无前视 |
| ⑤ | 入场价 | 在 `i` 收盘做多；无 DI 条件 |

### SELL（做空）

| # | 条件 | 说明 |
|---|---|---|
| ① | 破轨 | 过去 1~3 根某 bar `b` 满足 `close[b] > upper[b]`（收盘站上 BB 上轨） |
| ② | 回落确认 | `b` 之后首根 `i`（≤3 根）满足 `close[i] < upper[i]`，收回**回落根自己的**上轨内侧 |
| ③ | ADX 边缘区 | `20 ≤ ADX[i] < 25` |
| ④ | 滚动窄带 | `bandwidth[i] < median(bandwidth[i-100..i-1])` |
| ⑤ | 入场价 | 在 `i` 收盘做空；无 DI 条件 |

## 持仓阶段与出场逻辑

阶段一（入场 → 中轨）：持有不动，不做任何判定。
阶段二（触及中轨那一刻）：检查 DI 收敛与差值。
阶段三（到另一轨）：观察 2 根后判定是否趋势重启续持。

| # | 出场方式 | 触发条件 | 动作 |
|---|---|---|---|
| ① | 硬止损 | 做多 `bid ≤ entry − 4×ATR0` / 做空 `ask ≥ entry + 4×ATR0`；ATR0 为入场 bar 冻结值，服务器侧只挂 SL、不挂 TP | 全平（灾难保护，非交易性止损） |
| ② | 中轨 DI 否决 | 到中轨当根：做空要求 `+DI` 降且 `−DI` 升（近 3 根），做多镜像，且 `abs(+DI − −DI) ≤ 3`；不满足即离场 | 全平（主要离场，约 75%） |
| ③ | 到轨观察末离场 | 触及目标轨后第 2 根：`ADX` 未比触轨根上升 ≥2，或中轨方向未与持仓同向（`abs(Δmid)/bandwidth < 0.3%`） | 收盘全平 |
| ④ | 续持段离场 | 趋势续持中：收盘反向穿越中轨 / ADX 连续 2 根回落 / 续持满 60 根 | 全平 |
| ⑤ | 引擎保护层 | 逐 tick：浮盈 1×ATR0 保本；2×ATR0 平 50%；分批后 trail 1.5×ATR0、未分批 trail 2.5×ATR0 | 按引擎规则平仓 |

> 无通用时间止损。第 ④ 项的「60 根」只对**已经进入趋势续持段**的仓位生效，是回测同口径的续持上限，不是从入场起算的时间止损。形态离场按收盘 bar1 执行，硬 SL 与保护层逐 tick 执行，二者不重复。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| BB | 20, 2.0 | BBANDS，读取 DataFactory bar1 序列 |
| ADX / DI 周期 | 14 | `adx` / `pdi` / `ndi` 均读 bar1 |
| `BREAKOUT_LOOKBACK` | 3 | 破轨回看 b ∈ [i−3, i−1] |
| `ADX_MIN` / `ADX_MAX` | 20.0 / 25.0 | [20, 25) 边缘趋势区 |
| `BAND_LOOKBACK` | 100 | 滚动窄带中位窗口，无前视 |
| `DI_CONV_WIN` / `DI_GAP_MAX` | 3 / 3.0 | 中轨 DI 收敛窗口与差值上限 |
| `OBS_WIN` / `AMP` | 2 / 2.0 | 到轨观察根数与 ADX 放大阈值 |
| `MID_DIR_PCT` | 0.003 | 中轨同向阈值 0.3% |
| `TREND_MAX_BARS` | 60 | 趋势续持段上限（非时间止损） |
| `SL_ATR_MULT` | 4.0 | 硬止损，入场冻结 ATR0，TP=0 |
| 保护参数 | BE 1.0 / 分批 2.0 平 50% / trail 1.5 & 2.5 | 引擎逐 tick 接管；**禁止 `PROTECTION_TICK=False`** |
| 回测口径 | 2 oz，$1/次成交 | 分批多一次成交成本 |

## 回测与风控证据

DB M30，2026 数据，含成本。60 笔信号层基线：净 +895 / PF 2.30；滚动窄带 50/100/200 三档 PF 2.69/2.30/1.98，三等分 PF 2.72/1.34/22.63，剔除最大单后仍 PF 2.05。

| 配置 | 净利 | PF | MDD | 最差单 | 三段 PF |
|---|---:|---:|---:|---:|---|
| 信号层基线（无 SL/无保护层） | +895 | 2.30 | −335 | −176 | 2.71/1.33/22.63 |
| 仅硬 SL 4×ATR0 | +742 | 1.95 | −246 | −109 | 0.95/1.84/5.59 |
| **最终：硬 SL 4×ATR0 + 全套保护层** | **+525** | **1.87** | **−212** | **−103** | **1.01/1.30/24.62** |

选 4×ATR0 的理由：约等于一条 BB 带宽，定位灾难保护而非交易性止损；叠加规范强制保护层后三段 PF 首段仍 ≥1。PF 会被保本产生的多笔小亏平局放大，评估以净利 / MDD / 最差单 / 三段 PF 为主。上线前离线核验：M30 入场 60/60、离场 60/60 与回测脚本逐笔一致。

## 生产口径差异与已知限制

1. 回测「bar `i` 收盘入场」；生产是 bar1 闭合后出信号，经 Athlete 校验再成交，会有滑点/价位差。
2. 指标数值源：回测 parquet+TA-Lib 全精度 vs 生产 EA F043 两位小数 / DF 兜底，同一根 bar 的 ADX 可能跨 20/25 门槛。
3. MDD 按每笔平仓后权益计算，不含盘中浮亏；生产有真实点差与隔夜利息。
4. 样本仅 60 笔；按 2026-11-23 用户裁定，不补 1 年历史、不把跑输无脑持有当阻塞项。
5. 大势（4 倍周期 H2）过滤在完整链路上反而变差，本版**不启用**。
6. 2 oz 处于引擎分批门槛（≥0.02 手）边界，需实盘核验是否确实触发 50% 分批；否则由保本 + trail 接管剩余仓（预期行为）。

## 变更记录

| 版本 | 日期 | Magic | 说明 |
|---|---|---|---|
| v1 | 2026-11-23 | 880701 | 首版上线：破轨回落 + 窄带100 + ADX[20,25) 入场；中轨 DI 收敛；到轨观察续持；硬 SL 4×ATR0 + 保护层全套；不接管旧 fish_eaten_v5 持仓 |

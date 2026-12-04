---
name: fish_bb_reversal_h1
magic: 880702
type: 反转
display: Fish BB 假突破反转 H1 — 阴线实体 + 中轨 DI 收敛
desc: H1 布林带假突破均值回归。过去 1~3 根收盘破轨后首根回落根收回自己轨道内侧且为阴线实体，ADX[20,25) 入场（入场不看 DI）；到中轨要求两 DI 相向收敛且差值≤3 才持有；到另一轨观察 2 根，ADX 放大≥1 且中轨同向才续持。无时间止损，硬 SL 3×ATR0 + 引擎保护层全套接管
desc_en: H1 Bollinger false-breakout mean reversion. Enter on the first 1–3 bar bearish-candle reclaim of a broken band with ADX [20,25) (no DI at entry); at the middle band require both DIs converging within 3 points to hold; at the opposite rail observe 2 bars and continue only if ADX rises by at least 1 and the middle band aligns. No time stop; 3×ATR0 hard SL plus the full engine protection layer
display_en: Fish BB False-Break Reversal H1 — Bearish Reclaim + Mid-Band DI Confluence
category: 价值回归
comfort_zone_cn: ADX 20~25 边缘趋势区；回落根为阴线实体；破轨后 1~3 根内收盘回落
comfort_zone_en: ADX 20–25 edge-trend zone; bearish reclaim candle; close back inside within 1–3 bars of the breakout
---

# Fish BB 假突破反转 · H1 · v1

> 2026-11-23 上线，纸面池观察。本策略与原 `fish_eaten_v5`（magic 661305）是**独立的两套逻辑**，不是其改版；原策略已按版本纪律下线，新 magic 不接管旧持仓。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | fish_bb_reversal_h1 |
| 版本 / Magic | v1 / **880702** |
| 周期 / 最大持仓 | H1 / 1 |
| 文件 | `strategies/20261123_fish_bb_reversal_h1_v1.py` |
| 共用逻辑 | `strategies/fish_bb_core.py`（`FishBBCoreMixin`，与 M30 版同一份逻辑，仅参数不同） |
| 状态持久化 | `data/strategy_state/fish_bb_reversal_h1_exit_state.json`（原子写 + 15s 节流 + 48h TTL） |
| 指标来源 | DataFactory bar1 权威快照：`bb` / `bb_width` / `adx` / `pdi` / `ndi` / `atr` |
| 回测脚本 | `backtest/fish_bb_reversal_final_v1.py`、`backtest/fish_bb_reversal_atr_stop.py` |
| 规则规格 | `research/fish_bb_reversal_H1_strategy.md`；总报告 `research/fish_bb_reversal_entry_study.md` |
| 状态 | 已上线（纸面池观察中） |

## 策略定位

与 M30 版同源：破轨后 1~3 根内收回即视为假突破衰竭，反手做回归；中轨用 DI 结构过滤；到目标轨后若 ADX 放大且中轨定向则续持。差异在**入场形态过滤**：H1 用「回落根为阴线实体」而不是滚动窄带；到轨 ADX 放大阈值用 1.0（M30 为 2.0）；硬 SL 用 3×ATR0（M30 为 4×ATR0）。

**做多也要求回落根为阴线实体**——这是回测脚本 `find_entries_h1_yin()` 的实际口径，未经「对称阳线」变体单独验证。研究文档早期写的「做多对称阳线」为笔误，以本策略与回测脚本为准。

**入场只看 K 线 + BB + ADX，不看 DI**；DI 只在持仓触及中轨那一刻参与判定。全部判据基于已闭合 bar1 权威快照，不使用 forming bar、不读 tick、不自算 TA-Lib。

## 入场逻辑（bar1 收盘确认，下一根开盘成交）

### BUY（做多）

| # | 条件 | 说明 |
|---|---|---|
| ① | 破轨 | 过去 1~3 根某 bar `b` 满足 `close[b] < lower[b]`（收盘跌破 BB 下轨） |
| ② | 回落确认 | `b` 之后首根 `i`（≤3 根）满足 `close[i] > lower[i]`，收回**回落根自己的**下轨内侧；同一破轨段只认首根 |
| ③ | 阴线实体 | 回落根 `close[i] < open[i]`（**做多同样要求阴线**，回测口径） |
| ④ | ADX 边缘区 | `20 ≤ ADX[i] < 25`；入场不看 DI |
| ⑤ | 入场价 | 在 `i` 收盘做多 |

### SELL（做空）

| # | 条件 | 说明 |
|---|---|---|
| ① | 破轨 | 过去 1~3 根某 bar `b` 满足 `close[b] > upper[b]`（收盘站上 BB 上轨） |
| ② | 回落确认 | `b` 之后首根 `i`（≤3 根）满足 `close[i] < upper[i]`，收回**回落根自己的**上轨内侧 |
| ③ | 阴线实体 | 回落根 `close[i] < open[i]`（真回落确认；被扫组多为阳线） |
| ④ | ADX 边缘区 | `20 ≤ ADX[i] < 25` |
| ⑤ | 入场价 | 在 `i` 收盘做空 |

## 持仓阶段与出场逻辑

阶段一（入场 → 中轨）：持有不动，不做任何判定。
阶段二（触及中轨那一刻）：检查 DI 收敛与差值。
阶段三（到另一轨）：观察 2 根后判定是否趋势重启续持。

| # | 出场方式 | 触发条件 | 动作 |
|---|---|---|---|
| ① | 硬止损 | 做多 `bid ≤ entry − 3×ATR0` / 做空 `ask ≥ entry + 3×ATR0`；ATR0 为入场 bar 冻结值，服务器侧只挂 SL、不挂 TP | 全平（灾难保护） |
| ② | 中轨 DI 否决 | 到中轨当根：做空要求 `+DI` 降且 `−DI` 升（近 3 根），做多镜像，且 `abs(+DI − −DI) ≤ 3`；不满足即离场 | 全平（主要离场，约 64%） |
| ③ | 到轨观察末离场 | 触及目标轨后第 2 根：`ADX` 未比触轨根上升 ≥1，或中轨方向未与持仓同向（`abs(Δmid)/bandwidth < 0.3%`） | 收盘全平 |
| ④ | 续持段离场 | 趋势续持中：收盘反向穿越中轨 / ADX 连续 2 根回落 / 续持满 60 根 | 全平 |
| ⑤ | 引擎保护层 | 逐 tick：浮盈 1×ATR0 保本；2×ATR0 平 50%；分批后 trail 1.5×ATR0、未分批 trail 2.5×ATR0 | 按引擎规则平仓 |

> 无通用时间止损。第 ④ 项的「60 根」只对**已经进入趋势续持段**的仓位生效，是回测同口径的续持上限。形态离场按收盘 bar1 执行，硬 SL 与保护层逐 tick 执行，二者不重复。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| BB | 20, 2.0 | BBANDS，读取 DataFactory bar1 序列 |
| ADX / DI 周期 | 14 | `adx` / `pdi` / `ndi` 均读 bar1 |
| `BREAKOUT_LOOKBACK` | 3 | 破轨回看 b ∈ [i−3, i−1] |
| `ADX_MIN` / `ADX_MAX` | 20.0 / 25.0 | [20, 25) 边缘趋势区 |
| `ENTRY_MODE` | `yin` | 阴线实体过滤（多空都要求） |
| `DI_CONV_WIN` / `DI_GAP_MAX` | 3 / 3.0 | 中轨 DI 收敛窗口与差值上限 |
| `OBS_WIN` / `AMP` | 2 / 1.0 | 到轨观察根数与 ADX 放大阈值 |
| `MID_DIR_PCT` | 0.003 | 中轨同向阈值 0.3% |
| `TREND_MAX_BARS` | 60 | 趋势续持段上限（非时间止损） |
| `SL_ATR_MULT` | 3.0 | 硬止损，入场冻结 ATR0，TP=0 |
| 保护参数 | BE 1.0 / 分批 2.0 平 50% / trail 1.5 & 2.5 | 引擎逐 tick 接管；**禁止 `PROTECTION_TICK=False`** |
| 回测口径 | 2 oz，$1/次成交 | 分批多一次成交成本 |

## 回测与风控证据

DB H1，2026 数据，含成本。信号层基线 28 笔：净 +921 / PF 2.11；三等分 PF 1.99/1.17/15.63，最大单占比 23%、剔除后 PF 1.85；前后半 PF 2.01/1.97。离场结构：中轨 DI 否决 18、到轨续持 9、观察末平 1。

| 配置 | 净利 | PF | MDD | 最差单 | 三段 PF |
|---|---:|---:|---:|---:|---|
| 信号层基线（无 SL/无保护层） | +921 | 2.11 | −535 | −438 | 1.99/1.17/15.63 |
| 仅硬 SL 3×ATR0 | +1187 | 3.10 | −255 | −220 | 2.33/2.44/6.78 |
| **最终：硬 SL 3×ATR0 + 全套保护层** | **+892** | **7.04** | **−143** | **−110** | 444.77/1.73/87.27 |

选 3×ATR0 是因为 2.5~3.5 为平台区，取中部不用峰值 2.5 以避免过拟合。叠加保护层后净利与基线接近（+892 vs +921），MDD 从 −535 收敛到 −143。**PF 7.04 被保本产生的小亏平局严重放大，不可单独作为性能指标**，应以净利 / MDD / 最差单为主。上线前离线核验窗口 27/27 入场与离场逐笔一致。

## 生产口径差异与已知限制

1. 回测「bar `i` 收盘入场」；生产是 bar1 闭合后出信号，经 Athlete 校验再成交，会有滑点/价位差。
2. 指标数值源：回测 parquet+TA-Lib 全精度 vs 生产 EA F043 两位小数 / DF 兜底，同一根 bar 的 ADX 可能跨 20/25 门槛。
3. MDD 按每笔平仓后权益计算，不含盘中浮亏；生产有真实点差与隔夜利息。
4. 样本仅 28 笔且中段 PF 偏弱（叠加风控后 1.73）；按 2026-11-23 用户裁定，不补 1 年历史、不把跑输无脑持有当阻塞项。
5. 大势（4 倍周期 H4）过滤在完整链路上样本仅 5 笔、不可靠，本版**不启用**。
6. 2 oz 处于引擎分批门槛（≥0.02 手）边界，需实盘核验是否确实触发 50% 分批；否则由保本 + trail 接管剩余仓（预期行为）。

## 变更记录

| 版本 | 日期 | Magic | 说明 |
|---|---|---|---|
| v1 | 2026-11-23 | 880702 | 首版上线：破轨回落阴线 + ADX[20,25) 入场（多空均阴线）；中轨 DI 收敛；到轨观察续持；硬 SL 3×ATR0 + 保护层全套；不接管旧 fish_eaten_v5 持仓 |

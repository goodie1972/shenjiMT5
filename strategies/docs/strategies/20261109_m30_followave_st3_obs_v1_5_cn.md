---
name: m30_followave_st3_obs_v1
magic: 661410
type: 趋势
display: M30 FollowAve ST3 Observer v1.5 — ADX 上限 45（拒绝衰竭读数）
desc: M30 趋势跟踪（FollowAve v2.2 交易骨架）+ 经典 3.0 倍 SuperTrend 只读观测。ADX 双门槛 25≤ADX≤45（v1.5 新增上限 45，拒绝趋势衰竭/极端读数；v1.3 从 20 上调下限拒绝 ADX 20-25「死亡带」全亏区间）+ ±DI + Stoch 穿越 + BBI/BB 中轨入场；ST 方向/线值只写入信号快照与门禁面板，pass_ 恒 True 不拦截任何成交
desc_en: M30 trend following (FollowAve v2.2 trading skeleton) plus a read-only classic 3.0x SuperTrend observer. ADX band 25<=ADX<=45 (v1.5 adds the 45 ceiling to reject exhaustion readings; v1.3 raised the floor from 20 to reject the all-loss ADX 20-25 "death zone"); ST direction/line values recorded in signal snapshot only, pass_ always True
display_en: M30 FollowAve ST3 Observer v1.5 — ADX Ceiling 45 + Read-Only 3.0x SuperTrend
category: 趋势
comfort_zone_cn: 25≤ADX≤45（拒绝 20-25 死亡带与 >45 衰竭区）；MSK 08:00-23:00；SuperTrend 方向与 ±DI 同向
comfort_zone_en: 25<=ADX<=45 (rejects 20-25 death zone and >45 exhaustion); MSK 08:00-23:00; SuperTrend direction aligned with +/-DI
---


# M30 FollowAve ST3 Observer · v1.5

> 本文对应当前在线版本 `strategies/20261109_m30_followave_st3_obs_v1_5.py`（STRATEGY_VERSION=v1.5，magic 661410）。
> v1.5（2026-11-23）入场质量：新增 `ADX_MAX=45`，ADX>45 视作趋势衰竭/极端读数拒绝入场。依据 `research/followave_st3_risk_control_study_2026-11-23.md`：cap=45 样本 193/PF 0.86，cap=35 仅 125 笔/PF 0.77 反降，用户裁定取 45。六步换版新文件名 _v1_5.py，旧 v1.4 入 backup/。
> v1.4（2026-11-18）保护层修复：`PROTECTION_BE_TRIGGER_ATR` 从 `0.0`（关闭）恢复为 `1.0`（全局默认），补上引擎 tick 级保本防线；入场门槛 ADX_MIN=25 / ST 只读观测 / magic 661410 均不变。
> v1.3（2026-11-18）：入场门槛 ADX_MIN 20→25，拒绝 ADX 20-25 死亡带。更早版本的文档保留在 backup/ 作为记录。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | m30_followave_st3_obs_v1 |
| 版本 | v1.5 |
| Magic | 661410（legacy 同 v1.1/v1.2） |
| 周期 | M30 |
| 最大持仓 | 1（见 runtime_config.json） |
| 文件 | `strategies/20261109_m30_followave_st3_obs_v1_5.py` |
| 状态持久化 | `data/strategy_state/m30_followave_st3_obs_v1_exit_state.json` |
| 研究依据 | `organized_docs/06_研究存档/STQQE_回测与多周期验证报告_2026-11-04.md` |
| 状态 | 在线运行（纸面池 enabled=true, max_positions=1） |

## 策略定位

沿用 FollowAve v2.2 的完整交易骨架（M30 版 **25≤ADX≤45** 双门槛 + Stoch 穿越 + BBI/BB 中轨定位、分批/保本/trailing 三段出场），**新增** ① 经典固定 3.0 倍 SuperTrend 注册为 bar1 只读观测指标；② v1.5 的 ADX 上限 45（拒绝趋势衰竭读数）。

### 为什么把 ADX 从 20 调到 25（v1.3 升级依据）

全量历史数据分析（22 笔纸面交易）：

| ADX 区间 | 笔数 | 胜率 | 总 PnL | 均笔 |
|---|---:|---:|---:|---:|
| 20–25 | **5** | **0%** | **−$91** | −$18.3 |
| 25–30 | 9 | 89% | +$212 | +$23.6 |
| 30–35 | 5 | 80% | +$55 | +$11.1 |
| 40–45 | 2 | 100% | +$41 | +$20.5 |
| 55–60 | 1 | 0% | −$12 | −$12.2 |

ADX 20–25 是「趋势刚起来但动能不足」的灰色地带——门开了，价格却走不动，容易被来回打止损。ADX≥25 时该策略 PF 达 3.50，胜率 82%，是全仓最优质的入场窗口之一。

Nov 16–17 三连负（AD X=20.8/21.8/20.2）全部落在此死亡带，v1.3 后这类信号将被过滤。

## 入场逻辑

### BUY（做多）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 趋势门 | `25 ≤ ADX ≤ 45`（v1.3 下限 20→25 拒绝死亡带；v1.5 新增上限 45 拒绝衰竭） |
| ② | ±DI 动能差 | `PDI > NDI` 且 `|PDI − NDI| > 2` |
| ③ | 收盘 vs BBI | `close > BBI` |
| ④ | Stoch 金叉 | 已完成 bar 上 `K > D` 且前根 `K ≤ D`，同时 `K < 80` |
| ⑤ | BB 中轨 | `close ≥ BB mid` |
| ⑥ | ST 只读观测 | 记录 `st_os` / `st_ts` / `st_line`（bar1），**不参与判定** |

### SELL（做空）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 趋势门 | `25 ≤ ADX ≤ 45` |
| ② | ±DI 动能差 | `NDI > PDI` 且 `|PDI − NDI| > 2` |
| ③ | 收盘 vs BBI | `close < BBI` |
| ④ | Stoch 死叉 | 已完成 bar 上 `K < D` 且前根 `K ≥ D`，同时 `K > 20` |
| ⑤ | BB 中轨 | `close ≤ BB mid` |
| ⑥ | ST 只读观测 | 同多头，仅记录 |

全部判据取自已闭合 bar1（`candles[-2]`），指标经 `get_indicator()` 读取。`generate_signal` 返回 8 元组，第 8 项自报 5 条门禁（`adx_band` / `di_diff` / `price_bbi` / `stoch_cross` / `st_classic_3`），其中最后一条是观测位、恒 `pass_=True`。v1.5 把原 `adx_min` 改为 `adx_band`（门槛显示为区间 `[25,45]`）。

## 出场逻辑

| 优先级 | 出场方式 | 触发条件 |
|---|---|---|
| 1 | 服务器硬止损 | `max(3.0×ATR, 30.0)` 从入场价，TP=0 |
| 2 | 分批止盈 | 已闭合 bar1 收盘达 `入场价 ± 2.0×ATR`（入场冻结）→ 平 50%；0.01 手不拆分 |
| 3 | 超买/超卖死叉止盈 | 曾触 BB 上/下轨（±3 点）+ Stoch K>80 死叉 / K<20 金叉 → 全平 |
| 4 | 趋势反转 | `close < BBI`（空头 `> BBI`）且 `bb_mid_direction` 向下/向上，连续 3 根闭合 bar → 全平 |
| 5 | BB 硬止损 | 收盘跌破 BB 下轨 / 突破上轨 → 全平（本版启用，与 M15 v2.3 不同） |
| 6 | 后置保本 | 已分批且收盘回到入场价 → 全平 |
| 7 | Trailing | 从 peak 回撤 `2.5×ATR`（未分批）/ `1.5×ATR`（已分批）→ 全平 |

`PROTECTION_BE_TRIGGER_ATR=1.0`（v1.4 恢复）：浮盈达 1.0×ATR（入场冻结）时引擎按 tick 把服务器 SL 上移到入场价，补上 v1.1–v1.3 缺失的保本防线；策略侧「已分批且收盘回到入场价」的后置保本仍保留。注意 0.01 手不触发分批，v1.4 之前该后置分支对纸面单实际失效——这正是 v1.4 恢复引擎保本要解决的问题。ST 观测值不参与上表任何一条判定。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| ADX_MIN / ADX_MAX | 25 / 45 | v1.3 下限 20→25 拒死亡带；v1.5 新增上限 45 拒衰竭 |
| DI_GATE | 2 | ±DI 绝对差须严格大于该值 |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | 入场时 K 值边界 |
| PARTIAL_TP_ATR | 2.0 | 分批止盈距离（入场冻结 ATR） |
| TRAIL_ATR / PARTIAL_TRAIL_ATR | 2.5 / 1.5 | 未分批 / 分批后 trailing 倍数 |
| EXIT_CONFIRM_BARS | 3 | 趋势反转确认根数（盈利阶段） |
| EXIT_CONFIRM_BARS_LOSS | 2 | 转亏后加速确认根数（v1.2 新增） |
| PROTECTION_BE_TRIGGER_ATR | 1.0 | v1.4 恢复引擎 tick 级保本（v1.1–v1.3 为 0.0） |
| BB_HARD_STOP_ENABLED | True | BB 硬止损开启（与 M15 followave 不同） |
| BB_EXTREME_TOLERANCE | 3 | 触轨容差（点） |

## 回测基准（历史）

| 窗口 | 笔数 | PF | WR | 总 PnL |
|---|---:|---:|---:|---:|
| 全量纸面 | 22 | 1.98 | 64% | +$205 |
| ADX≥25（v1.3 过滤后）| 17 | **3.50** | **82%** | **+$296** |
| ADX 20-25（旧闸门）| 5 | 0.00 | 0% | −$91 |

v1.3 后理论表现：17 笔 / PF=3.50 / WR=82%（该回测基于 v1.3 参数；v1.4 仅恢复引擎保本，未重跑全样本，实盘需以后续成交验证保本效果）。

## 已知限制

- ADX 门槛提高后可能会错过一些 ADX 在 20-25 之间但趋势确实启动的交易（假阴性）。
- ST 观测值依赖 DataFactory v18（TA-Lib ATR(10) 口径），非 Pine ATR；若将来将 ST 接入真实出场须先统一口径。
- 近 3-5 年结构性转正，但不可当作跨体制稳态策略。

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v1.5 | 2026-11-23 | 入场质量：新增 ADX 上限 45（25≤ADX≤45），拒绝 >45 衰竭读数；cap=45 PF 0.86 vs 无上限 0.82、cap=35 0.77；magic/出场/保本不变 |
| v1.4 | 2026-11-18 | 保护层合规修复：PROTECTION_BE_TRIGGER_ATR 0.0→1.0，恢复引擎 tick 级保本，解决 0.01 手不分批导致后置保本失效的问题；magic/入场/ST 观测/其余出场参数不变 |
| v1.3 | 2026-11-18 | 入场门槛 ADX_MIN 20→25，拒绝 ADX 20-25 死亡带（全量 5 笔 0 胜）。magic/出场/ST 观测均不变 |
| v1.2 | 2026-11-12 | 趋势反转出场改为动态确认窗：盈利阶段 3 根、转亏阶段 2 根（基于 261111003 复盘），magic 661410 |
| v1.1 | 2026-11-09 | 维护修复：docstring 首行版本与 STRATEGY_VERSION 对齐（原写「v2.2 骨架」导致 E11 ERROR） |
| v1 | 2026-11-05 | 初始版：FollowAve v2.2 交易骨架 + SuperTrend 3.0x 只读观测 |

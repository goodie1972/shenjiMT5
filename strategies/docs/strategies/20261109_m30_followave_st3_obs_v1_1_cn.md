---
name: m30_followave_st3_obs_v1
magic: 661410
type: 趋势
display: M30 FollowAve ST3 Observer v1.1 — 经典 3.0 倍 SuperTrend 只读观测
desc: M30 趋势跟踪（FollowAve v2.2 交易骨架）+ 经典 3.0 倍 SuperTrend 只读观测。ADX≥20 单门槛 + ±DI + Stoch 穿越 + BBI/BB 中轨入场；ST 方向/线值只写入信号快照与门禁面板，pass_ 恒 True 不拦截任何成交
desc_en: M30 trend following (FollowAve v2.2 trading skeleton) plus a read-only classic 3.0x SuperTrend observer. Entry by ADX≥20, ±DI, Stoch cross and BBI/BB-mid; ST direction/line values are recorded in the signal snapshot and gate panel only, with pass_ always True and no trade interception
display_en: M30 FollowAve ST3 Observer v1.1 — Read-Only Classic 3.0x SuperTrend
---

# M30 FollowAve ST3 Observer · v1.1

> 本文对应当前在线版本 `strategies/20261109_m30_followave_st3_obs_v1_1.py`（STRATEGY_VERSION=v1.1，magic 661410）。
> 该策略于 2026-11-05 接替退役的 `m30_followave`(661409)；v1.1（2026-11-09）只修 docstring 版本文案，交易逻辑零改动。
> **这是观察版**：SuperTrend 不参与任何进出场决策，仅记录 bar1 上的观测值供后续研究。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | m30_followave_st3_obs_v1 |
| 版本 | v1.1 |
| Magic | 661410 |
| 周期 | M30 |
| 最大持仓 | 1（见 runtime_config.json） |
| 文件 | `strategies/20261109_m30_followave_st3_obs_v1_1.py` |
| 状态持久化 | `data/strategy_state/m30_followave_st3_obs_v1_exit_state.json` |
| 研究依据 | `organized_docs/06_研究存档/STQQE_回测与多周期验证报告_2026-11-04.md` |
| 状态 | 在线运行（只读观测 gate，不拦截成交） |

## 策略定位

沿用 FollowAve v2.2 的完整交易骨架（M30 版 ADX 单门槛 ≥20、Stoch 穿越 + BBI/BB 中轨定位、分批/保本/trailing 三段出场），**唯一新增**是把经典固定 3.0 倍 SuperTrend 注册为 bar1 只读观测指标。观测值写给两处：`generate_signal` 第 6 项 `indicator_values["st_obs"]`，以及第 8 项的 `st_classic_3` 门禁（`pass_` 恒为 `True`）。因此它不改变任何一笔成交，只积累「同一根闭合 bar 上 ST 方向 / 线值 vs 后续行情」的实盘样本。

STQQE 研究结论（`organized_docs/06_研究存档/STQQE_回测与多周期验证报告_2026-11-04.md`）：
- M15 / H1 上任何倍数（2.0~6.0）用 ST 线做 trailing 全为负贡献；
- M30 仅 3.0~4.0 倍参数拟合反超（E6 3Y PF 1.626、E5 3Y 1.312），归因于**出场宽度效应**而非 ST 线天生更优，且 2.0 倍三周期全负；
- M15 与 M30 不同向，FollowAve 双周期铁律不通过 → **不得落地做出场**；
- 唯一可落地项：固定 3.0 倍 ST 注册为只读观测指标，须由 DataFactory 在新 bar 全量重算后冻结快照，禁止每 tick 重算。

> ⚠️ 该策略依赖 `st_classic_os/ts/line`，由 DataFactory v18 起提供（用 TA-Lib ATR(10)，非 Pine ATR）。观测用途可接受；若将来要接交易，必须先换成 Pine 无损口径，否则会引入口径差。

## 入场逻辑

### BUY（做多）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 趋势门 | `ADX ≥ 20`（M30 单门槛，与 M15 双门槛不同） |
| ② | ±DI 动能差 | `PDI > NDI` 且 `|PDI − NDI| > 2` |
| ③ | 收盘 vs BBI | `close > BBI` |
| ④ | Stoch 金叉 | 已完成 bar 上 `K > D` 且前根 `K ≤ D`，同时 `K < 80` |
| ⑤ | BB 中轨 | `close ≥ BB mid` |
| ⑥ | ST 只读观测 | 记录 `st_os` / `st_ts` / `st_line`（bar1），**不参与判定** |

### SELL（做空）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 趋势门 | `ADX ≥ 20` |
| ② | ±DI 动能差 | `NDI > PDI` 且 `|PDI − NDI| > 2` |
| ③ | 收盘 vs BBI | `close < BBI` |
| ④ | Stoch 死叉 | 已完成 bar 上 `K < D` 且前根 `K ≥ D`，同时 `K > 20` |
| ⑤ | BB 中轨 | `close ≤ BB mid` |
| ⑥ | ST 只读观测 | 同多头，仅记录 |

全部判据取自已闭合 bar1（`candles[-2]`），指标经 `get_indicator()` 读取。`generate_signal` 返回 8 元组，第 8 项自报 5 条门禁（`adx_min` / `di_diff` / `price_bbi` / `stoch_cross` / `st_classic_3`），其中最后一条是观测位、恒 `pass_=True`。

## 出场逻辑

| 优先级 | 出场方式 | 触发条件 |
|---|---|---|
| 1 | 服务器硬止损 | `max(3.0×ATR, 30.0)` 从入场价，TP=0 |
| 2 | 分批止盈 | 已闭合 bar1 收盘达 `入场价 ± 2.0×ATR`（入场冻结）→ 平 50%；0.01 手不拆分 |
| 3 | 超买/超卖死叉止盈 | 曾触 BB 上/下轨（±3 点）+ Stoch K>80 死叉 / K<20 金叉 → 全平 |
| 4 | 趋势反转 | `close < BBI`（空头 `> BBI`）且 `bb_mid_direction` 向下/向上，连续 3 根闭合 bar → 全平 |
| 5 | BB 硬止损 | 收盘跌破 BB 下轨 / 突破上轨 → 全平（本版**启用**，与 M15 v2.3 不同） |
| 6 | 后置保本 | 已分批且收盘回到入场价 → 全平 |
| 7 | Trailing | 从 peak 回撤 `2.5×ATR`（未分批）/ `1.5×ATR`（已分批）→ 全平 |

`PROTECTION_BE_TRIGGER_ATR=0.0` 关闭引擎 tick 级保本（沿 v2.2 继承），保本由策略侧后置分支接管。ST 观测值**不参与**上表任何一条判定。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| ADX_MIN | 20 | M30 趋势市单门槛 |
| DI_GATE | 2 | ±DI 绝对差须严格大于该值 |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | 入场 K 边界 |
| PARTIAL_TP_ATR / FRAC | 2.0 / 0.5 | 分批止盈距离与比例 |
| TRAIL_ATR / PARTIAL_TRAIL_ATR | 2.5 / 1.5 | 未分批 / 分批后 trailing 倍数 |
| PARTIAL_BE_ENABLED | True | 分批后启用后置保本 |
| PROTECTION_BE_TRIGGER_ATR | 0.0 | 关闭引擎 tick 级保本 |
| EXIT_CONFIRM_BARS | 3 | 趋势反转连续确认根数 |
| BB_EXTREME_TOLERANCE | 3 | 触轨容差（点） |
| ST 观测倍数 | 3.0（固定） | 由 DataFactory 提供 `st_classic_os/ts/line` |

## 研究依据与回测说明

**本策略没有独立回测**——v1 相对 v2.2 交易逻辑零改动，观测门禁恒通过，理论成交完全一致。下表是 STQQE 研究对「ST 线替代 trailing」的结论，用于说明**为什么只做观测**，不是本策略的业绩：

| 研究项 | 结论 |
|---|---|
| 经典 2.0~6.0 倍 ST trailing，M15/H1 | 全倍数负贡献 |
| M30 3.0~4.0 倍 | 参数拟合反超（E6 3Y PF 1.626、E5 3Y 1.312），归因出场宽度效应 |
| M15 vs M30 | 不同向，FollowAve 双周期铁律不通过 |
| C−B 27 组对照 | 24 组负 / 27 组 PF 下降 |

> 注意：不要使用「经典 3.0 倍 PnL ≤ 0 零例外」作为论据——M30 有 7 个 cell 为正，该前提已被 QA 第二层复核推翻。

## 部署与契约

- `generate_signal()` 返回 8 元组；信号基于 bar1，禁止 `candles[-1]` / 实时 tick / 自算指标（E12）。
- 出场钩子：`check_partial_exit`、`check_ema20_exit`、`mark_extreme_entry`；出场状态落盘 `data/strategy_state/`（原子写 + 15s 节流 + 48h TTL + 50 票）。
- 指标来源遵循 DataFactory v19：EA/DF 直供优先、TA-Lib 兜底，同一根 bar 冻结为一份权威快照；ST 观测由 `_ta_only_indicators` 在新 bar 全量重算并冻结。
- 版本纪律：magic 661410 沿用，无 legacy magic；旧 `m30_followave`(661409) 已于 2026-11-05 退役停用。

## 已知限制

- 观察版不产生任何交易改进，占用一个运行槽位与持仓额度；价值在于积累 ST 实盘样本。
- ST 线用 TA-Lib ATR(10)，与 Pine RMA 口径存在差异（RSI/ATR 最多差 2.3 / 0.17 点），**不可直接用于精确移植或交易**。
- 与 `m15_followave` 同属 FollowAve 骨架，方向高度相关；注意同池仓位重叠。
- M30 的 ADX≥20 单门槛与 M15 双门槛不同，跨周期比较须分开看。

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v1.1 | 2026-11-09 | 维护修复：docstring 首行「v2.2 骨架」改为标明 v1.1，与 `STRATEGY_VERSION` 对齐（原 E11 ERROR）；magic / 入场 / 出场 / ST 观测 / 全部参数不变 |
| v1 | 2026-11-05 | 基于 STQQE 研究新增经典 3.0 倍 SuperTrend 只读观测，接替退役的 `m30_followave`(661409)；交易逻辑沿用 v2.2 骨架 |

---
name: m30_followave
magic: 661402
type: 趋势跟踪
version: v1.6
display: M30 FollowAve — Stoch+BBI+BB 趋势跟踪（带 Trailing + 分批止盈）
desc: M30 趋势跟踪，±DI 门禁 + Stoch 金叉/死叉 + BBI + BB 中轨 + 超买死叉止盈 + 3.0×ATR trailing + 分批止盈（v1.6 出场归因）
desc_en: M30 trend following, ±DI gate + Stoch golden/death cross + BBI + BB mid-band + overbought death-cross profit-taking + 3.0×ATR trailing + partial take-profit (v1.6 exit attribution)
display_en: M30 FollowAve — Stoch+BBI+BB Trend Following (with Trailing + Partial TP)
---

**适用周期：** M30
**当前版本：** v1.6（2026-09-27，出场归因修复——交易行为与 v1.5 相同；当前已下线待 P0 后评估重启）

## 入场逻辑
### 门禁（前置条件）
| # | 条件 | 说明 |
| --- | --- | --- |
| ① | \|+DI − -DI\| > 2 | 趋势方向明确（v1.4：5→2，放宽过紧的幅度门槛；方向判断不变） |
| ② | +DI > −DI = 多头，−DI > +DI = 空头 | 趋势方向 |
### 三层筛子（做多：+DI > −DI）
| 层 | 条件 | 说明 |
| --- | --- | --- |
| 第1层 | close > BBI | 价格在均线簇上方 |
| 第2层 | Stoch K > D（金叉）且 K < 80 | 动量向上，但未超买（v1.3：70→80，恢复 v1.0 原值） |
| 第3层 | close ≥ BB 中轨 | 价格在布林带中轨之上 |
### 三层筛子（做空：−DI > +DI）
| 层 | 条件 | 说明 |
| --- | --- | --- |
| 第1层 | close < BBI | 价格在均线簇下方 |
| 第2层 | Stoch K < D（死叉）且 K > 20 | 动量向下，但未超卖 |
| 第3层 | close ≤ BB 中轨 | 价格在布林带中轨之下 |
## 出场逻辑
### ⓪ 分批止盈（v1.5 新增，先于整仓出场检查）
- 引擎每轮出场前调策略钩子 `check_partial_exit`；触发时先平 **50%**，剩余仓位继续按下方规则管理。
- 触发条件：已闭合 bar1 收盘价达到 **入场价 ± 3.0×ATR**（ATR 在入场时冻结，`partial_atr`）。
- 每笔仅一次（`partial_done` 幂等守卫）；**持仓 < 0.01 手不拆分**（`PARTIAL_TP_MIN_LOTS=1`，0.01 手亦放行；引擎侧 `remain<0.01 → 全平` 兜底）。
- 依赖：引擎 v3 通用部分出场钩子 + PaperBridge v2 纸面部分平仓；全局开关 `partial_exit_enabled`（默认 True，应急刹车）。
### ① 超买死叉止盈（主动止盈，最高优先级）
| 方向 | 条件 | 说明 |
| --- | --- | --- |
| 做多 | 曾触 BB 上轨（high≥bb_top−3）+ Stoch K>80 死叉 | 超买后动量衰退即止盈 |
| 做空 | 曾触 BB 下轨（low≤bb_bot+3）+ Stoch K<20 金叉 | 超卖后动量回升即止盈 |
### ② 趋势反转止盈
| 方向 | 条件 | 说明 |
| --- | --- | --- |
| 做多 | close < BBI + bbi_dir=down，连续 3 根 | 趋势已反转（K 线级确认，v1.1） |
| 做空 | close > BBI + bbi_dir=up，连续 3 根 | 趋势已反转（K 线级确认，v1.1） |
### ③ BB 硬止损
| 方向 | 条件 | 说明 |
| --- | --- | --- |
| 做多 | close < BB 下轨 | 止损纯底 |
| 做空 | close > BB 上轨 | 止损纯底 |
### ④ Trailing Stop
| 方向 | 条件 | 说明 |
| --- | --- | --- |
| 做多 | close < peak − 3.0×ATR | 从最高点回撤锁利（v1.2：2.0→3.0，M30 回测优化） |
| 做空 | close > peak + 3.0×ATR | 从最低点反弹锁利（v1.2） |
### ⑤ 出场归因（v1.6，纯观测改动）
- 上述八个整仓出场分支（①~④ × 多空）触发时写入 `exit_detail`：`exit_type`（`stoch_cross_tp` / `trend_reversal` / `bb_hard_stop` / `trail_stop`）+ `side` + 关键数值 + `partial` 分批标记，引擎落库到 `trades.exit_detail`。
- `mark_extreme_entry` 入场时清空归因，防上一笔的旧值串到非策略出场（如订单 SL）。
- **交易行为零变化**——只增加观测数据。
## 回测结果
### v1.4 分批止盈对照（入场锁 v1.4，出场叠加分批，每笔记 1 条混合 PnL）
| 周期 | 分批前 | 分批后 | Top5 集中度 |
| --- | --- | --- | --- |
| M15 | +$1943 | +$1885（-3%） | 61% → 51% |
| M30 | +$1288 | +$1405（+9%） | 93% → 75% |
- 结论：几乎零代价显著降低利润集中度（去 Top5 后 M15 +768→+921，M30 +$90→+$354，合计 PnL +$59）。
- 实测排除：剩余仓收紧 trailing / 保本止损 / 1.0×ATR 平仓 / 1.5×ATR 平 50% 等候选。
### 历史基线（v1.3 时代，M30 Stoch5 + 确认3根 + DI门禁=5 + Trail=2.0×ATR）
| 指标 | 值 |
| --- | --- |
| 净 PnL | +$658 (+6.58%) |
| 交易笔数 | 304 |
| 胜率 | 37% |
| 盈亏比 | 2.20 |
## 参数说明
| 参数 | 取值 | 说明 |
| --- | --- | --- |
| TIMEFRAME | M30 | 主运行周期 |
| DI_GATE | 2 | ±DI 差值门禁（v1.4：5→2） |
| EXIT_CONFIRM_BARS | 3 | 趋势反转出场确认 K 线数 |
| TRAIL_ATR | 3.0 | 3.0×ATR trailing stop（v1.2 M30 优化） |
| PARTIAL_TP_ATR | 3.0 | 触及入场价 ±3.0×ATR（入场冻结）时部分止盈（v1.5） |
| PARTIAL_TP_FRAC | 0.50 | 部分止盈平仓比例 50%（v1.5） |
| PARTIAL_TP_MIN_LOTS | 1 | 持仓 ≥1×0.01 手即拆分（0.01 手放行，引擎 remain=0 兜底）（v1.5 后修正） |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | Stoch K 入场超买 / 超卖阈值（v1.3 恢复 80/20） |
| STOCH_EXIT_OVERBOUGHT / OVERSOLD | 80 / 20 | Stoch K 止盈超买 / 超卖阈值 |
| BB_EXTREME_TOLERANCE | 3 | 接近 BB 上/下轨多少点算"触碰过" |
| FIXED_LOTS | 0.01 | 固定手数 |
| MAX_SLIPPAGE | 30 | 最大滑点 |
## 数据源
- 全部指标从 DataFactory TA-Lib 读取（确认性指标只读已闭合 bar1，无 repaint）
- 依赖指标：`close`, `bbi`, `stoch_5_3_3`, `bb`, `bb_mid_direction`, `pdi`, `ndi`, `atr`
## 风控
- 固定 0.01 手（分批需 ≥0.01 手——0.01 手即放行；引擎 `remain<0.01 → 全平` 兜底，实际等效整仓出场）
- 3.0×ATR 宽止损兜底（Trailing stop 和 BB 硬止损是主要出场）
## 版本与变更日志
见文件内 `STRATEGY_CHANGELOG`（M15/M30 共用同一演进链，参数各自回测标定）：
- v1.6（2026-09-27）：出场归因修复——八分支补写 `exit_detail`（exit_type+side+数值+partial），入场清空防串值；交易行为零变化
- v1.5（2026-09-10）：分批止盈——bar1 收盘达入场价±3.0×ATR（入场冻结 ATR）先平 50%，剩余仓按原规则管理
- v1.4：DI_GATE 5→2（入场质量对照实验；v1.3 的 ADX 地板+Trailing 收紧候选被四窗口回测证伪回退）
- v1.3：Trailing 改用已完成 K 线极值（消除 repaint）
- v1.2：Trailing Stop 3.0×ATR（M30）、新增超买死叉止盈、出场优先级调整
- v1.1：K 线级出场确认、BBI 斜率启用、阈值 70/30 对称

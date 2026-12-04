---
name: m30_bb_deepreturn_optimized
magic: 661102
version: v4_hold_timeout
type: 反转
display: M30 BB Deep Return — 布林带深回归
desc: M30 布林带深度回归，评分制 BB+MFI 入场，三分支出场 + 非极端单 48 小时超时兜底
desc_en: M30 Bollinger deep reversion, score-based BB+MFI entry, three-branch exits + 48h timeout floor for non-extreme positions
display_en: M30 BB Deep Return — Bollinger Deep Reversion
---

**适用周期：** M30

## 入场逻辑
### 做多（超卖）
| # | 条件 | 说明 |
|---|---|---|
| 1 | close ≤ BB 下轨 | BB 触轨 +1 |
| 2 | MFI ≤ 30 | MFI 极端 +1 |
| 3 | BB 触下轨且 MFI ≤ 30 同时成立 | 超跌共振 +1 |
| 4 | 趋势指标为 UP（14 根前收盘比较） | 趋势同向 +1 |
| 5 | MFI 方向为 up 且触及下轨 | 拐头确认 +1 |
| 6 | ATR/close > 0.25% | 波动加分 +1 |
### 做空（超买）
| # | 条件 | 说明 |
|---|---|---|
| 1 | close ≥ BB 上轨 | BB 触轨 +1 |
| 2 | MFI ≥ 70 | MFI 极端 +1 |
| 3 | BB 触上轨且 MFI ≥ 70 同时成立 | 超买共振 +1 |
| 4 | 趋势指标为 DOWN（14 根前收盘比较） | 趋势同向 +1 |
| 5 | MFI 方向为 down 且触及上轨 | 拐头确认 +1 |
| 6 | ATR/close > 0.25% | 波动加分 +1 |
## 出场逻辑
| # | 条件 | 说明 |
|---|---|---|
| ① | 保本出场 | 走过 ≥0.3×ATR 盈利后回到成本附近 |
| ② | 极端单·弱反弹分支 | 0.5×带宽反弹止盈 / MFI 回超卖(买)线止盈 / 利润回撤止盈 50%（峰值 >$10 收紧至 35%） |
| ③ | 极端单·顺势分支 | BB 对侧轨止盈 / MFI 反转 15% 止盈 / ATR 追踪 1.5× 止盈 |
| ④ | 非极端单·超时强平 | 持仓超过 48 小时未离场则强制平仓（hold_timeout） |
| ⑤ | 硬止损 | 亏损超过 2.0×ATR(20) 强制平仓，对所有持仓兜底 |
## 风控
- 动态阈值拦截：ADX>25 趋势市顺势 2 分、逆势 4 分；ADX≤25 震荡市多空均 3 分
- BB 扩张顺势拦截：带宽比率 >1.05 且开口向上、价格在中轨上方且 MFI 非下行时禁空（镜像禁多）
- 盈利平仓冷却：盈利出场后同方向 900s 内不再开仓，冷却期内达标信号清零
- 保本延迟：入场后 3600s 内不激活保本出场，由硬止损兜底
- 非极端超时兜底：非极端入场持仓超过 48 小时强制平仓（exit_type=hold_timeout）；计时起点为出场跟踪状态建立时刻，引擎重启会重置计时
- 硬止损：亏损超过 2.0×ATR(20) 出场，对所有持仓兜底
- 最大持仓：5 单（STRATEGY_POOL 配置）
## 参数说明
| 参数 | 取值 | 说明 |
|---|---|---|
| mfi_oversold / mfi_overbought | 30 / 70 | MFI 超卖/超买阈值 |
| bb_period / bb_std | 20 / 2.0 | 布林带周期与标准差倍数 |
| adx_trend_threshold | 25 | ADX 趋势/震荡分界（趋势顺势2分/逆势4分，震荡3分） |
| atr_volatility_threshold | 0.0025 | ATR 波动率加分阈值（ATR/close > 0.25%） |
| p_trailing_atr_bull / p_trailing_atr_bear | 1.5 / 1.0 | BB 顺势 / 逆势分支的 ATR 移动止盈倍数 |
| p_hard_atr | 2.0 | 硬止损 ATR 倍数 |
| profit_drawdown_pct | 0.50 | BB 逆势分支利润回撤止盈比例（峰值 >$10 收紧至 35%） |
| mfi_reversal_pct | 15.0 | BB 顺势分支 MFI 反转止盈阈值（%） |
| bounce_bb_width | 0.5 | BB 逆势分支反弹目标 = 0.5 × 当前带宽 |
| _exit_cooldown_seconds | 900 | 盈利平仓后同方向冷却（秒） |
| breakeven_delay_seconds | 3600 | 保本出场延迟激活（秒） |
| hold_timeout_seconds | 172800 | 非极端持仓超时强平（秒，48 小时，v4 新增） |
## 数据源
- 依赖指标：`close`, `mfi`, `bb`, `atr_20`, `adx`, `pdi`, `ndi`, `trend`, `mfi_direction`, `bb_width_ratio`, `bb_width_direction`

---
name: timeprofit_ea
magic: 880203
type: 趋势
display: TimeProfit EA — H2趋势 + M5入场 + 整数关口箱体
desc: 原始 TimeProfitEA 移植，H2趋势判断，100美金整数关口箱体交易，ATR风控。v3.2 适配 DataFactory v12 H2 合成周期，趋势取数与原始 EA 等价
desc_en: Original TimeProfitEA port, H2 trend judgment, box trading at $100 round-number levels, ATR risk control. Trend data-source fixed in v3.1, trading normally again
display_en: TimeProfit EA — H2 Trend + M5 Entry + Round Number Box
---

**适用周期：** M5（主执行）+ H2 级趋势过滤（DataFactory v12 合成 H2 周期直供，见下）

## 原始出处
- **语言:** MQL5 (MT5) → Python 移植
- **作者:** caoruihua
- **说明:** 一个 H2 趋势 + M5 入场的整数关口箱体交易策略，核心文件为 `TimeProfitEA.mq5`，回测 188 笔交易，Profit Factor 2.03，胜率 38.3%。

## 版本历史
| 版本 | 日期 | 变更 |
| --- | --- | --- |
| v1_original | 2026-08-02 | 初始移植（magic 880202，legacy 保留） |
| v2 | 2026-08-19 | 入场增强：Pullback 回弹加 M5 EMA10 触碰确认；Breakout 加前一根收盘在关内判断。magic 880203 |
| v3 | 2026-09-11 | 🔴 修上线 23 天零开仓（第一层）：H2 缓存 DataFactory 不存在，回退 M5 ema_120/300 也不在指标白名单 → 趋势永远判不出。fail-loud：趋势取数失败打 warning |
| v3.1 | 2026-09-11 | 🔴 修第二层：M5 缓存仅 ~350 根，EMA300 warmup 不足永远 None。改用 **H1 ema_21/ema_50 近似 H2 EMA10/30**（H2 一根=2 根 H1，EMA10(H2)≈EMA20(H1)、EMA30(H2)≈EMA60(H1)，21/50 为白名单最接近键，方向判定等效）。H1 缓存 2000 根，取值稳定 |
| v3.2 | 2026-09-25 | 适配 DataFactory v12 H2 合成周期：`get_cache("H2")` 不再恒空。DataFactory 从 H1 K 线合成 H2 K 线并用 TA-Lib 计算 ema_10/ema_30，与原始 MQL5 EA `iMA(PERIOD_H2,10/30)` 等价。消除 v3.1 近似的精度差异（慢线差 10 根 EMA 导致趋势反转响应迟钝）。回退链保留 H1 ema_21/ema_50 兜底 |

## 评分因子
| # | 因子 | 得分 | 说明 |
| --- | --- | --- | --- |
| 1 | H2 趋势向上 | +1 | EMA10 > EMA30 且间距≥$1.0 |
| 2 | 回弹入场 | +1 | 价格从上方关口回弹到下方关口附近 |
| 3 | 突破入场 | +1 | 价格强势突破上方关口 |
| 1 | H2 趋势向下 | +1 | EMA10 < EMA30 且间距≥$1.0 |
| 2 | 回弹入场 | +1 | 价格从下方关口反弹到上方关口附近 |
| 3 | 突破入场 | +1 | 价格跌破下方关口 |

## 入场逻辑
### 趋势判断（H2 级，v3.2 实现路径）
- 原始设计：H2 EMA10/30。DataFactory v12 新增 H2 合成周期（从 H1 两两合并），策略直接取 `get_cache("H2")["ema_10"]` / `["ema_30"]`
- **v3.2 实际取数**：主路径 `get_cache("H2")` → TA-Lib 在合成 H2 K 线上算 ema_10/ema_30，与原始 MQL5 EA `iMA(PERIOD_H2,10/30)` 等价
- 回退链：`get_cache("H2")` → H1 `ema_21`/`ema_50`（v3.1 近似路径保留兜底）
- 回退链：`get_cache('H2')`（预留，当前恒无）→ H1 ema_21/ema_50 → 取不到打 warning（限一次）
- 最小趋势间距: $1.0 (避免盘整期)
- 趋势中性时不交易
### 整数关口箱体（100 美金间隔）
- XAUUSD 在 100 美金整数关口（如 4300, 4400, 4500...）存在明显的支撑/阻力
- 关口附近 ±$4 为禁入区（避免假突破）
- 回弹区域：距关口 $70 以内（趋势中的回弹）
- 突破入场：价格突破关口 $4 以上
- K 线方向需与趋势一致（可配置 `REQUIRE_CANDLE_DIRECTION`）
- 回弹方向和突破方向均需与 H2 趋势一致

## 出场逻辑
| # | 条件 | 说明 |
| --- | --- | --- |
| ① | 固定止损 | 3.0×ATR（最小 $5） |
| ② | 整数关口止盈 | 价格到达最近整数关口前 $3 止盈 |
| ③ | 最小止盈距离 | 止盈距离 < $10时跳过该信号 |

## 参数说明
| 参数 | 取值 | 说明 |
| --- | --- | --- |
| TIMEFRAME | M5 | 主运行周期（H2 级趋势经 H1 ema_21/ema_50 近似，v3.1） |
| TREND_FAST_EMA / TREND_SLOW_EMA | 10 / 30 | H2 趋势 EMA（v3.2 DataFactory v12 合成 H2 直供） |
| MIN_TREND_GAP_DOLLARS | 1.0 | 最小趋势 EMA 间距（美元） |
| M5_ENTRY_EMA | 10 | 回弹入场触碰确认均线（v2，DataFactory v9 白名单键） |
| M5_ENTRY_EMA_CONFIRM | True | v2：回弹入场需价格触碰 M5 EMA10 |
| REQUIRE_CANDLE_DIRECTION | True | M5 K 线方向需与趋势一致 |
| USE_PULLBACK_ENTRY / USE_BREAKOUT_ENTRY | True / True | 回弹入场 / 突破入场开关 |
| PULLBACK_DISTANCE | 70.0 | 回弹区域距关口边缘（美元） |
| LEVEL_STEP | 100.0 | 整数关口间隔（美元） |
| NO_TRADE_DISTANCE | 4.0 | 关口附近禁入距离（美元） |
| TP_BUFFER | 3.0 | 关口前止盈缓冲（美元） |
| MIN_TP_DISTANCE | 10.0 | 最小止盈距离（美元） |
| ATR_PERIOD | 14 | ATR 周期 |
| ATR_STOP_MULT | 3.0 | 止损 = ATR × 3.0 |
| MIN_STOP_DISTANCE | 5.0 | 最小止损距离（美元） |
| FIXED_LOTS | 0.01 | 固定手数（纸面模式由 paper_trading.lot_size 覆盖） |
| COOLDOWN_MINUTES | 10 | 任何平仓后冷却分钟数 |
| _exit_cooldown_seconds | 300 | 盈利平仓后同方向冷却（秒） |

## 风控
- 止损：3.0×ATR，最小 $5（MIN_STOP_DISTANCE）；无止盈倍数，整数关口前 $3（TP_BUFFER）止盈，止盈距离 < $10（MIN_TP_DISTANCE）时改用下一关口
- 冷却机制：任何平仓后 10 分钟禁开新仓（COOLDOWN_MINUTES）；盈利平仓后同方向 5 分钟（300 秒）禁重复开仓
- 关口禁入区：价格距任一整数关口 < $4（NO_TRADE_DISTANCE）不交易，避免假突破
- 持仓上限：纸面模式由 `paper_trading.max_positions`（当前 5）统一控制；策略池 `max_positions` 仅禁用语义（0=禁用）

## 特别规则
- 冷却期: 任何平仓后 10 分钟内不交易
- 盈利平仓冷却: 同方向 5 分钟内不重复开仓
- 数据源: 全部指标从 DataFactory TA-Lib 读取（禁策略内自算 talib/numpy）
- 纸面成交记账：桥内 SL/TP 平仓后由引擎补记通道入库（exit_reason=mt4_history），属正常路径

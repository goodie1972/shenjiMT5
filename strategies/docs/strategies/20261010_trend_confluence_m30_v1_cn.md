---
strategy: trend_confluence_m30
version: v1
magic: 661801
timeframe: M30
status: 入库留档（池内禁用）
date: 2026-10-10
author: goodie1972
---

# Trend Confluence M30 · v1

## 一句话

**5 因子 AND 门 · 严格顺势 · M30**。复现 6 月高胜策略（gold_auto_research v5、sanqing_h1 v7）的多因子 AND 门 + HTF 过滤 + 双重 ATR 出场哲学。

## 设计哲学（与 6 月高胜共识）

| 特征 | 6 月策略 | 本策略 |
|------|---------|--------|
| 入场 | 多因子 AND 门 | 5 因子 AND 门（更严） |
| 出场 | 双重 ATR（顺/逆分档）| 顺势 2.0×ATR / 逆势 1.0×ATR |
| 硬止损 | 顺势 3.0 / 逆势 2.0 | 顺势 4.0 / 逆势 2.0（略宽） |
| HTF 过滤 | H4 EMA50 方向 | H1 EMA50 方向 |
| 安全阀 | RSI + BB + 偏离 ×ATR | RSI + BB% + 偏离 3×ATR |
| 位置门 | 60 根 K 线 Position Gate | 40 根 K 线 Position Gate |
| 时间 | H1 | M30（反应快一倍） |

## 5 因子 AND 门（全部通过才触发）

| 门 | 指标 | BUY 条件 | SELL 条件 |
|----|------|---------|-----------|
| G1 TREND | EMA21/50 + 50 斜率 | EMA21 > EMA50 且 EMA50 连续上行 2 根 | EMA21 < EMA50 且 EMA50 连续下行 2 根 |
| G2 MOMENTUM | MACD + Stoch | MACD > signal 且 K > D | MACD < signal 且 K < D |
| G3 VOL | ADX + PDI/NDI | ADX > 22 且 PDI - NDI > 3 | ADX > 22 且 PDI - NDI < -3 |
| G4 SAFETY | RSI + BB% + 偏离 | RSI < 70 且 偏离 < 3×ATR 且 RSI < 65 | RSI > 30 且 偏离 > -3×ATR 且 RSI > 35 |
| G5 HTF | H1 EMA50 方向 | H1 close > H1 EMA50 | H1 close < H1 EMA50 |

## 出场四层

1. **保本**（继承 base `_check_breakeven_exit`，`breakeven_delay_seconds=1800`，前 30 分钟不激活）
2. **Profit Drawdown 25%**（继承 base `profit_drawdown_pct`）
3. **ATR Trailing**：顺势 2.0×ATR / 逆势 1.0×ATR（顺势让利润跑，逆势快跑）
4. **硬止损兜底**：顺势 4.0×ATR / 逆势 2.0×ATR

同向盈利出场后 **1 小时冷却**（M30 2 根）。

## 部署依赖

- **指标键**：`ema_21`, `ema_50`, `atr`, `adx`, `pdi`, `ndi`, `rsi_10`, `bb`, `price_position`, `macd`, `stoch_5_3_3`
- **序列接口**：`get_indicator_series("ema_50", 3)`（供 EMA50 斜率判定，需 indicator_snapshots 有历史）
- **HTF 数据**：H1 缓存（`services.data_factory.get_cache("H1")`）读取 H1 EMA50 与 H1 close

## 🔴 局限与已知偏差

1. **未跑 FollowAve 双周期验证**：与 ema_regime_m30 同款门槛（M30/M15 同变体同向为正），本版**必须先跑回测**才能进池。
2. **AND 门门槛高 → 样本量可能不足**：5 门全过 = 强过滤，日频信号可能只有 1~3 次，2 年窗口样本可能 <100 笔。
3. **顺势让利润跑的风险**：顺势 2.0×ATR trailing 在 V 型反转时会全部回吐（历史 6 月版也见过）。
4. **HTF 用 H1 而非 H4**：与 6 月 gold_auto_research v7 用 H4 略有差异，若回测显示 H4 更好应换回。
5. **RSI 10 vs RSI 14**：策略使用 RSI 10（响应快），但 base/DataFactory 默认暴露 RSI 14 → 本策略显式请求 `rsi_10`。

## 上线门槛（进池前必须满足）

- FollowAve：M30 与 M15 双周期同向 PF > 1 且 去 Top5 > 0
- 近 5 年窗口：夏普 ≥ 1.0、Calmar ≥ 0.5
- 去 Top5 后总盈亏仍 > 0（避免行情依赖）
- 全样本年度分布 ≥ 12/20 年为正

**当前状态**：策略池 `dashboard/runtime_config.json` 中未启用（enabled=false），需先跑回测通过再考虑入池。

## 版本纪律

任何参数改动须：
1. 升 `STRATEGY_VERSION` 并追加 `STRATEGY_CHANGELOG`
2. 新增 `STRATEGY_MAGIC`（不覆盖旧 magic）
3. 走 backup → batch-remove → 新文件名 → 写池 → 整进程重启 → 核验 `available`
4. 同步更新 `{name}_cn.md` 与 `{name}_en.md`

---

> ⚠️ 本策略为研究原型，未跑完上线门槛验证。所有参数、阈值、出场逻辑均在实盘前需通过 FollowAve 双周期回测校准。以上内容由 AI 基于公开信息整理生成，仅供参考，不构成任何投资建议或个股推荐。

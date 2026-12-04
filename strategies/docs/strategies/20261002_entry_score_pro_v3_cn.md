---
name: entry_score_pro_v3
magic: 661501
version: v3
type: 评分
display: Entry Score PRO v3 — 5因子加权评分（B档优化+full出场）
display_en: Entry Score PRO v3 — 5-Factor Weighted Scoring (B-Opt+Full Exit)
desc: M30 5因子加权评分系统 v3：B档sweep最优参数（score≥80、SL=0.8ATR、full出场体系保本+回吐止盈+分层trail），M30 PF 1.35/WR 68%
desc_en: M30 5-factor weighted scoring v3: B-sweep optimal params (score≥80, SL=0.8ATR, full exit with breakeven+profit-drawdown+layered trail), M30 PF 1.35/WR 68%
---

**适用周期：** M30（M15 同逻辑复刻结构性不可行，策略定位 M30-native）

## 评分因子（v2 不变）
| # | 因子 | 权重 | 说明 |
|---|---|---|---|
| ① | 结构 | 30% | bar1 收盘 > EMA50 加 25 分，ADX>25 且 +DI>-DI 再加 25 分 |
| ② | 临近 | 25% | 标准分形（K=2 已确认摆动，单侧独立生效）：距最近摆动低点 <1ATR → 80 分，<2ATR → 65 分，未找到 → 50 分 |
| ③ | 动量 | 15% | bar1 实体/范围比，阳线实体占比越大得分越高 |
| ④ | 波动 | 10% | 当前 ATR / 30 根前 ATR 在 0.8~1.3 之间 → 70 分（健康波动，多空同分） |
| ⑤ | 趋势 | 20% | bar1 收盘 > MA14 加 30 分，RSI>50 加 20 分 |
| ① | 结构 | 30% | bar1 收盘 < EMA50 加 25 分，ADX>25 且 -DI>+DI 再加 25 分 |
| ② | 临近 | 25% | 距最近摆动高点 <1ATR → 80 分，<2ATR → 65 分，未找到 → 50 分 |
| ③ | 动量 | 15% | bar1 实体/范围比，阴线实体占比越大得分越高 |
| ④ | 波动 | 10% | 当前 ATR / 30 根前 ATR 在 0.8~1.3 之间 → 70 分 |
| ⑤ | 趋势 | 20% | bar1 收盘 < MA14 加 30 分，RSI<50 加 20 分 |
**综合评分：** 加权平均（0-100），**ENTRY ≥80 触发**（B1：v2 的 75→80，sweep 全样本 PF 1.09→1.29），PRIME ≥80（=ENTRY，仅两档）。
## 入场验票（v2 不变）
| # | 模式 | 说明 |
|---|---|---|
| ① | band（默认） | 与打分方向对齐的回调带准入：BUY 要求 tick ∈ [下轨×1.005, 中轨×1.001]；SELL 要求 tick ∈ [中轨×0.999, 上轨×0.995] |
| ② | strict（v1 原行为） | 回测 A/B 对比用，实盘默认不启用 |
| ③ | bb 缺失 | 放行并打一次性 WARNING |
## 出场逻辑（B3 full 模式 — 核心变更）
| # | 条件 | 说明 |
|---|---|---|
| ① | 保本（breakeven） | 峰值≥0.3ATR 且当前盈利 0~0.05ATR → 落袋保本（防止小利单回吐到止损） |
| ② | 回吐止盈（profit_drawdown） | 当前盈利>0 且峰值>0.5ATR，cur/peak < (1-dd) → 落袋；dd=0.35(peak>$10 收紧) / 0.40(peak≤$10) |
| ③ | 分层 trail | peak>1.0ATR → trail 收紧至 0.8ATR（修 N1：trail 真能锁利润）；peak≤1.0ATR → 基础 trail 1.5ATR |
| ④ | 硬止损 | ±0.8ATR（B4：v2 的 0.55→0.8，84%单根波幅≥0.55A 噪声级 → 0.8A 抗噪） |
| ⑤ | 订单级 SL | ±0.8ATR（服务器侧触发，与④同值冗余兜底） |
| ⑥ | 订单级 TP | 3×SL（固定盈亏比 R:R=3:1） |
**出场判定顺序：** 保本 → 回吐止盈 → 分层 trail → 硬止损 → 订单SL → 订单TP
**v2 trail 数学缺陷修正（N1）：** v2 trail 在 peak-1.5A 触发，需 peak>0.95A 才抢在 SL 前 → trail 永远近保本。v3 分层 trail：peak>1.0A → trail 收紧至 0.8A → 真能锁住利润。
**出场结构对比（M30 全样本 path 模式）：**
| 版本 | hard_stop 占比 | profit_drawdown 占比 | trail_stop | breakeven | tp |
|---|---|---|---|---|---|
| v2(基线) | 49% | 0% | 11% | 0% | 13% |
| v3(优化) | 26% | 53% | 5% | 10% | 5% |
## 风控
- 方向优势：仅当该方向评分严格高于对手方向时触发信号
- 初始硬止损：入场价 ±0.8×ATR（B4：0.55→0.8）
- 保本：峰值≥0.3ATR 回吐到 0~0.05ATR
- 回吐止盈：峰值>0.5ATR 后回吐 35-40% 落袋
- 分层 trail：峰值>1.0ATR 后 trail 收紧至 0.8ATR
- 初始止盈：3×SL（固定盈亏比 R:R=3:1）
- 最大持仓：1 单（STRATEGY_POOL 配置）
- 信号确认：全部判定只用已闭合 bar1（无重绘）
## 参数说明
| 参数 | 取值 | 说明 |
|---|---|---|
| w_structure / w_proximity / w_momentum / w_volatility / w_trend | 30 / 25 / 15 / 10 / 20 | 5 因子加权权重（%） |
| score_entry / score_threshold | **80** | ENTRY 触发阈值（B1：v2 的 75→80） |
| score_prime | 80 | PRIME 等级阈值（=ENTRY，仅两档） |
| verify_mode | band | 验票模式（v2 不变） |
| verify_tol_mid / verify_tol_band | 0.001 / 0.005 | 验票中轨容差 / 带缘容差 |
| SWING_K / SWING_LOOKBACK | 2 / 60 | 分形确认左右根数 / 摆动扫描窗口 |
| sl_atr | **0.8** | 初始止损 = ±0.8×ATR（B4：v2 的 0.55→0.8） |
| trail_atr | 1.5 | 基础移动追踪倍数（peak≤1.0ATR 时用） |
| tp_mult | 3.0 | 初始止盈 = 3×SL |
| be_min_peak_atr | 0.3 | 保本激活的最小峰值（ATR 倍数） |
| be_max_cur_atr | 0.05 | 保本触发的当前盈利上界（ATR 倍数） |
| pdd_pct / pdd_tight_pct | 0.40 / 0.35 | 回吐比例（标准 / peak>$10 收紧） |
| pdd_min_peak_atr | 0.5 | 回吐止盈激活的最小峰值（ATR 倍数） |
| pdd_tight_peak | 10.0 | 回吐收紧阈值（价格单位 $） |
| full_trail_atr | 0.8 | peak>1.0ATR 时的收紧 trail 距离 |
| full_trail_peak_atr | 1.0 | trail 收紧激活的峰值阈值 |
## 回测门禁结果（B档sweep，2026-10-02）
| 口径 | v2 基线 | v3 最优 | 变化 |
|---|---|---|---|
| M30 全样本 path PF | 1.09 | **1.35** | +24% |
| M30 近3月 path PF | 0.78 | **1.20** | +54%（从亏转盈） |
| M30 WR | 28.8% | **68.1%** | +39pp |
| M15 全样本 path PF | 0.78 | 0.76 | FAIL（全参数域≤0.80） |
| M15 近3月 path PF | 0.78 | 0.76 | FAIL |
**四口径门禁：FAIL**（M30 双窗口 PASS ✅ / M15 双窗口 FAIL ❌）
**M30-only 门禁：PASS** → 纸面部署（M30 单 tf）
## 特别规则
- 来源：TradingView No-Repaint Entry Score Multi-Factor Confluence [LunqFX]（v1 引入）；v2 修复 repaint；v3 B档sweep最优参数+full出场体系
- v3 变更（2026-10-02，B档）：score_entry 75→80；sl_atr 0.55→0.8；check_ema20_exit 实现 full 出场体系（保本+回吐止盈+分层trail），修正 v2 trail 数学缺陷 N1
- SL=入场价 ±0.8ATR，TP=3×SL（固定盈亏比 R:R=3:1）
- 数据源：全部指标从 DataFactory TA-Lib 读取（bar1 口径）
- 命名说明：策略名 entry_score_pro_v3 与 v2 分池注册，magic 同为 661501（存量规则不变）
- M15 同逻辑复刻结构性不可行（全参数域 PF≤0.80），策略定位 M30-native

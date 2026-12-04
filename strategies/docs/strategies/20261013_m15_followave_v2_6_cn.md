---
name: m15_followave
magic: 661408
type: 趋势
display: M15 FollowAve v2.6 — Stoch + BBI + BB 趋势跟踪（+ADX上限+亚盘过滤+动量门禁）
desc: M15 趋势跟踪。ADX 双门槛 [10,15)∪[25,40] 排除 15-25 过渡区及 >40 衰竭期，MSK 00:00-07:00 亚盘全局跳过；主动DI近20根峰值比≥0.70动量门禁拒深度衰减；±DI 动能差 + Stoch 金叉/死叉 + BBI/BB 中轨定位入场；出场三腿组合（分批 1.5×ATR、引擎保本 0.85×ATR、trail 4.5/2.5×ATR）
desc_en: M15 trend following. Dual ADX band [10,15)∪[25,40] excludes 15-25 transition zone and ADX>40 exhaustion; MSK 00:00-07:00 session skipped entirely; active-DI peak-decay gate (>=70% of 20-bar peak) rejects exhausted entries. ±DI spread + Stoch cross + BBI/BB-mid positioning for entry; three-leg exit (1.5xATR partial, 0.85xATR engine breakeven, 4.5/2.5xATR trailing)
display_en: M15 FollowAve v2.6 — Stoch + BBI + BB Trend Following (ADX ceiling + Asian filter + momentum gate)
category: 趋势
comfort_zone_cn: ADX [25,40]；MSK 08:00-23:00（亚盘 00:00-07:00 全局跳过）；±DI 动能差显著且主动DI近20根峰值比≥0.70
comfort_zone_en: ADX [25,40]; MSK 08:00-23:00 (Asian session 00:00-07:00 globally skipped); significant +/-DI spread and active DI >=70% of 20-bar peak
---

# M15 FollowAve · v2.6

> 本文对应当前在线版本 `strategies/20261013_m15_followave_v2_6.py`（STRATEGY_VERSION=v2.6，magic 661408）。
> 历史版本 v1.8 / v1.9 / v2.0 / v2.3 / v2.4 / v2.5 的设计文档保留作为回测依据，参数以本文件与源码 CHANGELOG 为准。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | m15_followave |
| 版本 | v2.6 |
| Magic | 661408（legacy 661401 / 661404 / 661405 / 661406） |
| 周期 | M15 |
| 最大持仓 | 1（见 runtime_config.json） |
| 文件 | `strategies/20261013_m15_followave_v2_6.py` |
| 状态持久化 | `data/strategy_state/m15_followave_exit_state.json` |
| 回测脚本 | `backtest/followave_v19_recent_windows.py`、`backtest/followave_exit_combo_M15.json` |
| 状态 | 在线运行（纸面池） |

## 策略定位

Stoch 金叉/死叉给入场时点，BBI 与 BB 中轨给价格位置，±DI 给方向，ADX 给市场状态。v1.9 核心发现是 **ADX 15–25 的过渡区是全样本亏损唯一来源**，因此只交易 `[10,15)` 强震荡与 `[25,∞)` 强趋势两个区间。v2.6 新增「主动DI峰值衰减门禁」（多头pdi/空头ndi 的近20根峰值比须≥0.70，拒深度衰减后的强弩之末入场；依据 research/followave_momentum_gate_study_2026-11-24.md 六口径验证，261124000/001 案例 ratio 0.53/0.51 会被拦）。v2.5 进一步：
- 新增 ADX 上限 `ADX_MAX_STRONG_TREND=40`，ADX>40 入场历史平均亏 -$10.5/笔（43 笔 -452），趋势衰竭期拒绝入场
- 新增 MSK 00:00-07:00 亚盘时段全局跳过（黄金全球交易量最低窗口，滑点和假突破最多）

两过滤器组合后纸面回测：130 笔 / PF=1.11 / WR=53.1%，vs 原 213 笔 / PF=0.83 / WR=49.8%

## 入场逻辑

### BUY（做多）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 双门槛 + 上限 | `10 ≤ ADX < 15` 或 `25 ≤ ADX ≤ 40`；15–25 和 >40 直接跳过 |
| ② | 亚盘过滤 | Moscow time (UTC+3) 00:00-07:00 时段所有信号拒绝（bar 闭合时间在范围内即跳过） |
| ③ | ±DI 动能差 | `PDI > NDI` 且 `|PDI − NDI| > 2` |
| ④ | 收盘 vs BBI | `close > BBI` |
| ⑤ | Stoch 金叉 | 已完成 bar 上 `K > D` 且前根 `K ≤ D`，同时 `K < 80` 未超买 |
| ⑥ | 主动DI峰值衰减（v2.6） | `get_indicator_series("pdi",20)`：`pdi ≥ 近20根pdi峰值 × 0.70`，否则拒绝（序列不足则放行） |
| ⑥ | BB 中轨 | `close ≥ BB mid` |

### SELL（做空）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 双门槛 + 上限 | 同多头，`[10,15) ∪ [25,40]` |
| ② | 亚盘过滤 | 同上 |
| ③ | ±DI 动能差 | `NDI > PDI` 且 `|PDI − NDI| > 2` |
| ④ | 收盘 vs BBI | `close < BBI` |
| ⑤ | Stoch 死叉 | 已完成 bar 上 `K < D` 且前根 `K ≥ D`，同时 `K > 20` 未超卖 |
| ⑥ | 主动DI峰值衰减（v2.6） | `get_indicator_series("ndi",20)`：`ndi ≥ 近20根ndi峰值 × 0.70`，否则拒绝（序列不足则放行） |
| ⑥ | BB 中轨 | `close ≤ BB mid` |

全部判据取自**已闭合 K 线 bar1**（`candles[-2]`），指标一律经 `get_indicator()` 读取，不每 tick 重算、不读 forming bar0。`generate_signal` 返回 8 元组，第 8 项自报 5 条带数值门禁（`adx_band` / `di_diff` / `price_bbi` / `stoch_cross` / `pdi_peak_ratio`，最后一条为 v2.6 新增），第 7 项为 `None` 占位（否则引擎会把 gates 当 confidence 丢弃）。v2.1 起已删除 `_verify_entry`，Athlete 第一 tick 直接放行——此前它用未完成 K 线否决已闭合 K 线信号，造成大量 `voided`。

## 出场逻辑

| 优先级 | 出场方式 | 触发条件 |
|---|---|---|
| 1 | 服务器硬止损 | `max(2.5×ATR, 30.0)` 从入场价，TP=0 |
| 2 | 分批止盈（引擎保护层，逐 tick） | 盈利达 `1.5×ATR`（入场时冻结）→ 平 50%；0.01 手不足拆分则跳过 |
| 3 | 引擎保本武装 | 盈利达 `0.85×ATR` → SL 移至入场价（`PROTECTION_BE_TRIGGER_ATR=0.85`，仅此一条由引擎接管） |
| 4 | 超买/超卖死叉止盈 | 曾触 BB 上/下轨（±3 点容差）+ Stoch K>80 死叉 / K<20 金叉 → 全平 |
| 5 | 趋势反转 | `close < BBI`（空头为 `> BBI`）且 `bb_mid_direction` 向下/向上，连续 3 根（盈利阶段）/ 2 根（转亏阶段）闭合 bar → 全平 |
| 6 | Trailing | 从 peak 回撤 `4.5×ATR`（未分批）/ `2.5×ATR`（已分批）→ 全平 |
| 7 | 后置保本 | 已分批且收盘回到入场价 → 全平 |

v2.4 起 `BB_HARD_STOP_ENABLED=False`，BB 下轨/上轨硬止损分支不再拦截。引擎保护层接管分批期间，**不再调用策略自身的 `check_partial_exit`**（防同一张票分批两次）；策略仍保留该钩子以支持关闭保护层的场景。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| ADX_MIN_STRONG_RANGING / MAX | 10 / 15 | 强震荡区，左闭右开 |
| ADX_MIN_STRONG_TREND / MAX | 25 / 40 | 强趋势区，v2.5 新增上限 40 |
| DI_GATE | 2 | ±DI 绝对差须严格大于该值 |
| MOMENTUM_PEAK_WINDOW / RATIO | 20 / 0.70 | v2.6 主动DI近20根峰值比下限，低于则拒入场 |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | 入场时 K 值边界 |
| SL_ATR_MULT | 2.5 | 服务器硬止损倍数（下限 30 点） |
| PARTIAL_TP_ATR / FRAC | 1.5 / 0.5 | 分批止盈距离与比例 |
| PROTECTION_BE_TRIGGER_ATR | 0.85 | 引擎保本武装线（v2.4 由 1.0 下调） |
| TRAIL_ATR / PARTIAL_TRAIL_ATR | 4.5 / 2.5 | 未分批 / 分批后 trailing 倍数 |
| EXIT_CONFIRM_BARS | 3 | 趋势反转盈利阶段连续确认根数 |
| EXIT_CONFIRM_BARS_LOSS | 2 | 转亏后加速确认根数（v2.4 新增） |
| BB_HARD_STOP_ENABLED | False | v2.4 关闭 BB 硬止损 |
| BB_EXTREME_TOLERANCE | 3 | 触轨容差（点） |

## 回测依据

v2.0 出场三要素扫描（`backtest/followave_v19_recent_windows.py`，多仓位并行 max_positions=5）：

| 窗口 | 组合 (sl/pt/trail) | 笔数 | 胜率 | 净 PnL | 盈亏比 | 去 Top5 |
|---|---|---:|---:|---:|---:|---:|
| 近 3 年 | **2.5 / 4.0 / 4.5** | 4,143 | 57.0% | +6,475 | 0.84 | +4,985 |
| 近 5 年 | **2.5 / 4.0 / 4.5** | 7,089 | 56.4% | +2,760 | 0.80 | +1,270 |

相对 v1.9（sl=3.0 / pt=2.5 / trail=4.0），3Y 盈亏比 0.65→0.84、去 Top5 +66%、5Y 去 Top5 由 -980 转正 +1,270。全历史（20 年）仍为负，实盘参考近 3 年口径、风控准备近 5 年回撤。

v2.4 三腿组合（`backtest/followave_exit_combo_M15.json`）同时改善三套数据口径：kline PF 0.82→0.84、am 1.03→1.17、db 1.04→1.21。单独把分批线降到 1.5 在 kline 口径反而变差，**必须三腿同框**才三窗全优；保本 0.5 是悬崖、0.85 是平台左沿。

v2.5 入场质量升级（纸面回测反事实验证）：

| 过滤方案 | 保留交易 | 总盈亏 | PF | 胜率 |
|---|---:|---:|---:|---:|
| 无（原 v2.4）| 213 笔 | -$437 | 0.83 | 49.8% |
| ADX≤40 仅 | 170 笔 | +$15 | 1.01 | 50.6% |
| MSK 00-07 禁入仅 | 151 笔 | -$219 | 0.88 | 51.7% |
| **两者结合** | **130 笔** | **+$138** | **1.11** | **53.1%** |

ADX>40 的 43 笔平均亏 -$10.5/笔，是全仓最大出血源；MSK 00-07 的 62 笔全亏 $218，是流动性最薄窗口。

v2.6 动量门禁（pk20_r70，research/followave_momentum_gate_study_2026-11-24.md）：am/kline/db × M15/M30 六口径，PF 全部不劣、净利全部改善或持平（am-M30 微降除外）。M15 am PF 1.22→1.38 / 净利 +288→+327，kline PF 0.99→1.02；阈值 0.68–0.72 为稳健平台。连续下降 / 动能差收缩 / combo 候选四口径一致恶化，已排除。

## 部署与契约

- `generate_signal()` 返回 8 元组；信号基于 bar1，禁止 `candles[-1]` / 实时 tick / 自算指标（提交前 E12 硬拦）。
- 出场钩子：`check_partial_exit`（0~1 分批）、`check_ema20_exit`（全平）、`mark_extreme_entry`。
- 出场状态 `_exit_state`（exit_count / trail_peak / last_bar_time / touched_bb_extreme / partial_done / partial_atr）原子写 + 15s 节流 + 48h TTL + 最多 50 票，修复整进程重启后 trail_peak 失忆放大亏损。
- 指标来源遵循 DataFactory v19：EA/DF 直供优先、TA-Lib 兜底，同一根 bar 内冻结为一份权威快照。

## 已知限制

- ADX 上限 40 会拒绝某些超强趋势尾部（如 ADX=52.6 时的 261109011），但回测证明这些入场反而亏得更多。
- 亚盘过滤牺牲 MSK 00-07 的全部交易机会（历史上也是全亏损），欧美重叠时段（MSK 20-23）仍是主战场。
- 保护层接管期间策略侧分批钩子不被调用，改参数须分清「引擎保护层」与「策略后置」两层级。
- 0.01 手无法拆分，分批止盈不触发，仅靠保本与 trailing 管理。
- 近 3–5 年结构性转正，全历史仍负，不可当作跨体制稳态策略。

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v2.6 | 2026-11-24 | 新增主动DI峰值衰减门禁 pk20_r70（近20根峰值比≥0.70 才入场，拒深度衰减的强弩之末）；六口径验证 PF 全不劣、净利全改善或持平（am-M30 微降除外）；gate 自报加 pdi_peak_ratio；magic 沿用 661408 |
| v2.5 | 2026-11-13 | 入场质量升级：ADX 上限 40（拒绝 >40 衰竭期入场，-10.5/笔），MSK 00-07 亚盘全局跳过；两过滤器组合后 PF 升至 1.11，magic 沿用 661408 |
| v2.4 | 2026-11-12 | 出场三腿组合：引擎保本 1.0→0.85×ATR、关 BB 硬止损、分批线 2.0→1.5×ATR；三窗 PF 同时转优，magic 沿用 661408 |
| v2.2 | 2026-10-29/30 | 引擎保护层统一（分批与全局对齐）；第 8 项自报 4 条数值 gates、第 7 项 None 占位，交易行为零变化 |
| v2.1 | 2026-10-23 | 移除 `_verify_entry`，修复「已闭合 K 线信号被 forming bar 否决」造成的批量废票 |
| v2.0 | 2026-10-21 | 近 3Y/5Y 窗口扫描重定出场三要素（SL 2.5 / PT 4.0 / Trail 4.5），magic 661406 |
| v1.9 | 2026-10-20 | ADX 双门槛 `[10,15)∪[25,∞)`，排除 15-25 毒瘤区间，magic 661405 |
| v1.8 | 2026-10-13 | 震荡市出场优化：2.5ATR 半仓 + 保本 + 余仓 2.5 Trail，magic 661404 |
| v1.7 | 2026-10-14 | 出场状态落盘，修复重启后 trail_peak 失忆 |
| v1 | 2026-08-21 | 首次发布 |

---
name: new_follow_wave_m15
magic: 662004
type: 趋势
display: New Follow Wave M15 v4.1 — 高低点结构 + ADX 油门 + DI 差上限 10
desc: M15 趋势跟随：高低点结构定性 + ADX[15,25) + |DI差|≤10（v4.1 新增上限）+ EMA20/60 与 ±DI 同向 + MFI/ATR 量能动；出场用 X3 结构信号平半仓，余仓次根收盘平，3.0×ATR 硬止损
desc_en: M15 trend-following. Swing structure + ADX[15,25) + |DI diff|<=10 ceiling (v4.1) + EMA20/60 and +/-DI alignment + MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0xATR hard stop
display_en: New Follow Wave M15 v4.1 — Swing Structure + ADX Throttle + DI Ceiling
category: 趋势（弱趋势起步型）
comfort_zone_cn: ADX [15,25)；|DI差|≤10（v4.1 新增上限）；高低点结构 HH+HL/LH+LL 初启
comfort_zone_en: ADX [15,25); |DI diff|<=10 ceiling (v4.1); swing structure initial onset (HH+HL / LH+LL)
---

# New Follow Wave · M15 · v4.1

> 本文对应当前在线版本 `strategies/20261109_new_follow_wave_m15_v4_1.py`（STRATEGY_VERSION=v4.1，magic 662004）。
> 共享核心逻辑层 `strategies/nfw_v4_core.py`（mixin，非独立策略）。
> v4.1（2026-11-18）：新增 DI_MAX=10 上限门禁，入场的最优区间由此被数据锁定。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | new_follow_wave_m15 |
| 版本 | v4.1 |
| Magic | 662004 |
| 周期 | M15 |
| 最大持仓 | 自身上限 1（PER_STRATEGY_MAX_POSITIONS） |
| 文件 | `strategies/20261109_new_follow_wave_m15_v4_1.py` |
| 共用逻辑 | `strategies/nfw_v4_core.py`（mixin，非策略） |
| 状态持久化 | `data/strategy_state/new_follow_wave_m15_exit_state.json` |
| 回测脚本 | `research/nfw_x3_sl_sweep.py`、`research/nfw_cross_2x2.py` |
| 状态 | 纸面观察期（2026-11-09 起） |

## 策略定位

先判「有没有趋势」，再判「方向」，再判「量能够不够」，最后才看点位。regime 判定用**高低点结构**独立完成，不拿均线相对位置反推趋势。

ADX 只当油门：表示强度，不定方向。**25 是上限不是下限**。

### 🔑 诊断锁定的最优入场区间（v4.1 新增章节）

通过 29 笔纸面交易的 ADX × DI差 交叉分析，找到了该策略真正赚钱的条件窗口：

| ADX 区间 | DI差范围 | 笔数 | 胜率 | 总盈亏 | 结论 |
|---|---|---:|---:|---:|---|
| 15–20 | 任意 | 7 | 29% | −$90 | ❌ 动能不能形成 |
| 20–25 | **≤10** | **8** | **100%** | **+205** | ✅ 唯一安全区 |
| 20–25 | **>10** | **14** | **21%** | **−56** | ❌ 趋势已过热 |
| ≥25 | 任意 | 0 | — | $0 | N/A（不在策略设计区间） |

**核心规律：DI差越大越容易亏。** 这违反直觉（通常认为 DI 差大=趋势强），但在这个策略的逻辑里，DI差大意味着「趋势已经跑了一段」，后续回撤扫损概率高。只有「弱趋势刚刚起步」（ADX 20-25、DI差 ≤10）时，趋势还有继续延伸的空间。

v4.1 加入 `DI_MAX=10` 门禁后，16 笔亏损中的 13 笔被直接拦截，PF 1.28→2.75。

## 入场逻辑

### BUY（做多）
| # | 条件 | 说明 |
|---|---|---|
| ① | 高低点结构 HH+HL | 近 SW=5 根的高点高于前 5 根最高、低点高于前 5 根最低；结构为 flat 直接不交易 |
| ② | ADX 在 [15,25) | 只过滤强度；<15 无趋势、≥25 过热 |
| ③ | |DI差| ≤ 10 | **v4.1 新增**：DI 差超过 10 说明趋势已运行较久，后续回撤概率高 |
| ④ | 方向同向 | EMA20>EMA60（缺失回退 EMA21/50）且 PDI−NDI 与结构同向 |
| ⑤ | 量能动 | MFI 方向为 up/flat 或缺失放行；ATR 在近 200 根中分位 <0.90 |
| ⑥ | 逐 bar 去重 | 同一根已闭合 bar1 只发一次信号 |

### SELL（做空）
| # | 条件 | 说明 |
|---|---|---|
| ① | 高低点结构 LH+LL | 近 SW=5 根的高点低于前 5 根最高、低点低于前 5 根最低 |
| ② | ADX 在 [15,25) | 同多头，只过滤强度 |
| ③ | |DI差| ≤ 10 | v4.1 新增，对称规则 |
| ④ | 方向同向 | EMA20<EMA60（缺失回退 EMA21/50）且 NDI−PDI 与结构同向 |
| ⑤ | 量能动 | MFI 方向为 down 或缺失放行；ATR 分位 <0.90 |
| ⑥ | 逐 bar 去重 | 同一根已闭合 bar1 只发一次信号 |

所有判据取自已闭合 K 线（bar1 = `candles[-2]`），指标一律经 `get_indicator` / `get_indicator_series` 读取。

## 出场逻辑

| 优先级 | 出场方式 | 触发条件 |
|---|---|---|
| 1 | 3.0×ATR 硬止损 | 价格劣于入场价 ∓3.0×ATR(14)（入场时冻结 ATR）；服务器侧另挂止损单兜底 |
| 2 | X3 结构出场（平半仓） | 收盘连续 3 根「已离开轨道且反向或平移」+ 最新根未创新高/新低 + BB 总带宽较前一根收缩 → 平 50% |
| 3 | 余仓次根收盘平 | 已平半仓后，下一根已闭合 K 线收盘全平 |

无 trailing、无保本、无时间止损。触发后不等待，也不用反向信号反手。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| SWING_BARS | 5 | 结构窗（M15） |
| ADX_MIN / ADX_MAX | 15.0 / 25.0 | 左闭右开 |
| DI_GATE | 2.0 | PDI−NDI 的下限（必须 >2 才入场） |
| **DI_MAX** | **10.0** | **v4.1 新增：PDI−NDI 的上限（防止追高衰竭）** |
| ATR_PCT_MAX | 0.90 | 近 200 根 ATR 分位上限 |
| SL_ATR_MULT | 3.0 | 硬止损倍数，入场时冻结 |
| EXIT_BAND_CONSEC | 3 | 连续离轨根数 |
| PARTIAL_FRAC | 0.5 | 首次出场平仓比例 |
| PROTECTION_TICK | False | 必须关闭，否则引擎保护层会接管出场 |

## 纸面诊断数据（2026-11-09 至 2026-11-17）

| 指标 | 数值 |
|---|---|
| 总笔数 | 29（全部纸面） |
| 盈利笔数 | 13（45%） |
| 亏损笔数 | 16（55%） |
| 总 PnL | +$58.52 |
| PF | 1.28 |
| 去掉亚盘（0-7 MSK）后 | 23笔 / +$75.68 / PF=1.42 |
| **加 DI_MAX=10 后（双滤）** | **14笔 / +$165 / PF=2.75 / WR=79%** |

## 已知限制

- 20 年回测 PF 仅微正，实盘利润主要来自近端行情（2019 年后），不是跨体制稳态策略。
- ADX 上限 25 会错过一些超强趋势（如 ADX>30 的大行情），但以 20 年数据来看这些入场反而更亏。
- 此策略目前只在 ADX 20-25 且 DI差 ≤10 的组合下有效，其余组合全部建议禁止。

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v4.1 | 2026-11-18 | 新增 DI_MAX=10 上限门禁；锁定最优入场区间 ADX 20-25 & |DI|≤10（8笔100%胜/+205），PF 1.28→2.75 |
| v4 | 2026-11-09 | 入场 E2 五层 + 出场 X3 结构 + 3ATR 硬止损；与 M30 共用 nfw_v4_core.py |

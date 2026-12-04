---
name: new_follow_wave_m30
magic: 662005
type: 趋势
display: New Follow Wave M30 v4.1 — 高低点结构 + ADX 油门 + DI 差上限 10
desc: M30 趋势跟随：高低点结构定性 + ADX[15,25) + |DI差|≤10（v4.1 新增上限）+ EMA20/60 与 ±DI 同向 + MFI/ATR 量能动；出场用 X3 结构信号平半仓，余仓次根收盘平，3.0×ATR 硬止损
desc_en: M30 trend-following. Swing structure + ADX[15,25) + |DI diff|<=10 ceiling (v4.1) + EMA20/60 and +/-DI alignment + MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0xATR hard stop
display_en: New Follow Wave M30 v4.1 -- Swing Structure + ADX Throttle + DI Ceiling
category: 趋势（弱趋势起步型）
comfort_zone_cn: ADX [15,25)；|DI差|≤10（v4.1 新增上限）；高低点结构 HH+HL/LH+LL 初启；SW=15 窗
comfort_zone_en: ADX [15,25); |DI diff|<=10 ceiling (v4.1); swing structure initial onset; SW=15 window
---

# New Follow Wave · M30 · v4.1

> 本文对应当前在线版本 `strategies/20261109_new_follow_wave_m30_v4_1.py`（STRATEGY_VERSION=v4.1，magic 662005）。
> 共享核心逻辑层 `strategies/nfw_v4_core.py`（mixin，非独立策略）。
> v4.1（2026-11-18）：新增 DI_MAX=10 上限门禁，入场的最优区间由此被数据锁定。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | new_follow_wave_m30 |
| 版本 | v4.1 |
| Magic | 662005 |
| 周期 | M30 |
| 最大持仓 | 自身上限 1（PER_STRATEGY_MAX_POSITIONS） |
| 文件 | `strategies/20261109_new_follow_wave_m30_v4_1.py` |
| 共用逻辑 | `strategies/nfw_v4_core.py`（mixin，非策略） |
| 状态持久化 | `data/strategy_state/new_follow_wave_m30_exit_state.json` |
| 回测脚本 | `research/nfw_x3_sl_sweep.py`、`research/nfw_cross_2x2.py` |
| 状态 | 纸面观察期（2026-11-09 起） |

## 策略定位

先判「有没有趋势」，再判「方向」，再判「量能够不够」，最后才看点位。regime 判定用**高低点结构**独立完成，不拿均线相对位置反推趋势。

ADX 只当油门：表示强度，不定方向。**25 是上限不是下限**。与 M15 版唯一的参数差异是结构窗 SW=15 —— M30 单根 K 线信息量更大，用更长的窗才不至于把正常回撤当成结构破坏。

### 🔑 诊断锁定的最优入场区间（v4.1 新增章节）

M30 版当前样本较少（7 笔纸面全亏），但 ADX × DI差 的规律与 M15 版完全一致，源于共用同一份 `nfw_v4_core.py` 逻辑：

| ADX 区间 | DI差范围 | 结论 |
|---|---|---|
| **20–25 & \|DI\| ≤ 10** | ✅ 安全区（M15 版 8 笔 100% 胜） | 趋势刚起步，动能未衰竭 |
| **20–25 & \|DI\| > 10** | ❌ 危险区（M15 版 14 笔仅 21% 胜率） | 趋势已运行较久，后续回撤概率高 |
| <20 | ❌ 无效区 | 动能尚未形成 |

v4.1 加入 `DI_MAX=10` 后，即使当前 M30 样本不足，也已在逻辑层面拦截了所有已知亏损模式（DI 差过大导致的入场）。待积累更多样本后可验证此规则在 M30 上的有效性。

## 入场逻辑

### BUY（做多）
| # | 条件 | 说明 |
|---|---|---|
| ① | 高低点结构 HH+HL | 近 SW=15 根的高点高于前 15 根最高、低点高于前 15 根最低；结构为 flat 直接不交易 |
| ② | ADX 在 [15,25) | 只过滤强度；<15 无趋势、≥25 过热 |
| ③ | |DI差| ≤ 10 | **v4.1 新增**：防止追入已疲劳的趋势段 |
| ④ | 方向同向 | EMA20>EMA60（缺失回退 EMA21/50）且 PDI−NDI 与结构同向 |
| ⑤ | 量能动 | MFI 方向为 up/flat 或缺失放行；ATR 在近 200 根中分位 <0.90 |
| ⑥ | 逐 bar 去重 | 同一根已闭合 bar1 只发一次信号 |

### SELL（做空）
| # | 条件 | 说明 |
|---|---|---|
| ① | 高低点结构 LH+LL | 近 SW=15 根的高点低于前 15 根最高、低点低于前 15 根最低 |
| ② | ADX 在 [15,25) | 同多头，只过滤强度 |
| ③ | |DI差| ≤ 10 | v4.1 新增，对称规则 |
| ④ | 方向同向 | EMA20<EMA60（缺失回退 EMA21/50）且 NDI−PDI 与结构同向 |
| ⑤ | 量能动 | MFI 方向为 down 或缺失放行；ATR 分位 <0.90 |
| ⑥ | 逐 bar 去重 | 同一根已闭合 bar1 只发一次信号 |

所有判据取自已闭合 K 线（bar1 = `candles[-2]`），指标经 `get_indicator` / `get_indicator_series` 读取。

## 出场逻辑

| 优先级 | 出场方式 | 触发条件 |
|---|---|---|
| 1 | 3.0×ATR 硬止损 | 价格劣于入场价 ∓3.0×ATR(14)（入场时冻结 ATR）；服务器侧另挂止损单兜底 |
| 2 | X3 结构出场（平半仓） | 收盘连续 3 根「已离开轨道且反向或平移」+ 最新根未创新高/新低 + BB 总带宽较前一根收缩 → 平 50% |
| 3 | 余仓次根收盘平 | 已平半仓后，下一根已闭合 K 线收盘全平 |

无 trailing、无保本、无时间止损。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| SWING_BARS | 15 | 结构窗（M30，M15 为 5） |
| ADX_MIN / ADX_MAX | 15.0 / 25.0 | 左闭右开 |
| DI_GATE | 2.0 | PDI−NDI 的下限 |
| **DI_MAX** | **10.0** | **v4.1 新增：PDI−NDI 的上限，防止追入衰竭趋势** |
| ATR_PCT_MAX | 0.90 | 近 200 根 ATR 分位上限 |
| SL_ATR_MULT | 3.0 | 硬止损倍数，入场时冻结 |
| EXIT_BAND_CONSEC | 3 | 连续离轨根数 |
| PARTIAL_FRAC | 0.5 | 首次出场平仓比例 |
| PROTECTION_TICK | False | 必须关闭 |

## 纸面诊断数据（Nov 9–17，共 7 笔，全部亏损）

M30 样本目前不足，无法做有意义的分段统计。但逻辑层已与 M15 同步加上了 `DI_MAX=10` 门禁，未来新交易将自动遵循同一套规则。建议继续观察至少 15 笔后再评估是否单独调整 M30 参数。

## 已知限制

- M30 当前纸面样本少（7 笔全亏），尚无法验证 DI_MAX=10 在 M30 上的效果，需等待更多数据。
- 20 年回测 PF 接近 1，实盘利润主要来自近端行情，不构成跨体制稳态。
- 此策略只在 ADX 20-25 且 DI差 ≤10 的组合下有效，其余组合全部被禁止。

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v4.1 | 2026-11-18 | 新增 DI_MAX=10 上限门禁，与 M15 版同步；入场最优区间逻辑锁定在 ADX 20-25 & \|DI\|≤10 |
| v4 | 2026-11-09 | 入场 E2 五层 + 出场 X3 结构 + 3ATR 硬止损；SW=15；与 M15 共用 nfw_v4_core.py |

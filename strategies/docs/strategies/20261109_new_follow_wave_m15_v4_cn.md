---
name: new_follow_wave_m15
magic: 662004
type: 趋势
display: New Follow Wave M15 — 高低点结构 + ADX 油门 + X3 结构出场
desc: M15 趋势跟随：高低点结构定性 + ADX[15,25) + EMA20/60 与 ±DI 同向 + MFI/ATR 量能动；出场用 X3 结构信号平半仓，余仓次根收盘平，3.0×ATR 硬止损
desc_en: M15 trend-following. Regime by swing structure, ADX[15,25), EMA20/60 and ±DI alignment, MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0×ATR hard stop
display_en: New Follow Wave M15 — Swing Structure + ADX Throttle + X3 Structural Exit
---

# New Follow Wave · M15 · v4

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | new_follow_wave_m15 |
| 版本 | v4 |
| Magic | 662004 |
| 周期 | M15 |
| 最大持仓 | 自身上限 1（PER_STRATEGY_MAX_POSITIONS） |
| 文件 | `strategies/20261109_new_follow_wave_m15_v4.py` |
| 共用逻辑 | `strategies/nfw_v4_core.py`（mixin，非策略） |
| 状态持久化 | `data/strategy_state/new_follow_wave_m15_exit_state.json` |
| 回测脚本 | `research/nfw_x3_sl_sweep.py`、`research/nfw_cross_2x2.py` |
| 状态 | 纸面观察期（2026-11-09 起一周） |

## 策略定位

先判「有没有趋势」，再判「方向」，再判「量能够不够」，最后才看点位。regime 判定用**高低点结构**独立完成，不拿均线相对位置反推趋势（`ema20>ema60` 只在趋势市里代表多头，不能用来判定趋势市）。

ADX 只当油门：表示强度，不定方向。**25 是上限不是下限** —— 20 年数据裁决，`[15,25)` 区间的表现优于 `[25,∞)`。

## 入场逻辑

### BUY（做多）
| # | 条件 | 说明 |
|---|---|---|
| ① | 高低点结构 HH+HL | 近 SW=5 根的高点高于前 5 根最高、低点高于前 5 根最低；结构为 flat 直接不交易 |
| ② | ADX 在 [15,25) | 只过滤强度；<15 无趋势、≥25 过热（25 为上限，20 年数据裁决） |
| ③ | 方向同向 | EMA20>EMA60（缺失回退 EMA21/50）且 PDI−NDI>2.0，两者都必须与①同向 |
| ④ | 量能动 | MFI 方向为 up/flat 或缺失放行；ATR 在近 200 根中分位 <0.90 |
| ⑤ | 逐 bar 去重 | 同一根已闭合 bar1 只发一次信号 |

### SELL（做空）
| # | 条件 | 说明 |
|---|---|---|
| ① | 高低点结构 LH+LL | 近 SW=5 根的高点低于前 5 根最高、低点低于前 5 根最低 |
| ② | ADX 在 [15,25) | 同多头，只过滤强度 |
| ③ | 方向同向 | EMA20<EMA60（缺失回退 EMA21/50）且 NDI−PDI>2.0，两者都必须与①同向 |
| ④ | 量能动 | MFI 方向为 down 或缺失放行；ATR 分位 <0.90 |
| ⑤ | 逐 bar 去重 | 同一根已闭合 bar1 只发一次信号 |

所有判据取自已闭合 K 线（bar1 = `candles[-2]`），指标一律经 `get_indicator` / `get_indicator_series` 读取，不每 tick 重算。

## 出场逻辑

| 优先级 | 出场方式 | 触发条件 |
|---|---|---|
| 1 | 3.0×ATR 硬止损 | 价格劣于入场价 ∓3.0×ATR(14)（入场时冻结 ATR）；服务器侧另挂止损单兜底 |
| 2 | X3 结构出场（平半仓） | 收盘连续 3 根「已离开轨道且反向或平移」+ 最新根未创新高/新低 + BB 总带宽较前一根收缩 → 平 50% |
| 3 | 余仓次根收盘平 | 已平半仓后，下一根已闭合 K 线收盘全平（与回测 pending 语义同构） |

无 trailing、无保本、无时间止损。触发后不等待，也不用反向信号反手。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| SWING_BARS | 5 | 结构窗（M15） |
| ADX_MIN / ADX_MAX | 15.0 / 25.0 | 左闭右开 |
| DI_GATE | 2.0 | PDI−NDI 的最小差值 |
| ATR_PCT_MAX | 0.90 | 近 200 根 ATR 分位上限 |
| SL_ATR_MULT | 3.0 | 硬止损倍数，入场时冻结 |
| EXIT_BAND_CONSEC | 3 | 连续离轨根数 |
| PARTIAL_FRAC | 0.5 | 首次出场平仓比例 |
| PROTECTION_TICK | False | 必须关闭，否则引擎保护层会接管出场 |

## 回测基准

单仓（max_pos=1）、bar1 只读、价格 round 2 位、分批全记账、不扣成本。

| 窗口 | PF | 净利 | 备注 |
|---|---|---|---|
| 1Y | 1.25 | +1119 | |
| 3Y | 1.22 | +1684 | 实盘参考口径；止损触发率 17.6%，均笔 1.03，均持 13.8 根 |
| 5Y | 1.18 | +1802 | 风控口径 |
| 20Y | 1.09 | +1966 | 20 年全样本仅作体制稳健性参照 |

扣 0.5/笔点差：3Y +864，20 年全样本转负。

## 已知限制

- 20 年全样本扣成本后转负，逻辑只在近端（2019 年后）成立，不可当作跨体制稳态。
- 单仓上限 1，同一时间只能持有一张；信号密集时会被后面的信号挤掉。
- 结构窗 SW=5 比 M30 的 15 短，翻转更快，也更容易在边界来回打。

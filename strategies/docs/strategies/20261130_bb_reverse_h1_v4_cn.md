---
name: bb_reverse_h1
magic: 662107
type: 反转 + 顺势
display: BB 反向 H1 v4 — 入场三分支(只外轨) + 持到对侧轨（共用core DI修复）
desc: H1 布林带策略。入场三分支：ADX升且>=40 时衰竭/两K反向高位反手、否则主动DI增顺势；ADX降走8组合；ADX升<40走8组合。v3 加总闸 rail==mid 一律不进（去掉中轨入场）。v4 修共用 core 的 direction 回填 bug。出场中轨不平、持到对侧轨+mid_seen闸，硬止损1.5×ATR，超时24根
desc_en: H1 Bollinger strategy. Three-branch entry: at rising ADX>=40, high-level reversal on exhaustion/two-bar reverse or trend-follow on rising active DI; falling ADX uses 8-combo; rising ADX<40 uses 8-combo. v3 adds a total gate: rail==mid is never entered (mid-band entry removed); v4 fixes shared-core DI backfill. Exit holds to opposite rail with mid_seen gate, 1.5xATR stop, 24-bar timeout
display_en: BB Reverse H1 v4 — Three-Branch Entry (outer rails only) + Hold to Opposite Rail (shared core DI fix)
category: 反转
comfort_zone_cn: ADX升>=40 的衰竭/两K反向；ADX降的8组合外轨单；1.5×ATR 止损空间充足
comfort_zone_en: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo at outer rails; adequate 1.5xATR stop room
---

# BB 反向 · H1 · v4

> **与 bb_osc 的区别**：`bb_osc` 的 BB 实为 U/D 链式（触轨→中轨→对侧轨状态机），本策略按用户裁定
> 把上中下三轨都作为决策点并绑定买卖方向，是独立策略、独立 magic，不改 bb_osc。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | bb_reverse_h1 |
| 版本 / Magic | **v4 / 662107**（v1 的 662105 未入池已备份；v2/v3 同号升级、不换号） |
| 周期 / 最大持仓 | H1 / 2 |
| 文件 | `strategies/20261130_bb_reverse_h1_v4.py` |
| 共用逻辑 | `strategies/bb_reverse_core.py`（`BBReverseMixin`，不注册 magic） |
| 状态持久化 | `data/strategy_state/bb_reverse_h1_exit_state.json`（原子写 + 15s 节流 + 7 天 TTL） |
| 指标来源 | EA 直供 `adx/pdi/ndi/bb/atr` + bar1 OHLC 序列；bar1 只读 |
| 硬止损 / 止盈 | SL = 1.5×ATR(bar1 冻结)；K_TP=99（禁引擎 ATR 止盈抢先） |
| 保护层 | `PROTECTION_TICK=False`（策略自管出场，引擎保护层不劫持） |
| 规则规格 | `research/bb_primary_strategy_spec.md` §28 / §33 / §35 |
| 状态 | 2026-11-30 修共用 core DI 回填 bug 后热重启加载，现场观察中 |

## v4 变更：修共用 core 的 direction 回填 bug（用户 2026-11-30 裁定，P81）

`bb_reverse_core.generate_signal` 原先在 `_decide()` **之前**用初始 `d=0` 写死 `iv["direction"]`，
而引擎 `mark_extreme_entry` 依赖该键决定 `di_key`。v4 把回填移到 `_decide()` 之后，与
`family`/`note` 统一收口（修复多单 DI 口径误记 ndi）。

- **H1 出场行为零变化**：base 出场（持到对侧轨 + mid_seen + 超时）**不读 di_key**，
  修复仅让共用 core 版本对齐 M30。实证 `research/bb_direction_fix_impact_out.txt`：
  H1 base n560 净 +3275 / PF1.392，修复前后完全一致。
- **magic 保持 662107**；入场/出场规则与阈值一行未改。

## v3 变更：去掉中轨入场（用户 2026-11-27 21:12 裁定）

v2 只有 ADX降 FADE 分支受 `STRICT_RAIL` 约束；**ADX≥40 的 HI_REVERSE/HI_TREND 与 ADX升<40 的 TREND
三分支都不检查 rail**，中轨照样开（M30 实盘 261126013 追高单同族）。v3 在 `_decide()` 入口加总闸
`BLOCK_MID_ENTRY=True`：`rail=="mid"` 一律不进，**覆盖所有分支**，H1/M30 同时生效。

- **magic 保持 662107 不换号**：换号会让当前 2 张在途单变孤儿（出场钩子按 magic 过滤持仓），
  且割裂历史统计。升版本而非换号，与 followave v2.5→v2.6 先例一致。
- **出场逻辑不变**（仍 base）。
- **回测代价（用户明知仍裁定去掉）**：H1 去中轨 净 +4976→+3008 / PF1.433→1.392，
  砍掉中轨盈利主力 FADE +1642 / TREND +268。两周期统一去掉是用户裁定，非回测最优选择。

## 入场逻辑（signal bar = bar1 已闭合，下一根成交）

读取 bar1 的 `adx/pdi/ndi/bb(upper/mid/lower)/high/low/close/open`，主动 DI 用**同一变量前后比**：
`v1 = adx>adx前`、`v2 = pdi>ndi`、`v3 = (v2?pdi:ndi) > 前一根同变量`。

**总闸（优先于一切分支）**：`rail not in (up,down)`（即 `mid`）→ 不进场。

| 分支 | 条件 | 行为 |
|---|---|---|
| 总闸 | `rail==mid` | **不进场**（v3 新增） |
| A 高位 | `v1 且 adx>=40` | 长影衰竭(触轨影线≥50%)或两K反向(前根收轨外+本根收轨内+反向) → 反手：上轨做空/下轨做多；否则 `v3` → 顺势；其余不交易 |
| B 降势 | `not v1`（ADX降） | 用户8组合定方向；`STRICT_RAIL=True`（只外轨，中轨已被总闸拦） |
| C 低位升 | `v1 且 adx<40` | 用户8组合定方向；`v3` 为 TREND，否则 FADE |

用户8组合映射（v1,v2,v3）：

```
升 + pdi>ndi + DI增 → 做多      升 + pdi>ndi + DI减 → 不做
升 + pdi<ndi + DI增 → 做空      升 + pdi<ndi + DI减 → 不做
降 + pdi>ndi + DI增 → 不做      降 + pdi>ndi + DI减 → 做空
降 + pdi<ndi + DI增 → 做空      降 + pdi<ndi + DI减 → 做多
```

**A 型（升+pdi>ndi+DI增）只做多、绝不反手做空**（用户裁定）。

## 出场逻辑（不变）

base 模式：**中轨不平仓**，只作记账（价格跨中轨即置 `mid_seen`）。

1. **对侧轨止盈**：多单 `high>=upper`、空单 `low<=lower`，且 `mid_seen=True` → 市价全平。
2. **硬止损**：`entry ∓ 1.5×ATR(入场bar1冻结)`，服务器侧挂单。
3. **超时**：入场后 24 根 H1 未到对侧轨 → 全平。
4. **入场当根不做离场判定**（与回测「先出场后入场」同序）。

## 定稿依据

- v2（含中轨）2×2 矩阵：含中轨+base +5025 PF1.442（四格最优）。
- v3（去中轨）实证 `research/bb_mid_entry_removal_out.txt`：净 +3008 PF1.392，三段 +27/+585/+2396。
  用户裁定统一去掉中轨入场，尽管 H1 中轨单回测是盈利主力。

## 风控与观测

- 所有进出场只读已闭合 bar1；成交按下一根，无前视。
- 出场状态落盘，重启不失忆；逐 ticket 独立管理。
- 纸面按**市价**平仓，成绩不等于回测限价口径。
- 去掉中轨后信号数下降（808→509），样本变薄，需现场观察出场质量。

---
name: bb_reverse_m30
magic: 662108
type: 反转 + 顺势
display: BB 反向 M30 v2 — 入场三分支(严格先触外轨) + v4 动能出场
desc: M30 布林带策略。入场三分支：ADX升且>=40 时衰竭/两K反向高位反手或主动DI增顺势；ADX降须先真实触上/下轨再走8组合；ADX升<40走8组合。出场v4动能分流：顺势回踩同侧轨动能衰减半仓、逆势到中轨动能不减半仓/衰减全仓；硬止损1.0×ATR，超时48根
desc_en: M30 Bollinger strategy. Three-branch entry: at rising ADX>=40 high-level reversal on exhaustion/two-bar reverse or trend-follow on rising active DI; falling ADX requires a real outer-rail touch before 8-combo; rising ADX<40 uses 8-combo. v4 exit splits by momentum: trend same-rail with fading momentum halves, counter-trend at mid halves if momentum holds / fully exits if fading; 1.0xATR stop, 48-bar timeout
display_en: BB Reverse M30 v2 — Three-Branch Entry (strict outer-rail) + v4 Momentum Exit
category: 反转
comfort_zone_cn: ADX升>=40 的衰竭/两K反向；ADX降先触外轨的8组合；动能明确(ADX与持仓DI同向增强)时顺势续持
comfort_zone_en: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo after outer-rail touch; trend continuation when momentum (ADX and position DI) is aligned and rising
---

# BB 反向 · M30 · v2

> **与 H1 版的区别**：H1 用「含中轨入场 + base 出场」，M30 用「严格先触外轨入场 + v4 动能出场」。
> 两者共用 `bb_reverse_core.py`，仅 `STRICT_RAIL / EXIT_MODE / K_SL / TIMEOUT_BARS / magic` 不同。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | bb_reverse_m30 |
| 版本 / Magic | **v2 / 662108**（v1 的 662106 未入池、已备份） |
| 周期 / 最大持仓 | M30 / 2 |
| 文件 | `strategies/20261126_bb_reverse_m30_v2.py` |
| 共用逻辑 | `strategies/bb_reverse_core.py`（`BBReverseMixin`，不注册 magic） |
| 状态持久化 | `data/strategy_state/bb_reverse_m30_exit_state.json`（原子写 + 15s 节流 + 7 天 TTL） |
| 指标来源 | EA 直供 `adx/pdi/ndi/bb/atr` + bar1 OHLC 序列；bar1 只读 |
| 硬止损 / 止盈 | SL = 1.0×ATR(bar1 冻结)；K_TP=99（禁引擎 ATR 止盈抢先） |
| 保护层 | `PROTECTION_TICK=False` |
| 规则规格 | `research/bb_primary_strategy_spec.md` §28 |
| 状态 | 2026-11-26 22:34 入纸面池并重启加载，现场观察中 |

## 入场逻辑（signal bar = bar1，下一根成交）

与 H1 同三分支，唯一差别：**B 降势分支必须 `STRICT_RAIL=True`——先真实触上/下轨**，
中轨不作为入场点。变量定义同 H1 文档。

| 分支 | 条件 | 行为 |
|---|---|---|
| A 高位 | `v1 且 adx>=40` | 长影衰竭或两K反向 → 反手（上轨空/下轨多）；否则 `v3` → 顺势；其余不交易 |
| B 降势 | `not v1` | **须先触上/下轨**，再走8组合定方向（中轨单被拦） |
| C 低位升 | `v1 且 adx<40` | 8组合定方向；`v3` 为 TREND，否则 FADE |

用户8组合映射与「A型只做多绝不反手」裁定同 H1 文档。

## 出场逻辑 v4（动能分流）

**动能定义**：`momentum_ok = (adx >= 入场adx) 且 (持仓方向DI >= 入场DI)`。

| 家族 | 触发 | 动能不减 | 动能衰减 |
|---|---|---|---|
| 顺势 (TREND/HI_TREND) | 回踩同侧轨（多单触上轨/空单触下轨） | 全仓续持 | **半仓出** |
| 逆势 (FADE/HI_REVERSE) | 到中轨(价格区间跨中轨) | **半仓出** | **全仓出** |

附加规则：

- 横盘3根：未触发过动作且中轨连续3根 → 强制半仓。
- 离轨全平：收盘跳出 BB 且方向不利。
- 对侧轨全平：目标轨触及 → 剩余仓位全平（优先于动能分流）。
- 硬止损：`entry ∓ 1.0×ATR(入场冻结)`，服务器侧挂单，绝对优先。
- 超时：入场后 48 根 M30 → 全平。
- 入场当根不做离场判定。
- 半仓只触发一次/仓（`partial_bar` 去重），剩余仓位继续按状态机管理；子票走 `ticketp1`。

## 定稿依据（2×2 矩阵 + modeD）

| 入场 \ 出场 | base | v4 |
|---|---|---|
| **严格（本策略）** | +1425 PF1.213 | **+1112 PF1.197** ✅ |
| 含中轨 | +1603 PF1.175 | +1018 PF1.146 |

- 含中轨+v4（+1018）比严格+v4（+1112）**更差**，故 M30 用严格入场。
- 严格+base 净利更高（+1425），但用户裁定采用 v4 动能出场（符合「顺势动能衰减减仓、
  逆势中轨分流」意图），接受净利换风险结构。
- modeD（只反手顺势信号）相对禁止反手在 M30 正贡献 +198.5（严格），但 H1/M15 为负，
  暂不启用。

## 风控与观测

- 所有进出场只读已闭合 bar1；成交按下一根，无前视；逐 bar 去重、逐 ticket 状态持久化。
- v4 半仓依赖全局 `partial_exit_enabled=true`（当前开启）；若关闭则半仓逻辑失效，需重评。
- 纸面按市价平仓 + 分批子票，成绩不等于回测限价口径。
- 待观察后再决定是否上 M15、启用 modeD。

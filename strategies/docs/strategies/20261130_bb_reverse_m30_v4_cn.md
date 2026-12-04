---
name: bb_reverse_m30
magic: 662108
type: 反转 + 顺势
display: BB 反向 M30 v4 — 入场三分支(只外轨+总闸) + v4 动能出场（DI口径已修复）
desc: M30 布林带策略。入场三分支：ADX升且>=40 时衰竭/两K反向高位反手或主动DI增顺势；ADX降走8组合；ADX升<40走8组合。v3 加总闸 rail==mid 一律不进(去掉中轨入场)。v4 修 direction 回填 bug（多单 DI 口径 pdi）。出场v4动能分流：顺势回踩同侧轨动能衰减半仓、逆势到中轨动能不减半仓/衰减全仓；硬止损1.0×ATR，超时48根
desc_en: M30 Bollinger strategy. Three-branch entry: at rising ADX>=40 high-level reversal or trend-follow; falling ADX uses 8-combo; rising ADX<40 uses 8-combo. v3 adds a total gate blocking all mid-band entries; v4 fixes the DI direction backfill bug. v4 momentum exit: trend same-rail with fading momentum halves, counter-trend at mid halves if momentum holds / fully exits if fading; 1.0xATR stop, 48-bar timeout
display_en: BB Reverse M30 v4 — Three-Branch Entry (outer rails + total gate) + v4 Momentum Exit (DI fixed)
category: 反转
comfort_zone_cn: ADX升>=40 的衰竭/两K反向；ADX降的8组合外轨单；动能明确(ADX与持仓DI同向增强)时顺势续持
comfort_zone_en: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo at outer rails; trend continuation when momentum (ADX and position DI) is aligned and rising
---

# BB 反向 · M30 · v4

> **与 H1 版的区别**：两版 v4 都去掉了中轨入场（总闸），差别在出场——H1 用 base（持到对侧轨），
> M30 用 v4 动能出场。两者共用 `bb_reverse_core.py`，仅 `EXIT_MODE / K_SL / TIMEOUT_BARS / magic` 不同。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | bb_reverse_m30 |
| 版本 / Magic | **v4 / 662108**（v1 的 662106 未入池已备份；v2/v3 同号升级、不换号） |
| 周期 / 最大持仓 | M30 / 2 |
| 文件 | `strategies/20261130_bb_reverse_m30_v4.py` |
| 共用逻辑 | `strategies/bb_reverse_core.py`（`BBReverseMixin`，不注册 magic） |
| 状态持久化 | `data/strategy_state/bb_reverse_m30_exit_state.json`（原子写 + 15s 节流 + 7 天 TTL） |
| 指标来源 | EA 直供 `adx/pdi/ndi/bb/atr` + bar1 OHLC 序列；bar1 只读 |
| 硬止损 / 止盈 | SL = 1.0×ATR(bar1 冻结)；K_TP=99（禁引擎 ATR 止盈抢先） |
| 保护层 | `PROTECTION_TICK=False` |
| 规则规格 | `research/bb_primary_strategy_spec.md` §28 / §33 / §35 |
| 状态 | 2026-11-30 修 direction 回填 bug 后热重启加载，现场观察中 |

## v4 变更：修 direction 回填 bug（用户 2026-11-30 裁定，P81）

`generate_signal` 原先在 `_decide()` **之前**用初始 `d=0` 写死 `iv["direction"]`，
而引擎 `mark_extreme_entry` 依赖该键决定 `di_key`（多单应 pdi / 空单 ndi）。
后果：**所有票 di_key 恒为 ndi**，多单动能判定用错 DI——回测脚本用的却是正确 DI
（`bb_exit_v4.py`: `"pdi" if d==1 else "ndi"`），造成回测/实盘出场口径分裂。
v4 把 `iv["direction"]` 回填移到 `_decide()` 之后，与 `family`/`note` 统一收口。

- **M30 实际受益**（v4 出场读 di_key）：实证 `research/bb_direction_fix_impact_out.txt`
  净 **+827→+1119 / PF1.150→1.195**，差异全在多单 82 笔，空单完全不变；H1 base 出场不读 DI，零影响。
- **magic 保持 662108**（纯 bug 修复不换号）；当前无在途单。
- 出场规则本身（v4 动能分流的所有阈值）一行未改。

## v3 变更：去掉中轨入场（用户 2026-11-27 21:12 裁定）

v2 虽然 `STRICT_RAIL=True` 拦了 ADX降 FADE 的中轨，但 **ADX≥40 的 HI_REVERSE/HI_TREND 与
ADX升<40 的 TREND 三分支都不检查 rail**，中轨照样进——历史泄漏 101 单中轨，其中 TREND mid
99 单 PF0.578、均持 3.3 根，正是实盘 261126013「中轨追高→秒扫损」的同族。v3 在 `_decide()`
入口加总闸 `BLOCK_MID_ENTRY=True`：`rail=="mid"` 一律不进，覆盖全部分支。

- **magic 保持 662108 不换号**：换号会让当前 2 张在途单变孤儿（出场钩子按 magic 过滤持仓），
  且割裂历史统计。升版本而非换号，与 followave v2.5→v2.6 先例一致。
- **出场逻辑不变**（仍 v4）。
- **回测改善**：M30 去中轨 净 +1164→+1431 / PF1.204→1.281（中轨单净亏 −363，去掉反而好）。
  与 H1 相反（H1 中轨单是盈利主力），但用户裁定两周期统一去掉。

## 入场逻辑（signal bar = bar1，下一根成交）

与 H1 同三分支 + 总闸。变量定义同 H1 文档。

**总闸（优先于一切分支）**：`rail=="mid"` → 不进场。

| 分支 | 条件 | 行为 |
|---|---|---|
| 总闸 | `rail==mid` | **不进场**（v3 新增，覆盖 v2 漏拦的三分支） |
| A 高位 | `v1 且 adx>=40` | 长影衰竭或两K反向 → 反手（上轨空/下轨多）；否则 `v3` → 顺势；其余不交易 |
| B 降势 | `not v1` | 8组合定方向；中轨已被总闸拦 |
| C 低位升 | `v1 且 adx<40` | 8组合定方向；`v3` 为 TREND，否则 FADE |

用户8组合映射与「A型只做多绝不反手」裁定同 H1 文档。

## 出场逻辑 v4（不变）

**动能定义**：`momentum_ok = (adx >= 入场adx) 且 (持仓方向DI >= 入场DI)`。

| 家族 | 触发 | 动能不减 | 动能衰减 |
|---|---|---|---|
| 顺势 (TREND/HI_TREND) | 回踩同侧轨（多单触上轨/空单触下轨） | 全仓续持 | **半仓出** |
| 逆势 (FADE/HI_REVERSE) | 到中轨(价格区间跨中轨) | **半仓出** | **全仓出** |

附加规则：横盘3根强制半仓；离轨全平；对侧轨全平；硬止损 `entry ∓ 1.0×ATR` 服务器侧挂单；
超时48根全平；入场当根不做离场判定；半仓只触发一次/仓（`partial_bar` 去重），子票走 `ticketp1`。

## 定稿依据

- v2（严格先触外轨，但三分支漏中轨）2×2：严格+v4 +1112 PF1.197。
- v3（总闸去中轨）实证 `research/bb_mid_entry_removal_out.txt`：净 +1431 PF1.281，
  三段 +123/−332/+1639；拦下 826 根中轨候选，其中 TREND mid 99 单 PF0.578 是实盘 013 同族。

## 风控与观测

- 所有进出场只读已闭合 bar1；成交按下一根，无前视；逐 bar 去重、逐 ticket 状态持久化。
- v4 半仓依赖全局 `partial_exit_enabled=true`（当前开启）；若关闭则半仓逻辑失效，需重评。
- 纸面按市价平仓 + 分批子票，成绩不等于回测限价口径。
- 两周期统一去掉中轨是用户裁定；H1 中轨单回测盈利、M30 中轨单回测亏损，结构性相反，需现场验证。

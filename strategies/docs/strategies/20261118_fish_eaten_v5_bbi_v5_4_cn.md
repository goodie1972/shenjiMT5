---
name: fish_eaten_v5
magic: 661305
type: 反转
display: FishEaten v5.4 — BBI 均值回归 + H4 大势锚 + 门禁诊断（H1）
desc: H1 均值回归。ADX [15,45] + DI 差≥5 + BB 触轨 0.25×ATR + Stoch 双线钝化为硬门禁，7 分制打分≥3 且须含背离或插针，H4 大势锚过滤方向；Stoch 反向极端区武装后两档出场，48 根时间止损与 MFE 锁利。v5.4 新增每 bar 门禁诊断日志（拒绝原因分布 + 指标快照），交易逻辑零改动
desc_en: H1 mean reversion. Hard gates ADX [15,45], DI spread ≥5, BB touch within 0.25xATR and dual Stoch stalling; 7-point score ≥3 requiring divergence or wick reclaim, H4 macro anchor for direction; armed two-stage exit with 48-bar time stop and MFE lock. v5.4 adds per-bar gate diagnostics (reject distribution + indicator snapshot); trading logic unchanged
display_en: FishEaten v5.4 — BBI Mean Reversion + H4 Macro Anchor + Gate Diagnostics (H1)
category: 价值回归
comfort_zone_cn: ADX [15,45]；BB 触轨 0.25×ATR + Stoch 双线钝化；H4 大势锚同向；7 分制 ≥3 含背离/插针
comfort_zone_en: ADX [15,45]; BB touch within 0.25xATR + dual Stoch stalling; H4 macro anchor aligned; 7-pt score >=3 with divergence or wick reclaim
---

# FishEaten v5 · v5.4

> 本文对应当前在线版本 `strategies/20261118_fish_eaten_v5_bbi_v5_4.py`（STRATEGY_VERSION=v5.4，magic 661305）。
> `20261109_fish_eaten_v5_bbi_v5_3_cn.md` 是 v5.3 的历史文档；v5.4 交易逻辑零改动，仅新增门禁诊断日志。

## 基本信息

| 属性 | 值 |
|------|-----|
| 策略名 | fish_eaten_v5 |
| 版本 | v5.4 |
| Magic | 661305 |
| 周期 | H1（多仓位并行回测唯一盈利周期） |
| 最大持仓 | 1（见 runtime_config.json） |
| 文件 | `strategies/20261118_fish_eaten_v5_bbi_v5_4.py` |
| 状态持久化 | `data/strategy_state/fish_eaten_v5_exit_state.json` |
| 回测脚本 | `backtest/bbi_mr_test_v2.py` |
| 状态 | 在线运行（纸面池） |

## 策略定位

BBI 距离背离 + Stoch(14,3,3) 钝化 + BB 触轨构成的**均值回归**体系，与 fish_eaten v4 的 RSI/MFI 衰竭打分是两套不同逻辑、不共享 `fish_eaten_entry.py`（打分完全内联）。H4 大势锚负责约束反手方向，避免在大级别单边趋势里逆势抄底。与 deeprunner / followave 的顺势逻辑方向相反，是池内的震荡市对冲。

> **定位裁定（2026-11-18）**：针对"趋势市为何不下单"的专项研究（`research/fish_trend_participation_study.md`）
> 已否决全部四条趋势参与路径，fish **维持纯回归定位**：强趋势中静默是设计使然，趋势段由池内顺势策略
> （deeprunner 661903 / new_follow_wave_m15+m30 662004/662005 / m15_followave 661408）覆盖。

## 入场逻辑

### BUY（做多）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 区间 | `15 ≤ ADX ≤ 45`（有趋势但非超强，避开无趋势与超强趋势反手） |
| ② | DI 差 | `|+DI − −DI| ≥ 5`，方向分歧足够、有可逆动能 |
| ③ | BB 触轨 | `low ≤ 下轨 + 0.25×ATR`（v5.2 起 ATR 化；ATR 缺失兜底 ±5 点） |
| ④ | Stoch 钝化 | `K ≤ 20 且 D ≤ 20`，Stoch(14,3,3) 双线超卖 |
| ⑤ | 7 分制打分 | 插针收回 / Stoch 金叉离开 / a 创 20 期极值 / 背离(+2) / 缩量 / 带宽收缩，合计 `≥ 3` |
| ⑥ | 形态硬条件 | `REQUIRE_FORM=True`：得分构成必须含「背离(+2)」或「插针收回(+1)」，挡掉纯指标回暖凑分 |
| ⑦ | H4 大势锚 | 反手方向须与 H4 EMA20 或 ±DI 判定的大势同向；只用已闭合 H4 bar（`open+4h ≤ bar1_time`），数据不足（<40 根）fail-closed 拒绝 |

### SELL（做空）
| # | 条件 | 说明 |
|---|---|---|
| ① | ADX 区间 | `15 ≤ ADX ≤ 45`，同多头 |
| ② | DI 差 | `|+DI − −DI| ≥ 5`，同多头 |
| ③ | BB 触轨 | `high ≥ 上轨 − 0.25×ATR`（ATR 缺失兜底 ±5 点） |
| ④ | Stoch 钝化 | `K ≥ 80 且 D ≥ 80`，双线超买 |
| ⑤ | 7 分制打分 | 镜像判定，合计 `≥ 3` |
| ⑥ | 形态硬条件 | 同多头，须含背离或插针 |
| ⑦ | H4 大势锚 | 同多头，只用已闭合 H4 bar，不足则拒绝 |

其中 `a = close − BBI`，背离定义为「多头 close 创新低但 a 未创新低 / 空头对称」。全部入场判据基于已闭合 bar1，指标经 `get_indicator()` 读取，不每 tick 重算。v5.3 起 `generate_signal` 返回 8 元组，第 8 项自报 ADX 区间 / ±DI / Stoch 钝化 / BBI 打分 / H4 锚共 5 条带数值门禁。

## 门禁诊断日志（v5.4 新增，纯观测）

v5.3 及以前，四道硬门禁 / 打分不过时策略静默 `return None`，日志里只有事件型记录（信号 / 拒绝 / 平仓），门禁从未被触发时用户无法得知不开单的原因。v5.4 在新 bar 首 tick 输出一条 INFO 诊断：

```
[fish_eaten_v5] 诊断H1 1794974400 side=LONG ADX=42.5 DI差=30.8 close=3786.18
  BB=[3798.86,3897.37] Stoch K=4.4/D=5.7 score=1 拒绝: 形态分不足x57
```

- **节流**：同一根 bar 内多次 tick 只累计不重复输出（`_diag_flush` 按 bar 时间戳去重）；输出的是**上一根 bar**的拒绝分布。
- **拒绝分类**（8 类，tick 级累计）：`ADX带宽` / `DI差不足` / `BB未触轨` / `Stoch未钝化` / `形态分不足` / `打分不足` / `H4锚拒绝` / `指标缺失`。
- **指标快照**：side / ADX / DI 差 / close / BB 上下轨 / Stoch K,D / 打分，与拒绝分布同条输出。
- **首行时点**：引擎（重）启动后，第一个新 bar 边界只做状态 priming（不输出），**第二个 bar 边界起**才有诊断行——排查"怎么没日志"时不要误判为未生效。
- **已知缺口**：指标缺失路径只累计不 flush，若指标持续缺失则诊断永不触发（首行时点异常时优先查 `指标缺失`）。
- magic / 入场规则 / 出场规则 / 全部参数均不变。

## 出场逻辑

| 序号 | 出场方式 | 触发条件 | 动作 |
|---|---|---|---|
| ① | 硬止损 | `max(3.0×ATR, 15.0)`，服务器侧 | 全平 |
| ② | Stoch 武装 | 多头 K≥80 且 D≥80 / 空头 K≤20 且 D≤20（反向极端区） | 仅置 armed 标记 |
| ③ | 时间止损 | 未武装时持仓 ≥ 48 根 H1（FIXED48） | 全平 |
| ④ | 首触发部分平仓 | armed + 任一离开极端区 + 收回轨内 | 平 50% |
| ⑤ | 吃鱼兜底 | 余仓 armed + 离开 + 收回轨内 | 全平 |
| ⑥ | MFE 锁利 | 分批后 MFE ≥ 1×ATR 且从峰值回撤 30% | 平剩余 |
| ⑦ | 引擎分批 | 2.0×ATR / 50%（保护层逐 tick） | 平 50% |

**引擎 BE 与 trail 显式关闭**（`PROTECTION_BE_TRIGGER_ATR=0.0`、`PROTECTION_TRAIL_ATR=0.0`），避免与自身吃鱼/MFE 锁利打架。`_init_or_adopt` 在实时 F072 部分平仓后余仓换票号时，按手数匹配接管原出场状态（armed / partial_done / MFE）；`_last_exit_detail` 记录 `exit_type`（time_stop / fish_exit / mfe_lock），由引擎写入成交上下文。

## 参数表

| 参数 | 值 | 说明 |
|------|------|------|
| ADX_MIN / ADX_MAX | 15.0 / 45.0 | 趋势区间，闭区间 |
| DI_DIFF_MIN | 5.0 | ±DI 绝对差下限 |
| BB_ENTRY_ATR_MULT | 0.25 | 触轨容差（×ATR，v5.2）；`BB_ENTRY_OFFSET=5.0` 为 ATR 缺失兜底 |
| STOCH_OS / STOCH_OB | 20 / 80 | 双线钝化阈值 |
| SCORE_MIN | 3 | 7 分制打分阈值 |
| REQUIRE_FORM | True | 必须含背离或插针 |
| DIV_LOOKBACK / BBI_A_LOOKBACK | 10 / 20 | 背离回看 / a 极值回看根数 |
| TIME_STOP_BARS | 48 | 未武装时的 H1 根数 |
| PARTIAL_FRAC | 0.5 | 首触发平仓比例 |
| LOCK_DD_PCT / LOCK_MIN_ATR | 0.3 / 1.0 | MFE 回撤 30% / 最小 1×ATR |
| SL_ATR_MULT / SL_MIN | 3.0 / 15.0 | 硬止损倍数与下限（点） |
| H4_ANCHOR_EMA_PERIOD / DI_PERIOD / MIN_BARS | 20 / 14 / 40 | H4 锚参数与最少 bar 数 |
| PROTECTION_BE_TRIGGER_ATR / TRAIL_ATR | 0.0 / 0.0 | 显式关闭引擎保本与 trail |

## 回测依据

`backtest/bbi_mr_test_v2.py`，0.02 手口径、含成本 $1/笔、多仓位并行 max_pos=5、2006–2026 全样本：

| 口径 | 笔数 | 胜率 | 净利 | 回撤 | 均 K 线 |
|---|---:|---:|---:|---:|---:|
| H1 FIXED48 mp5 全样本 | 1,320 | 59.0% | +$1,463 | $967 | 32.8 |
| 近 3 年 | 167 | 65.3% | +$1,279 | — | — |
| 近 1 年 | 47 | 70.2% | +$1,359 | — | — |

v5.2 触轨容差 ATR 化（固定 5 点 → 0.25×ATR，主要在低波动期收紧）：20 年 PF 1.08→1.17、近 3 年 1.15→1.24；出场档位收敛后 20 年 V21 +734 点 / PF 1.23，对比基线 +482 / 1.08。M15/M30 并行后亏损放大，故只跑 H1。

### 引擎保护关闭依据（`PROTECTION_BE_TRIGGER_ATR=0.0` · `PROTECTION_TRAIL_ATR=0.0`）

fish_eaten 是均值回归策略，与顺势策略专用的引擎保本/trail 存在根本性冲突：

- **保本（BE）**：引擎在盈利达 N×ATR 时把 SL 移到入场价锁定"不亏"。但对回归策略而言，这个盈利区间恰好是趋势力竭即将反转的位置——一旦 BE 锁定入场价，随后的正常回撤就会触发保本止损，把本应继续盈利的单子过早斩掉。**20 年回测三个时间窗口（全样本/近 3 年/近 1 年）使用引擎 BE 的 PnL 均为负**。
- **移动止损（trail）**：引擎 trail 随价格有利方向上移止损线，对顺势策略有效。但回归策略价格在极端区反复摆动，trail 线不断上移最终吞没已实现利润；且该策略自有 exit 链（吃鱼/Stoch交叉 + MFE锁利 + FIXED48 时间止损）比引擎统一 trail 更精准，两者同时激活会产生双重止损干扰。
- **分批止盈（PARTIAL_TP）**：保留。引擎保护层接管分批（2.0×ATR / 50%），不与策略内部出场逻辑冲突——分批在盈利中途平半仓，剩余仓位继续由策略自身的吃鱼/MFE 管理。

**量化对比**（`backtest/bbi_mr_test_v2.py`，H1，0.02 手，含成本 $1/笔）：

| 配置 | 20 年净利(点) | PF | 近 3 年净利(点) | 结论 |
|------|------------:|---:|--------------:|------|
| 基线（引擎 BE + trail 全开） | +482 | 1.08 | — | 基准 |
| V21（引擎 BE=0 / trail=0，保留引擎分批） | **+734** | **1.23** | **+513** | 最优，采用 |
| 差异 | **+252 pts（+52%）** | **+0.15** | — | 两项开关综合贡献 |

关闭决策的完整证据链：策略内已实现 eat-fish（Stoch 交叉全平）、MFE 锁利（peak→30% 回撤平余仓）、FIXED48 时间止损三道独立出口，再叠加引擎 BE/trail 只会产生"双重止损"而非互补覆盖。

## 部署与契约

- `generate_signal()` 返回 8 元组；信号基于 bar1，禁止 `candles[-1]` / 实时 tick / 自算指标（E12）。
- 出场钩子：`check_partial_exit`、`check_ema20_exit`、`mark_extreme_entry`；v5.3 已删除 `_verify_entry` 无条件 `return True` 空壳（Athlete 无该方法时行为等价）。
- v5.3 状态落盘：`_v5_state` / `_pending_remainder` / `_last_exit_detail` 原子写 + 15s 节流 + 48h TTL + 50 票上限，修复整进程重启后 Stoch 武装、分批余仓接管、MFE 峰值失忆。
- 指标来源遵循 DataFactory v19：EA/DF 直供优先、TA-Lib 兜底，同一根 bar 冻结为一份权威快照。
- **v5.4 诊断日志**：`_diag_flush` / `_diag_count` / `_diag_classify` 三方法 + `_diag_last_bar` / `_diag_last_snap` / `_diag_rejects` 三字段，bar 级节流，零交易逻辑改动（提交前 E12 硬拦已验证通过）。

## 已知限制

- 均值回归天然逆势，超强单边行情中 H4 锚只能过滤方向、不能保证不被连续反手打损。
- ADX > 45 直接不交易，会错过超强趋势后的第一次回归（趋势参与路径已被回测否决，见研究文档）。
- H4 锚数据不足时 fail-closed，新环境预热期信号偏少。
- 与 deeprunner / followave 同为池内策略但方向相反；注意同时间段仓位重叠。
- 诊断首行需第二个 bar 边界才输出（重启 priming 语义）；指标持续缺失时诊断不触发。

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v5.4 | 2026-11-18 | 新增每 bar 门禁诊断日志（拒绝原因分布 8 类 + 指标快照，bar 级节流），消除"不开单却说不出原因"的观测盲区；magic / 规则 / 参数不变 |
| v5.3 | 2026-11-09 | 维护修复，交易逻辑零改动：出场状态落盘（S010）、删除 `_verify_entry` 空壳（S012）、8 元组自报 5 条数值门禁（W9/S008）；magic 不变 |
| v5.2 | 2026-10-31 | 触轨容差 ATR 化、显式关闭引擎 BE/trail、只吃引擎 2.0×ATR 分批 |
| v5.1 | 2026-10-20 | BBI 均值回归版首次发布，H1 周期、Stoch 武装、两档出场、magic 661305 |

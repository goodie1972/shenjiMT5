"""
m30_followave v2.4 — M30 Stoch+BBI+BB 趋势跟踪策略（动量峰值衰减门禁）
============================================================================================
v2.4 改进（2026-11-24，动量峰值衰减门禁 pk20_r70）：
- 🔴 核心：新增「主动 DI 峰值衰减门禁」——多头 pdi / 空头 ndi 在信号根(bar1)
  的值不得低于近 20 根同名 DI 自身峰值的 70%（MOMENTUM_PEAK_WINDOW=20,
  MOMENTUM_PEAK_RATIO=0.70），否则拒绝入场。来源 get_indicator_series，
  只走 DataFactory 按 K 线时间对齐的权威序列，禁止内存 append。
- 依据（research/followave_momentum_gate_study_2026-11-24.md，脚本
  backtest/followave_momentum_gate_study.py）：am/kline/db × M15/M30 六口径，
  pk20_r70 是唯一 PF 全部不劣、净利全部改善或持平（am-M30 微降除外）的规则；
  M30 上 kline PF 1.04→1.09/净利 +1393→+2182、db 净利 +279→+329。阈值 0.68-0.72 稳健平台。
- 已实测排除：连续下降门禁、动能差收缩、combo——四口径一致恶化，会误杀健康回调再入场。
- gate 自报新增 pdi_peak_ratio 键（value=实际 ratio，threshold=0.70，pass_=ratio≥0.70）。
  magic 661409 沿用（仅升版本不换号，E10）。注：M30 当前池内停用（max_positions=0），
  本次仅同步策略代码版本，不改启用状态。
- 出场逻辑、其余入场门禁、手数/止损几何均不变。
============================================================================================
v2.3 改进（2026-11-12，动态趋势反转确认窗口）：
- 趋势反转出场改为动态确认窗口：盈利阶段仍用 EXIT_CONFIRM_BARS=3，
  一旦未平仓盈亏转为负值，阈值降至 EXIT_CONFIRM_BARS_LOSS=2，加速离场；
  依据：261111003 复盘显示 trail_stop 比 trend_reversal 晚 ~30min，多亏 $10+
- 入场规则、magic、其余出场逻辑均不变，不换 magic（E10）

v2.2 改进（2026-11-03，出场档位：关闭引擎 tick 级保本）：
- 🔴 核心：新增类常量 PROTECTION_BE_TRIGGER_ATR = 0.0，只关掉引擎保护层那一条保本
- 根因：引擎保本在 1.0×ATR 就武装，早于 2.0×ATR 的分批线 → 还没拿到分批的仓后半程被钉死在入场价，
        趋势真跑出去也吃不到（kline 窗被保本截掉 1677/4586＝37% 的仓，其 MFE 中位仅 1.4，11% 曾越过分批线）
- 证据：backtest/followave_exit_diag.py，三窗(kline 8Y / am / db) × 两入口(鱼肚1.25 / 旧BASE)
        6/6 同时不劣；kline 均笔 −0.61→−0.37、PF 0.91→0.96、最大回撤 4365→4103、后半段 −0.27→+0.11
- 代价：am/db 两短窗最大回撤 399→591、655→766（保本本来就是回撤保险）
- 边界：策略自己的 ③b「分批后置保本」(PARTIAL_BE_ENABLED=True) 不动
- ⚠ 验收别看台账：保本只是把服务器 SL 抬到入场价，不改出场原因——票仍由策略链/tick 保护层出，
        台账记真原因（实测同机制的 m15 票 261103003 已移保本、最终记 stoch_cross_tp）。唯一读不出的地方是跨进程重启的票，
        会由 `_recover_missing_trades` 回补成粗粒度 `sl_triggered`。因此本条的判据＝引擎日志
        `[Protection] 保本武装` / `服务器 SL 上移到保本` 对本策略票归零（或 papertest CSV 里 661409
        不再出现 SL==入场价 的改单行），分批与 trail 动作照旧
- 版本纪律：仅出场参数 → 不换 magic（661409 沿用 v2.0），文件名随版本 _v2_2.py
- 旁证：同日独立研究（另一 M30 趋势族，organized_docs/06_研究存档/SUPERTREND_QQE_COMBO_RESEARCH_2026-11-03.md §3.2）
        同样判 1.0×ATR 保本是所有出场档里最差的一档——M30 ATR 中位约 6.4，正常噪声即可把价格送回成本
============================================================================================
v2.0 改进（2026-10-23，移除 _verify_entry 修复废票问题）：
- 🔴 核心：移除 _verify_entry 静态方法
- 根因：信号基于已闭合 K 线(candles[-2])生成，验票却检查未完成 K 线(candles[-1])方向
- 症状：新 bar 开盘后短期反弹(阳线)即拒 SELL → 3 tick(~5s)全废 → 大量 voided
- 日志铁证(10-22~10-23)："拒绝 SELL 入场：K 线方向上涨" × N → "voided (all 3 ticks failed)"
- 移除后 Athlete 默认 return True → 第一 tick 直接开仓
- 入场质量由 generate_signal 保证：ADX≥20 门禁 + ±DI 门禁 + Stoch 金叉 + BBI/BB 位置
============================================================================================
v1.9 — 基于 3Y/5Y 窗口网格扫描与跨周期一致性检验
🔴 核心设计变更：M30 只做趋势市（ADX ≥ 20），震荡市完全不入场；v1.9 余仓 Trail 收紧 3.0→2.5×ATR
--------------------------------------------------------------------------------------------
回测实证（近 3 年 / 5 年窗口，v2 并行引擎 max_pos=5）：
- v1.9 最佳组合 (SL=2.5, PT=2.0, Trail=2.5)：3Y +4,603 / 5Y +2,964 / 去Top5 3Y +3,051 / 5Y +1,412
- 原版 v1.8 (SL=3.0, PT=2.0, Trail=3.0)：3Y +4,386 / 5Y +2,697 / 去Top5 3Y +2,834 / 5Y +1,145
- M15 v2.0 参数 (SL=2.5, PT=4.0, Trail=4.5) 在 M30 失效：3Y +309 / 5Y -1,628
--------------------------------------------------------------------------------------------
核心逻辑（v1.8 基础上）：
- 趋势方向：±DI 门禁确认（|+DI - -DI| > 2）+ 方向（+DI > -DI 做多，-DI > +DI 做空）
- 市场状态过滤（v1.8 新增）：ADX ≥ 20 才允许入场（DataFactory get_indicator("adx")）
- 入场：BBI 上方 + Stoch 金叉穿越 + K < 80 + 价格 ≥ BB 中轨
- 出场优先级（多头，空头对称）：
  ⓪ 分批止盈（v1.8 优化）：已闭合 bar1 收盘达 入场价±2.0×ATR(入场冻结) → 先平 50% + 激活保本止损 + 余仓 Trail 减半(1.5×ATR)
  ① 超买死叉止盈：曾触 BB 上轨(high≥bb_top-3) + Stoch K>80 死叉
  ② 趋势反转止盈：close < BBI 且 bb_mid_direction==down（BB中轨/SMA20 斜率作趋势过滤），连续 3 根
  ③ BB 硬止损：已完成 K 线收盘跌破 BB 下轨
  ④ Trailing Stop：2.5×ATR 从已完成 K 线最高点回撤锁利（v1.9：3.0→2.5；分批后余仓用 1.5×ATR）
- 所有信号基于已完成 K 线（candles[-2]），避免未完成 K 线噪音

时间周期：M30
Magic: 661407 (v1.9 新 magic，区分 v1.8)

v1.9 改进（2026-10-21，基于近 3 年 / 5 年窗口网格扫描与跨周期一致性检验）：
- 【P0 核心】余仓 Trailing Stop 收紧 3.0→2.5×ATR（减少趋势中途利润回吐）
  依据：3Y/5Y 双窗口网格扫描，SL=2.5, PT=2.0, Trail=2.5 组合去 Top5 净利分别 +3,051 / +1,412，
  优于原版 (3.0/2.0/3.0) 的 +2,834 / +1,145；且 3Y/5Y 前 5 组合 100% 重合，稳健性极高。
- 【关键认知】M15 v2.0 参数 (SL=2.5/PT=4.0/Trail=4.5) 在 M30 上严重失效（5Y 负收益），
  两周期最佳出场参数截然不同：M15 需放宽 PT/Trail 让利润跑，M30 需收紧 PT/Trail 早锁利。
  不应跨周期复用参数，需分别优化。
- 【版本纪律】STRATEGY_VERSION=v1.9，STRATEGY_MAGIC=661407（参数改动换 magic），CHANGELOG 追加
- 持久化机制沿用 v1.8（data/strategy_state/m30_followave_exit_state.json，原子写+15s节流+48h TTL）

v1.8 改进（2026-10-13，基于全样本回测与 regime 解构）：
...
"""
import logging
import time
import json
import os
import threading
from typing import Optional

from core.bridge import MT4BridgeBase, OrderType
from strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════
# 版本信息与变更日志
# ═══════════════════════════════════════════════════════════════════════════
STRATEGY_VERSION = "v2.4"
STRATEGY_MAGIC = 661409  # v2.0 起沿用的 magic（仅升版本不换号）
STRATEGY_LEGACY_MAGICS: list[int] = [661402, 661403, 661407]  # v1.7, v1.8, v1.9 magic

STRATEGY_CHANGELOG = [
    {"version": "v2.4", "magic": 661409, "date": "2026-11-24",
     "desc": ("新增动量峰值衰减门禁 pk20_r70：多头 pdi / 空头 ndi 在信号根(bar1)不得低于"
              "近20根同名DI自身峰值的70%（MOMENTUM_PEAK_WINDOW=20/MOMENTUM_PEAK_RATIO=0.70，"
              "走 get_indicator_series 权威序列），否则拒入场。依据 "
              "research/followave_momentum_gate_study_2026-11-24.md 六口径验证：am/kline/db × "
              "M15/M30，PF 全不劣、净利全改善或持平（am-M30 微降除外），M30 kline PF 1.04→1.09 "
              "净利+1393→+2182。连续下降/动能差收缩/combo 候选四口径一致恶化，已排除。"
              "gate 自报加 pdi_peak_ratio 键。出场/其余门禁/手数止损均不变，magic 661409 沿用(E10)。"
              "注：M30 当前池内停用，本次只同步代码版本不改启用状态。")},
    {"version": "v2.3", "magic": 661409, "date": "2026-11-12",
     "desc": ("趋势反转出场改为动态确认窗口：盈利阶段仍用 EXIT_CONFIRM_BARS=3，"
              "一旦未平仓盈亏转为负值（close 越过 entry），阈值降至 "
              "EXIT_CONFIRM_BARS_LOSS=2，加速离场。"
              "依据：261111003 复盘显示 trail_stop 比 trend_reversal 晚 ~30min，多亏 $10+；"
              "入场规则、magic、其余出场逻辑均不变，不换 magic（E10）。")},
    {"version": "v2.2", "magic": 661409, "date": "2026-11-03",
     "desc": ("出场档位：关闭引擎 tick 级保本（新增 PROTECTION_BE_TRIGGER_ATR = 0.0）。"
              "引擎保本 1.0×ATR 武装早于 2.0×ATR 分批线，把未分批仓的后半程钉在入场价。"
              "三窗 kline/am/db × 两入口（鱼肚 1.25 / 旧 BASE）6/6 同时不劣："
              "Δ均笔 +0.24/+1.23/+0.54（鱼肚）、+0.22/+2.03/+1.41（旧 BASE）；"
              "kline 均笔 −0.61→−0.37、PF 0.91→0.96、最大回撤 4365→4103、后半段 −0.27→+0.11。"
              "代价：am/db 最大回撤 399→591、655→766。策略 ③b 分批后置保本（PARTIAL_BE_ENABLED）不动；"
              "分批 2.0×50%、分批后 trail 1.5、未分批 trail 2.5 均未改 → 不换 magic。"
              "依据脚本 backtest/followave_exit_diag.py；0.7 / 1.4 / 关趋势反转+0.85 等中间档三窗不一致，未采纳")},
    {"version": "v2.1", "magic": 661409, "date": "2026-10-30",
     "desc": ("仅观测扩展（交易行为零变化）：generate_signal 第 8 项自报 4 条带数值门禁"
              "（adx_min/di_diff/price_bbi/stoch_cross），第 7 项补 None 占位；判定未动，"
              "不换 magic。注意 m30 是 ADX≥20 单门槛，与 m15 的 10-15∪≥25 双区间不同源")},
    {"version": "v2.1", "magic": 661409, "date": "2026-10-29",
     "desc": ("保护层统一（引擎 tick 级接管）：分批/保本/trail 改由引擎逐 tick 执行，"
              "倍数与本策略常量一致（分批 2.0、保本 1.0×ATR、分批后 trail 1.5、未分批 2.5）；"
              "接管期间引擎不再调用本策略 check_partial_exit；未换 magic")},
    {"version": "v2.0", "magic": 661409, "date": "2026-10-23",
     "desc": ("移除 _verify_entry 静态方法。根因：信号基于已闭合 K 线(candles[-2])生成，"
              "但 _verify_entry 验票时检查未完成 K 线(candles[-1])方向，"
              "新 bar 开盘后短期反弹(阳线)即拒 SELL 入场，3 tick 窗口(~5s)内全部失败作废。"
              "实盘日志(10-22~10-23)显示大量 '拒绝 SELL 入场：K 线方向上涨' → 'voided (all 3 ticks failed)'。"
              "移除后 Athlete 无 _verify_entry → 默认 return True → 第一 tick 直接开仓。"
              "入场质量完全由 generate_signal 的 ADX≥20 门禁 + ±DI 门禁 + Stoch 金叉 + BBI/BB 位置保证。")},
    {"version": "v1.8", "magic": 661403, "date": "2026-10-13",
     "desc": ("v1.8 核心优化：① ADX≥20 市场状态门禁（M30 只做趋势市，震荡市完全不入场）；"
              "② 分批止盈 3.0→2.0×ATR（提前半仓锁利）+ 激活保本止损（BE）+ 余仓 Trail 3.0→1.5×ATR（收紧锁利）；"
              "全样本回测：157笔/胜率56.1%/PnL+916/PF1.64/MDD-174/去Top5+630（vs v1.7: 195笔/47.7%/+486/PF1.23/MDD-227/去Top5+94）")},
    {"version": "v1.7", "magic": 661402, "date": "2026-10-13",
     "desc": ("P0 出场状态持久化修复：_exit_state 由纯内存改为落盘 data/strategy_state/m30_followave_exit_state.json，"
              "字段 exit_count/trail_peak/last_bar_time/touched_bb_extreme/partial_done/partial_atr/saved_at；"
              "原子写（.tmp + os.replace）+ 15s 节流 + 48h TTL 清理 + 50 ticket 上限；"
              "修复引擎重启导致 chandelier 峰值重置为入场价、出场阈值抬高约 3× 导致亏损放大的 bug。"
              "参考 ema_regime_m30 v2 持久化模式，threading.Lock 保护并发")},
    {"version": "v1.6", "magic": 661402, "date": "2026-09-27",
     "desc": ("P0 归因修复（交易行为零变化）：出场八分支补写 _last_exit_detail"
              "（exit_type: stoch_cross_tp/trend_reversal/bb_hard_stop/trail_stop + partial 标记），"
              "mark_extreme_entry 入场清空防串值；修复实盘 77 笔出场无归因")},
    {"version": "v1.5", "magic": 661402, "date": "2026-09-10",
     "desc": ("新增分批止盈（引擎通用钩子 check_partial_exit）：已闭合 bar1 收盘达 入场价±3.0×ATR"
              "（ATR 入场冻结）时先平 50%，剩余仓位继续按原规则管理。方案A 对照实验（入场锁 v1.4，"
              "出场只叠加分批，每笔记 1 条混合 PnL）显示双周期几乎零代价降集中度："
              "M15 +1943.4→+1885.4(-3%) PF1.31→1.30 Top5 61%→51% 去Top5 +768→+921；"
              "M30 +1288.2→+1404.7(+9%) PF1.25→1.28 Top5 93%→75% 去Top5 +90→+354；合计 PnL +59。"
              "实测排除 剩余仓位收紧 trailing/保本止损/1.0ATR平仓/1.5ATR平50% 等候选。"
              "落地依赖引擎 v3 部分出场钩子 + PaperBridge v2 部分平仓；开关 partial_exit_enabled")},
    {"version": "v1.4", "magic": 661402, "date": "2026-09-10",
     "desc": ("±DI 幅度门禁 DI_GATE 5→2（入场质量对照实验，出场锁定 v1.3）：全样本 "
              "M15 +1526.7→+1943.4 PF1.26→1.31 Top5占77%→61%、M30 +879.6→+1288.2 "
              "PF1.19→1.25 Top5占134%→93%，两周期同步三赢；M15 分段三窗口全正(Δ+240/+177/+3)稳健，"
              "M30 增益前置(前半+445/后半-36/近两周19笔噪声)。>2 在六个子窗口均不劣于 >3 故取 2。"
              "实测排除 DI 金叉替代门禁/CCI>-100/CCI>100/20根突破/HH+HL 等候选(伤利或跨周期不一致)")},
    {"version": "v1.3", "magic": 661402, "date": "2026-09-06",
     "desc": ("P1 入场阈值 70/30 放宽回 80/20（撤销 v1.1 无回测依据的收紧），全样本回测 "
              "M15 +562.8→+684.7、M30 +332.3→+507.9，双周期同向为正且利润不依赖少数大赢单；"
              "P0 方向源切换(bb_mid_direction→真实bbi_direction)经 A/B 验证后撤销：真实 BBI 方向 "
              "在 M15 净亏 +462.8、仅 M30 多 +54.6，综合净亏，故维持 bb_mid_direction(SMA20斜率) "
              "作趋势反转过滤。其余候选未通过跨周期一致性检验(判过拟合)不采纳")},
    {"version": "v1.2", "magic": 661402, "date": "2026-08-28",
     "desc": "bbi_dir修正(get_indicator)、新增超买死叉止盈(K>80/触BB上轨)、优化Trailing Stop(3.0×ATR/M30)、出场优先级调整(止盈优先)"},
    {"version": "v1", "magic": 661402, "date": "2026-08-21",
     "desc": "首次发布：M30 Stoch+BBI+BB 趋势跟踪，±DI门禁，3.0×ATR trailing stop"},
]


class M30FollowAveStrategy(BaseStrategy):
    """M30 FollowAve v2.2 — Stoch+BBI+BB 趋势跟踪（带 Trailing Stop + 市场状态过滤）"""

    name = "m30_followave"
    default_timeframe = "M30"
    TIMEFRAME = "M30"
    legacy_magics = STRATEGY_LEGACY_MAGICS

    # ── 参数（回测确定）──
    DI_GATE = 2               # ±DI 差值门禁（v1.4：5→2，放宽过紧的幅度门槛）

    # ── 动量峰值衰减门禁（v2.4 新增，与 m15 v2.6 同口径）──
    # 主动 DI（多=pdi/空=ndi）在信号根(bar1)不得低于近 20 根自身峰值的 70%，
    # 拒绝「强弩之末」的深度衰减入场；序列只走 get_indicator_series，禁止内存 append。
    MOMENTUM_PEAK_WINDOW = 20
    MOMENTUM_PEAK_RATIO = 0.70

    EXIT_CONFIRM_BARS = 3     # 出场确认 K 线数（盈利阶段）
    EXIT_CONFIRM_BARS_LOSS = 2  # 转亏后加速：仅需 2 根即触发趋势反转出场
    TRAIL_ATR = 2.5           # 2.5×ATR trailing stop（v1.9：3.0→2.5，收紧锁利；分批后余仓用 1.5）

    # ── 市场状态门禁（v1.8 新增）──
    ADX_MIN = 20              # ADX ≥ 20 才允许入场（趋势市门槛，震荡市完全过滤）

    # ── 分批止盈（v1.8 优化：提前半仓 + 保本 + 余仓收紧）──
    PARTIAL_TP_ATR = 2.0      # 触及 入场价±2.0×ATR（入场冻结）时部分止盈（v1.8：3.0→2.0，提前锁利）
    PARTIAL_TP_FRAC = 0.50    # 部分止盈平仓比例（50%）
    PARTIAL_TP_MIN_LOTS = 1   # 本策略自身钩子的门槛；**保护层另强制 ≥0.02 手才分批**（0.01 手不分批）

    # ── 分批后余仓出场参数（v1.8 新增）──
    PARTIAL_TRAIL_ATR = 1.5   # 分批止盈后，余仓 trailing 收紧至 1.5×ATR（原 3.0，减半）
    PARTIAL_BE_ENABLED = True # 分批止盈后，激活保本止损（价格回吐至入场价全平余仓）

    # ── 引擎保护层档位（v2.2）──
    # 关闭「引擎 tick 级保本」：它在 1.0×ATR 就武装，早于 2.0×ATR 的分批线，等于把
    # 还没拿到分批的单子后半程钉死在入场价——趋势跑出去也吃不到。
    # 三窗 × 两入口 6/6 同时不劣，明细与代价见文件头 v2.2 段（脚本 backtest/followave_exit_diag.py）。
    # 中间档试过 0.7 / 1.4 / 关趋势反转+0.85：三窗不一致或只吃到一半增益，均未采纳。
    # 注意 0.0 只关引擎保护层；本策略自己的 ③b「分批后置保本」（PARTIAL_BE_ENABLED）不动——
    # 那条要分批完成后才武装。关引擎保本后回测 harness 的 kline 窗仍剩 13 笔 breakeven_stop，
    # MFE 中位 2.43、100% 已过分批线，截的是分批后的二段回吐，不是还没起跑的仓。
    # （③b 走 bar 收盘链，落库会记真原因 breakeven_stop；现库 0 条是因为纸面 134 笔里
    #   分批 10 笔尚无一支「分批后又回吐到入场价」，不是这条被改名。）
    PROTECTION_BE_TRIGGER_ATR = 0.0

    # ── Stoch ──
    STOCH_K_OVERBOUGHT = 80   # 入场超买阈值（K<80 才允许做多）
    STOCH_K_OVERSOLD = 20     # 入场超卖阈值（K>20 才允许做空）
    STOCH_EXIT_OVERBOUGHT = 80  # 止盈超买阈值（K>80 死叉止盈做多）
    STOCH_EXIT_OVERSOLD = 20    # 止盈超卖阈值（K<20 金叉止盈做空）

    # ── BB 触碰容差 ──
    BB_EXTREME_TOLERANCE = 3  # 接近 BB 上/下轨多少点算"触碰过"

    # ── 风控 ──
    FIXED_LOTS = 0.01
    MAX_SLIPPAGE = 30

    # ── v1.7 出场状态持久化（沿用）──
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0  # 节流：每 15s 最多落盘一次（入场/出场强制刷除外）
    STATE_MAX_AGE = 48 * 3600    # TTL 48h：超期 ticket 自动清理
    STATE_MAX_TICKETS = 50       # 单策略最多保留 50 个 ticket（防文件膨胀）

    # 禁用 BaseStrategy 的默认出场
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False

    # v2.0：移除 _verify_entry —— 信号基于已闭合 K 线(candles[-2])生成，
    # 验票却检查未完成 K 线(candles[-1])方向，两者天然矛盾导致大量废票。
    # 运动员 Athlete 在无 _verify_entry 时默认 return True，第一 tick 直接开仓。

    def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
        super().__init__(bridge, magic, timeframe)
        self._exit_state: dict = {}
        self._last_exit_detail: Optional[dict] = None   # v1.6：出场归因（引擎读取写入 trades.exit_detail）
        # v1.7 持久化基础设施
        self._state_lock = threading.Lock()
        self._last_flush_ts = 0.0
        self._state_warned = False
        self._load_state()  # 从磁盘恢复出场状态

    # ─────────────── v1.7 出场状态持久化 ───────────────

    def _state_path(self) -> str:
        """返回状态文件路径"""
        return os.path.join(self.STATE_DIR, f"{self.name}_exit_state.json")

    def _load_state(self):
        """引擎启动时从磁盘恢复出场状态（48h TTL，超期自动丢弃）"""
        path = self._state_path()
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = time.time()
            restored = {}
            for ticket, state in data.items():
                saved_at = state.get("saved_at", 0)
                if now - saved_at < self.STATE_MAX_AGE:
                    restored[ticket] = state
            if restored:
                self._exit_state = restored
                logger.info(f"[{self.name}] 恢复出场状态 {len(restored)} 个 ticket（v1.7 持久化）")
        except Exception as e:
            logger.warning(f"[{self.name}] 加载出场状态失败: {e}")

    def _flush_state(self, force: bool = False):
        """将 _exit_state 落盘（15s 节流 + 48h 过期清理 + 50 ticket 上限）"""
        with self._state_lock:
            now = time.time()
            if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                return
            # 清理过期 + 限制数量
            cleaned = {}
            for ticket, state in self._exit_state.items():
                saved_at = state.get("saved_at", 0)
                if now - saved_at < self.STATE_MAX_AGE:
                    cleaned[ticket] = state
            if len(cleaned) > self.STATE_MAX_TICKETS:
                sorted_tickets = sorted(cleaned.keys(),
                                        key=lambda t: cleaned[t].get("saved_at", 0))
                cleaned = {t: cleaned[t] for t in sorted_tickets[-self.STATE_MAX_TICKETS:]}
            if cleaned != self._exit_state:
                self._exit_state = cleaned
            # 原子写
            path = self._state_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._exit_state, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            self._last_flush_ts = now

    # ─────────────── 辅助 ───────────────

    def _get_bb(self) -> Optional[dict]:
        bb = self.get_indicator("bb")
        if isinstance(bb, dict) and "mid" in bb:
            return bb
        return None

    def _compute_stoch_completed(self) -> Optional[tuple]:
        """已完成 K 线的 Stoch(5,3,3)，返回 (k_curr, d_curr, k_prev, d_prev)。

        curr = bar1(已闭合)，prev = bar2。均由 DataFactory 基于已闭合 K 线预算
        （stoch_5_3_3 取当前；stoch_k_prev/stoch_d_prev 取前一根），不再自算。
        """
        st = self.get_indicator("stoch_5_3_3")
        if not st:
            return None
        k = st.get("k")
        d = st.get("d")
        k_prev = self.get_indicator("stoch_k_prev")
        d_prev = self.get_indicator("stoch_d_prev")
        if None in (k, d, k_prev, d_prev):
            return None
        return float(k), float(d), float(k_prev), float(d_prev)

    def _momentum_peak_ratio(self, active_di: float, name: str) -> float:
        """v2.4 动量峰值衰减门禁：返回 主动DI(bar1) / 近20根同名DI峰值。

        name = "pdi"（多）或 "ndi"（空）。序列走 get_indicator_series（旧→新，
        末项=当前 bar1），与研究脚本 momentum_ok 同口径：peak=max(近 window 根含信号根)，
        ratio = active_di / peak。数据不足（长度<2）、峰值<=0 或读取异常时返回 1.0
        （= 无衰减证据，放行；避免启动初期误杀）。恒返回 float 供 gate 自报展示。
        """
        try:
            seq = self.get_indicator_series(name, self.MOMENTUM_PEAK_WINDOW)
        except Exception as e:  # noqa: BLE001 —— 序列异常不阻塞交易，降级放行
            logger.debug(f"[{self.name}] 动量序列读取失败，门禁放行: {e}")
            return 1.0
        if not seq or len(seq) < 2:
            return 1.0
        try:
            peak = max(float(v) for v in seq if v is not None)
        except (ValueError, TypeError):
            return 1.0
        if peak <= 0:
            return 1.0
        return float(active_di) / peak

    # ─────────────── 入场逻辑（v1.8 新增 ADX 门禁）───────────────

    def generate_signal(self) -> Optional[tuple]:
        candles = self.candles
        if len(candles) < 30:
            return None

        # 使用已完成 K 线（candles[-2]）
        completed = candles[-2]
        close = completed.close
        bbi = self.get_indicator("bbi")
        bb = self._get_bb()
        pdi = self.get_indicator("pdi")
        ndi = self.get_indicator("ndi")
        adx = self.get_indicator("adx")  # v1.8 新增：ADX 市场状态

        if any(v is None for v in [bbi, pdi, ndi, bb, adx]):
            return None

        # ── v1.8 市场状态门禁：ADX < 20 视为震荡市，完全不入场 ──
        if adx < self.ADX_MIN:
            return None

        # 计算已完成 K 线的 Stoch 穿越检测
        stoch_vals = self._compute_stoch_completed()
        if stoch_vals is None:
            return None
        stoch_k, stoch_d, stoch_k_prev, stoch_d_prev = stoch_vals

        bb_mid = bb.get("mid", 0)

        # ── ±DI 门禁（v1.4：幅度门槛放宽到 2；方向仍由下方 pdi/ndi 大小决定）──
        di_diff = abs(pdi - ndi)
        if di_diff <= self.DI_GATE:
            return None

        # ── 多头：+DI > -DI, 价格>BBI, Stoch金叉穿越, K<80, 价格>=BB中轨 ──
        if pdi > ndi:
            golden_cross = (stoch_k > stoch_d and stoch_k_prev <= stoch_d_prev)
            if close > bbi and golden_cross and stoch_k < self.STOCH_K_OVERBOUGHT and close >= bb_mid:
                # v2.4 动量峰值衰减门禁：pdi 近20根峰值比不足 0.70 直接拒绝（强弩之末）
                mom_ratio = self._momentum_peak_ratio(pdi, "pdi")
                if mom_ratio < self.MOMENTUM_PEAK_RATIO:
                    logger.info(f"[{self.name}] 动量门禁拒绝做多: pdi={pdi:.1f} "
                                f"近{self.MOMENTUM_PEAK_WINDOW}根峰值比={mom_ratio:.3f} "
                                f"< {self.MOMENTUM_PEAK_RATIO}")
                    return None
                logger.info(f"[{self.name}] 信号做多: ADX={adx:.1f}≥{self.ADX_MIN} "
                            f"+DI={pdi:.1f} > -DI={ndi:.1f} "
                            f"BBI={bbi:.2f} StochK={stoch_k:.1f} close={close:.2f} "
                            f"峰值比={mom_ratio:.3f}")
                return (OrderType.BUY, 1, 0, ["FOLLOWAVE-LONG"], [], {
                    "bbi": round(bbi, 2), "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
                    "pdi": round(pdi, 1), "ndi": round(ndi, 1), "bb_mid": round(bb_mid, 2),
                    "adx": round(adx, 1)
                }, None, {
                    "long": [
                        self.gate("adx_min", "ADX 趋势门槛", value=round(adx, 1),
                                  threshold=self.ADX_MIN,
                                  desc=f"ADX ≥ {self.ADX_MIN} 才入场（震荡市完全不交易）",
                                  pass_=adx >= self.ADX_MIN),
                        self.gate("di_diff", "±DI 动能差", value=round(di_diff, 1),
                                  threshold=self.DI_GATE,
                                  desc=f"±DI 的绝对差须大于 {self.DI_GATE}",
                                  pass_=di_diff > self.DI_GATE),
                        self.gate("price_bbi", "收盘 vs BBI", value=round(close, 2),
                                  threshold=round(bbi, 2),
                                  desc="多头须收在 BBI 之上", pass_=close > bbi),
                        self.gate("stoch_cross", "Stoch %K vs %D", value=round(stoch_k, 1),
                                  threshold=round(stoch_d, 1),
                                  desc=f"金叉且 K<{self.STOCH_K_OVERBOUGHT} 未超买；"
                                       f"收盘须 ≥ BB 中轨 {round(bb_mid, 2)}",
                                  pass_=golden_cross and stoch_k < self.STOCH_K_OVERBOUGHT
                                  and close >= bb_mid),
                        self.gate("pdi_peak_ratio", "主动DI峰值衰减", value=round(mom_ratio, 3),
                                  threshold=self.MOMENTUM_PEAK_RATIO,
                                  desc=f"多头 pdi 须 ≥ 近 {self.MOMENTUM_PEAK_WINDOW} 根自身峰值的 "
                                       f"{self.MOMENTUM_PEAK_RATIO:.2f}，拒深度衰减后的强弩之末入场",
                                  pass_=mom_ratio >= self.MOMENTUM_PEAK_RATIO),
                    ],
                    "short": [],
                })

        # ── 空头：-DI > +DI, 价格<BBI, Stoch死叉穿越, K>20, 价格<=BB中轨 ──
        else:
            death_cross = (stoch_k < stoch_d and stoch_k_prev >= stoch_d_prev)
            if close < bbi and death_cross and stoch_k > self.STOCH_K_OVERSOLD and close <= bb_mid:
                # v2.4 动量峰值衰减门禁：ndi 近20根峰值比不足 0.70 直接拒绝（强弩之末）
                mom_ratio = self._momentum_peak_ratio(ndi, "ndi")
                if mom_ratio < self.MOMENTUM_PEAK_RATIO:
                    logger.info(f"[{self.name}] 动量门禁拒绝做空: ndi={ndi:.1f} "
                                f"近{self.MOMENTUM_PEAK_WINDOW}根峰值比={mom_ratio:.3f} "
                                f"< {self.MOMENTUM_PEAK_RATIO}")
                    return None
                logger.info(f"[{self.name}] 信号做空: ADX={adx:.1f}≥{self.ADX_MIN} "
                            f"-DI={ndi:.1f} > +DI={pdi:.1f} "
                            f"BBI={bbi:.2f} StochK={stoch_k:.1f} close={close:.2f} "
                            f"峰值比={mom_ratio:.3f}")
                return (OrderType.SELL, 0, 1, [], ["FOLLOWAVE-SHORT"], {
                    "bbi": round(bbi, 2), "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
                    "pdi": round(pdi, 1), "ndi": round(ndi, 1), "bb_mid": round(bb_mid, 2),
                    "adx": round(adx, 1)
                }, None, {
                    "long": [],
                    "short": [
                        self.gate("adx_min", "ADX 趋势门槛", value=round(adx, 1),
                                  threshold=self.ADX_MIN,
                                  desc=f"ADX ≥ {self.ADX_MIN} 才入场（震荡市完全不交易）",
                                  pass_=adx >= self.ADX_MIN),
                        self.gate("di_diff", "±DI 动能差", value=round(di_diff, 1),
                                  threshold=self.DI_GATE,
                                  desc="-DI 强于 +DI 且 ±DI 绝对差须大于门槛",
                                  pass_=di_diff > self.DI_GATE),
                        self.gate("price_bbi", "收盘 vs BBI", value=round(close, 2),
                                  threshold=round(bbi, 2),
                                  desc="空头须收在 BBI 之下", pass_=close < bbi),
                        self.gate("stoch_cross", "Stoch %K vs %D", value=round(stoch_k, 1),
                                  threshold=round(stoch_d, 1),
                                  desc=f"死叉且 K>{self.STOCH_K_OVERSOLD} 未超卖；"
                                       f"收盘须 ≤ BB 中轨 {round(bb_mid, 2)}",
                                  pass_=death_cross and stoch_k > self.STOCH_K_OVERSOLD
                                  and close <= bb_mid),
                        self.gate("pdi_peak_ratio", "主动DI峰值衰减", value=round(mom_ratio, 3),
                                  threshold=self.MOMENTUM_PEAK_RATIO,
                                  desc=f"空头 ndi 须 ≥ 近 {self.MOMENTUM_PEAK_WINDOW} 根自身峰值的 "
                                       f"{self.MOMENTUM_PEAK_RATIO:.2f}，拒深度衰减后的强弩之末入场",
                                  pass_=mom_ratio >= self.MOMENTUM_PEAK_RATIO),
                    ],
                })

        return None

    # ─────────────── SL/TP ───────────────

    def get_dynamic_sl_tp(self, direction: str, entry_price: float, atr_val: float = None,
                          position_type: str = "entry") -> tuple[float, float]:
        """宽止损兜底（BB 下轨止损更灵敏，但用 ATR 兜底）"""
        if atr_val is None:
            atr_val = self.get_indicator("atr") or 10.0
        if atr_val <= 0:
            atr_val = 10.0
        stop_dist = max(atr_val * 3.0, 30.0)
        if direction == OrderType.BUY:
            return round(entry_price - stop_dist, 2), 0
        else:
            return round(entry_price + stop_dist, 2), 0

    # ─────────────── 出场逻辑（v1.8 优化：分批后 BE + 余仓 Trail 减半）───────────────

    def mark_extreme_entry(self, ticket: int | str):
        """引擎告知入场已成交，初始化出场状态（幂等：已有状态不覆盖）

        partial_atr 在入场时冻结 ATR（回测口径 c[eb-1]['atr']），供分批止盈算触发距离，
        避免 ATR 随时间漂移导致触发价不一致。
        """
        self._last_exit_detail = None   # v1.6：新仓出生即清空，防上一笔出场归因串到本笔
        if str(ticket) in self._exit_state:
            return
        self._exit_state[str(ticket)] = {
            "exit_count": 0,
            "trail_peak": None,
            "last_bar_time": None,
            "touched_bb_extreme": False,
            "partial_done": False,
            "partial_atr": self.get_indicator("atr"),
            "saved_at": time.time(),  # v1.7 持久化时间戳
        }
        self._flush_state(force=True)  # v1.7 立即落盘

    def check_partial_exit(self, position, bid: float, ask: float) -> float:
        """分批止盈（引擎可选钩子）：返回平仓比例 0~1（0 = 不动作）。

        规则（v1.8 优化）：
        已闭合 bar1 收盘达 入场价 ± PARTIAL_TP_ATR×ATR(入场冻结=2.0×ATR) 时平掉 PARTIAL_TP_FRAC(50%)。
        触发后：(1) 激活保本止损 (BE) —— 价格回吐至入场价全平余仓
                (2) 余仓 trailing 收紧 —— TRAIL_ATR 3.0→1.5×ATR
        触发判定用已闭合 K 线（未形成 bar 不参与），每笔仅触发一次（partial_done 守卫）。
        """
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._exit_state.get(ticket)
        if state is None or state.get("partial_done"):
            return 0.0

        candles = self.candles
        if not candles or len(candles) < 3:
            return 0.0
        close = candles[-2].close          # 已闭合 bar1，无重绘

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        entry = getattr(position, 'open_price', None)
        if not entry or entry <= 0:
            return 0.0

        # 手数不足以拆分 → 放弃分批，交由常规出场
        if float(getattr(position, 'volume', 0) or 0) < 0.01 * self.PARTIAL_TP_MIN_LOTS:
            return 0.0

        atr = state.get("partial_atr")
        if atr is None or atr <= 0:
            atr = self.get_indicator("atr")       # 兜底：入场时缓存未就绪则此刻补抓
            if atr is None or atr <= 0:
                return 0.0
            state["partial_atr"] = atr

        dist = self.PARTIAL_TP_ATR * atr
        reached = (close - entry) >= dist if is_buy else (entry - close) >= dist
        if not reached:
            return 0.0

        state["partial_done"] = True
        self._flush_state(force=True)  # v1.7 分批止盈落盘
        logger.info(f"[{self.name}] 分批止盈 {self.PARTIAL_TP_FRAC * 100:.0f}% "
                    f"{'LONG' if is_buy else 'SHORT'}: entry={entry:.2f} close={close:.2f} "
                    f"触发={self.PARTIAL_TP_ATR}×ATR({atr:.2f})={dist:.2f} "
                    f"→ 余仓激活保本+Trail收紧({self.PARTIAL_TRAIL_ATR}×ATR)")
        return self.PARTIAL_TP_FRAC

    def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
        """趋势反转出场 + BB 硬止损 + Trailing Stop（全部基于已完成 K 线）。

        v1.8 逻辑：
        - 若已触发分批止盈 (partial_done=True)：
            * 余仓 trailing 用 PARTIAL_TRAIL_ATR=1.5×ATR（收紧锁利）
            * 激活保本止损 (BE)：价格回吐至 entry_price 时全平
        - 未分批：原 TRAIL_ATR=3.0×ATR，无保本
        """
        ticket = str(getattr(position, 'ticket', id(position)))
        state = self._exit_state.get(ticket)
        if state is None:
            return False

        candles = self.candles
        if not candles or len(candles) < 3:
            return False

        # 使用已完成 K 线（candles[-2]）
        completed = candles[-2]
        completed_time = completed.time
        close = completed.close
        high = completed.high
        low = completed.low

        # 同一根已完成 K 线只处理一次，避免重复触发
        if state.get("last_bar_time") == completed_time:
            return False

        is_buy = (getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY'))
        entry = getattr(position, 'open_price', None)

        bbi = self.get_indicator("bbi")
        bb = self._get_bb()
        if bbi is None or bb is None:
            return False

        bb_bot = bb.get("lower", 0)
        bb_top = bb.get("upper", 0)
        atr_val = self.get_indicator("atr") or 10.0

        # BBI 斜率方向（直接从 DataFactory 缓存读取 bb_mid_direction = SMA20 斜率）
        bbi_dir = self.get_indicator("bb_mid_direction") or "flat"

        # 标记已处理此 K 线
        state["last_bar_time"] = completed_time

        # Stoch 穿越（用于超买/超卖止盈）
        stoch_vals = self._compute_stoch_completed()

        # v1.8：判断是否已分批止盈，决定 trailing 倍数与保本
        partial_done = state.get("partial_done", False)
        trail_mult = self.PARTIAL_TRAIL_ATR if partial_done else self.TRAIL_ATR
        be_enabled = self.PARTIAL_BE_ENABLED and partial_done

        if is_buy:
            # 更新 trailing peak（用已完成 K 线的 high）
            if state["trail_peak"] is None or high > state["trail_peak"]:
                state["trail_peak"] = high
                self._flush_state(force=True)  # v1.7 峰值更新落盘

            # 标记是否触碰过 BB 上轨（high 接近上轨即算）
            if high >= bb_top - self.BB_EXTREME_TOLERANCE:
                state["touched_bb_extreme"] = True

            # ① 超买死叉止盈：曾触 BB 上轨 + Stoch K>80 死叉
            if state["touched_bb_extreme"] and stoch_vals is not None:
                k_curr, d_curr, k_prev, d_prev = stoch_vals
                if k_curr < d_curr and k_prev >= d_prev and k_curr > self.STOCH_EXIT_OVERBOUGHT:
                    logger.info(f"[{self.name}] 超买死叉止盈 LONG: StochK={k_curr:.1f} 死叉 "
                                f"K>{self.STOCH_EXIT_OVERBOUGHT} 曾触BB上轨={bb_top:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "stoch_cross_tp", "side": "LONG",
                        "k": round(k_curr, 2), "d": round(d_curr, 2),
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True

            # ② 趋势反转止盈：close < BBI + BBI 斜率向下，连续 N 根
            if close < bbi and bbi_dir == "down":
                # 亏损加速：浮亏时仅需 2 根确认（盈利阶段仍用 3）
                _loss_threshold = (
                    self.EXIT_CONFIRM_BARS_LOSS
                    if entry and float(entry) > close
                    else self.EXIT_CONFIRM_BARS
                )
                state["exit_count"] += 1
                if state["exit_count"] >= _loss_threshold:
                    logger.info(f"[{self.name}] 趋势反转 LONG: close={close:.2f} < BBI={bbi:.2f} "
                                f"BBI斜率={bbi_dir} 连续{state['exit_count']}根")
                    self._last_exit_detail = {
                        "exit_type": "trend_reversal", "side": "LONG",
                        "close": round(close, 2), "bbi": round(bbi, 2),
                        "bars": state["exit_count"],
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True
            else:
                state["exit_count"] = 0

            # ③ BB 硬止损（已完成 K 线收盘低于下轨）
            if close < bb_bot:
                logger.info(f"[{self.name}] BB硬止损 LONG: close={close:.2f} < BB下轨={bb_bot:.2f}")
                self._last_exit_detail = {
                    "exit_type": "bb_hard_stop", "side": "LONG",
                    "close": round(close, 2), "bb": round(bb_bot, 2),
                    "partial": bool(partial_done)}
                self._flush_state(force=True)  # v1.7 出场前落盘
                return True

            # v1.8 保本止损（BE）：仅分批后生效，价格回吐至 entry_price 全平
            if be_enabled and entry is not None and entry > 0 and close <= entry:
                logger.info(f"[{self.name}] 保本止损 BE LONG: close={close:.2f} ≤ entry={entry:.2f} "
                            f"(分批后激活)")
                self._last_exit_detail = {
                    "exit_type": "breakeven_stop", "side": "LONG",
                    "close": round(close, 2), "entry": round(entry, 2),
                    "partial": bool(partial_done)}
                self._flush_state(force=True)
                return True

            # ④ Trailing stop：从最高点回撤 TRAIL_ATR×ATR（分批后用 1.5，未分批用 3.0）
            if trail_mult > 0 and state["trail_peak"] is not None:
                trail_stop = state["trail_peak"] - trail_mult * atr_val
                if close < trail_stop:
                    logger.info(f"[{self.name}] Trailing LONG ({'余仓' if partial_done else '全仓'}): "
                                f"close={close:.2f} < peak={state['trail_peak']:.2f} - "
                                f"{trail_mult}×ATR={trail_stop:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "trail_stop", "side": "LONG",
                        "close": round(close, 2), "peak": round(state["trail_peak"], 2),
                        "atr": round(atr_val, 2), "mult": trail_mult,
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True

        else:  # SHORT
            # 更新 trailing peak（用已完成 K 线的 low）
            if state["trail_peak"] is None or low < state["trail_peak"]:
                state["trail_peak"] = low
                self._flush_state(force=True)  # v1.7 峰值更新落盘

            # 标记是否触碰过 BB 下轨（low 接近下轨即算）
            if low <= bb_bot + self.BB_EXTREME_TOLERANCE:
                state["touched_bb_extreme"] = True

            # ① 超卖金叉止盈：曾触 BB 下轨 + Stoch K<20 金叉
            if state["touched_bb_extreme"] and stoch_vals is not None:
                k_curr, d_curr, k_prev, d_prev = stoch_vals
                if k_curr > d_curr and k_prev <= d_prev and k_curr < self.STOCH_EXIT_OVERSOLD:
                    logger.info(f"[{self.name}] 超卖金叉止盈 SHORT: StochK={k_curr:.1f} 金叉 "
                                f"K<{self.STOCH_EXIT_OVERSOLD} 曾触BB下轨={bb_bot:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "stoch_cross_tp", "side": "SHORT",
                        "k": round(k_curr, 2), "d": round(d_curr, 2),
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True

            # ② 趋势反转止盈：close > BBI + BBI 斜率向上，连续 N 根
            if close > bbi and bbi_dir == "up":
                # 亏损加速：浮亏时仅需 2 根确认（盈利阶段仍用 3）
                _loss_threshold = (
                    self.EXIT_CONFIRM_BARS_LOSS
                    if entry and float(entry) < close
                    else self.EXIT_CONFIRM_BARS
                )
                state["exit_count"] += 1
                if state["exit_count"] >= _loss_threshold:
                    logger.info(f"[{self.name}] 趋势反转 SHORT: close={close:.2f} > BBI={bbi:.2f} "
                                f"BBI斜率={bbi_dir} 连续{state['exit_count']}根")
                    self._last_exit_detail = {
                        "exit_type": "trend_reversal", "side": "SHORT",
                        "close": round(close, 2), "bbi": round(bbi, 2),
                        "bars": state["exit_count"],
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True
            else:
                state["exit_count"] = 0

            # ③ BB 硬止损（已完成 K 线收盘高于上轨）
            if close > bb_top:
                logger.info(f"[{self.name}] BB硬止损 SHORT: close={close:.2f} > BB上轨={bb_top:.2f}")
                self._last_exit_detail = {
                    "exit_type": "bb_hard_stop", "side": "SHORT",
                    "close": round(close, 2), "bb": round(bb_top, 2),
                    "partial": bool(partial_done)}
                self._flush_state(force=True)  # v1.7 出场前落盘
                return True

            # v1.8 保本止损（BE）：仅分批后生效，价格回吐至 entry_price 全平
            if be_enabled and entry is not None and entry > 0 and close >= entry:
                logger.info(f"[{self.name}] 保本止损 BE SHORT: close={close:.2f} ≥ entry={entry:.2f} "
                            f"(分批后激活)")
                self._last_exit_detail = {
                    "exit_type": "breakeven_stop", "side": "SHORT",
                    "close": round(close, 2), "entry": round(entry, 2),
                    "partial": bool(partial_done)}
                self._flush_state(force=True)
                return True

            # ④ Trailing stop：从最低点回撤 TRAIL_ATR×ATR（分批后用 1.5，未分批用 3.0）
            if trail_mult > 0 and state["trail_peak"] is not None:
                trail_stop = state["trail_peak"] + trail_mult * atr_val
                if close > trail_stop:
                    logger.info(f"[{self.name}] Trailing SHORT ({'余仓' if partial_done else '全仓'}): "
                                f"close={close:.2f} > peak={state['trail_peak']:.2f} + "
                                f"{trail_mult}×ATR={trail_stop:.2f}")
                    self._last_exit_detail = {
                        "exit_type": "trail_stop", "side": "SHORT",
                        "close": round(close, 2), "peak": round(state["trail_peak"], 2),
                        "atr": round(atr_val, 2), "mult": trail_mult,
                        "partial": bool(partial_done)}
                    self._flush_state(force=True)  # v1.7 出场前落盘
                    return True

        return False


# 兼容旧类名（scanner 会识别这个名字）
FollowAveStrategy = M30FollowAveStrategy
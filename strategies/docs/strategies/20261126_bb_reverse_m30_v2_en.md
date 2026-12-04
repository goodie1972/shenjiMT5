---
name: bb_reverse_m30
magic: 662108
type: Reversal + Trend
display: BB Reverse M30 v2 — Three-Branch Entry (strict outer-rail) + v4 Momentum Exit
desc: M30 Bollinger strategy. Entry three-branch at bar1: rising ADX>=40 high-level reversal on exhaustion/two-bar reverse or trend-follow on rising active DI; falling ADX requires real outer-rail touch before 8-combo; rising ADX<40 uses 8-combo. v4 momentum exit: trend same-rail with fading momentum halves, counter-trend at mid halves if momentum holds / fully exits if fading; 1.0xATR stop, 48-bar timeout
display_en: BB Reverse M30 v2 — Three-Branch Entry (strict outer-rail) + v4 Momentum Exit
desc_en: M30 Bollinger strategy. Three-branch entry: at rising ADX>=40 high-level reversal on exhaustion/two-bar reverse or trend-follow on rising active DI; falling ADX requires a real outer-rail touch before 8-combo; rising ADX<40 uses 8-combo. v4 exit splits by momentum: trend same-rail with fading momentum halves, counter-trend at mid halves if momentum holds / fully exits if fading; 1.0xATR stop, 48-bar timeout
category: Reversal
comfort_zone_cn: ADX升>=40 的衰竭/两K反向；ADX降先触外轨的8组合；动能明确(ADX与持仓DI同向增强)时顺势续持
comfort_zone_en: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo after outer-rail touch; trend continuation when momentum (ADX and position DI) is aligned and rising
---

# BB Reverse · M30 · v2

> **Difference from H1**: H1 uses "mid-band entry + base exit"; M30 uses "strict outer-rail entry +
> v4 momentum exit". Both share `bb_reverse_core.py`, differing only in
> `STRICT_RAIL / EXIT_MODE / K_SL / TIMEOUT_BARS / magic`.

## Basic info

| Item | Value |
|------|-------|
| Name | bb_reverse_m30 |
| Version / Magic | **v2 / 662108** (v1's 662106 never pooled, backed up) |
| Timeframe / Max positions | M30 / 2 |
| File | `strategies/20261126_bb_reverse_m30_v2.py` |
| Shared logic | `strategies/bb_reverse_core.py` (`BBReverseMixin`, not registered) |
| State | `data/strategy_state/bb_reverse_m30_exit_state.json` (atomic + 15s throttle + 7d TTL) |
| Indicators | EA-supplied `adx/pdi/ndi/bb/atr` + bar1 OHLC series; bar1 read-only |
| Stop / Take profit | SL = 1.0×ATR (frozen at entry bar1); K_TP=99 (disable engine ATR take-profit) |
| Protection | `PROTECTION_TICK=False` |
| Specification | `research/bb_primary_strategy_spec.md` §28 |
| Status | Pooled and loaded at 22:34 on 2026-11-26, paper observation |

## Entry logic (signal bar = bar1, fills next bar)

Same three branches as H1, with one difference: **branch B (falling ADX) requires `STRICT_RAIL=True` —
a real touch of the upper/lower rail first**; mid-band is not an entry point. See H1 doc for variables.

| Branch | Condition | Action |
|---|---|---|
| A High | `v1 and adx>=40` | Exhaustion / two-bar reverse → reverse (short upper / long lower); else `v3` → trend-follow; otherwise no trade |
| B Falling | `not v1` | **Must touch upper/lower rail first**, then 8-combo direction (mid-band trades blocked) |
| C Low rising | `v1 and adx<40` | 8-combo direction; `v3` → TREND else FADE |

8-combo mapping and "type A long-only, never reversed" ruling are identical to the H1 doc.

## Exit logic v4 (momentum split)

**Momentum**: `momentum_ok = (adx >= entry_adx) and (position DI >= entry DI)`.

| Family | Trigger | Momentum holds | Momentum fades |
|---|---|---|---|
| Trend (TREND/HI_TREND) | Retouch same rail (long touches upper / short touches lower) | Hold full | **Half exit** |
| Counter (FADE/HI_REVERSE) | Reaches mid band (range crosses mid) | **Half exit** | **Full exit** |

Additional rules:

- Flat 3 bars: no action yet and mid touched for 3 bars → forced half exit.
- Leave BB: close breaks outside band against position → full exit.
- Opposite rail: target rail touched → remaining position fully closed (takes priority over momentum split).
- Hard stop: `entry ∓ 1.0×ATR (frozen)`, server-side, absolute priority.
- Timeout: 48 M30 bars → full exit.
- No exit on the entry bar.
- Half exit fires once per position (`partial_bar` dedup); remaining position stays in the state machine; child ticket `ticketp1`.

## Rationale (2x2 matrix + modeD)

| Entry \ Exit | base | v4 |
|---|---|---|
| **Strict (this)** | +1425 PF1.213 | **+1112 PF1.197** ✅ |
| Mid-band included | +1603 PF1.175 | +1018 PF1.146 |

- Mid-band+v4 (+1018) is **worse** than strict+v4 (+1112), hence strict entry for M30.
- Strict+base has higher net (+1425), but user ruled to adopt v4 momentum exit (aligns with
  "trend momentum decay reduces, counter-trend mid split" intent), trading net for risk structure.
- modeD (trend-only reversal) gives +198.5 relative to no-reversal on M30 (strict), but negative on
  H1/M15; not enabled.

## Risk and observation

- Closed bar1 only; fills next bar, no lookahead; per-bar dedup, per-ticket persisted state.
- v4 half exit depends on global `partial_exit_enabled=true` (currently on); if disabled, half logic fails.
- Paper market fills + child tickets, so results differ from backtest limit-price assumptions.
- Evaluate M15 rollout or modeD only after sufficient observation.

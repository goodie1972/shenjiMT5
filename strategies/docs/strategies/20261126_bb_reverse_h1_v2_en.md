---
name: bb_reverse_h1
magic: 662107
type: Reversal + Trend
display: BB Reverse H1 v2 — Three-Branch Entry (mid-band included) + Hold to Opposite Rail
desc: H1 Bollinger strategy. Three-branch entry at bar1: rising ADX>=40 high-level reversal on exhaustion/two-bar reverse or trend-follow on rising active DI; falling ADX 8-combo (mid-band FADE kept); rising ADX<40 8-combo. Exit holds to opposite rail with mid_seen gate, 1.5xATR stop, 24-bar timeout
desc_en: H1 Bollinger strategy. Three-branch entry: at rising ADX>=40, high-level reversal on exhaustion/two-bar reverse or trend-follow on rising active DI; falling ADX uses 8-combo (mid-band FADE kept); rising ADX<40 uses 8-combo. Exit holds to opposite rail with mid_seen gate, 1.5xATR stop, 24-bar timeout
display_en: BB Reverse H1 v2 — Three-Branch Entry (mid-band included) + Hold to Opposite Rail
category: Reversal
comfort_zone_cn: ADX升>=40 的衰竭/两K反向；ADX降的8组合(含中轨做空，下跌段贡献主要利润)；1.5×ATR 止损空间充足
comfort_zone_en: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo (incl. mid-band shorts, main profit in downtrend); adequate 1.5xATR stop room
---

# BB Reverse · H1 · v2

> **Difference from bb_osc**: bb_osc uses a U/D chained BB state machine (rail → mid → opposite rail).
> This strategy, per user ruling, treats all three bands as decision points bound to trade direction.
> It is independent with its own magic and does not modify bb_osc.

## Basic info

| Item | Value |
|------|-------|
| Name | bb_reverse_h1 |
| Version / Magic | **v2 / 662107** (v1's 662105 never pooled, backed up) |
| Timeframe / Max positions | H1 / 2 |
| File | `strategies/20261126_bb_reverse_h1_v2.py` |
| Shared logic | `strategies/bb_reverse_core.py` (`BBReverseMixin`, not registered) |
| State | `data/strategy_state/bb_reverse_h1_exit_state.json` (atomic + 15s throttle + 7d TTL) |
| Indicators | EA-supplied `adx/pdi/ndi/bb/atr` + bar1 OHLC series; bar1 read-only |
| Stop / Take profit | SL = 1.5×ATR (frozen at entry bar1); K_TP=99 (disable engine ATR take-profit) |
| Protection | `PROTECTION_TICK=False` (strategy-managed exits, engine protection does not hijack) |
| Specification | `research/bb_primary_strategy_spec.md` §28 |
| Status | Pooled and loaded at 22:34 on 2026-11-26, paper observation |

## Entry logic (signal bar = closed bar1, fills next bar)

Reads bar1 `adx/pdi/ndi/bb(upper/mid/lower)/high/low/close/open`; active DI uses same-variable
comparison: `v1 = adx>prev_adx`, `v2 = pdi>ndi`, `v3 = (v2?pdi:ndi) > same var prev bar`.

| Branch | Condition | Action |
|---|---|---|
| A High | `v1 and adx>=40` | Long wick exhaustion (wick>=50%) or two-bar reverse (prev close outside rail + this close inside + opposite) → **reverse**: short at upper / long at lower; else `v3` → **trend-follow**; otherwise no trade |
| B Falling | `not v1` | User 8-combo direction; `STRICT_RAIL=False` → **mid-band entry allowed** (FADE) |
| C Low rising | `v1 and adx<40` | User 8-combo direction; `v3` → TREND else FADE |

User 8-combo (v1,v2,v3):

```
up + pdi>ndi + DI_up    -> long       up + pdi>ndi + DI_down  -> no trade
up + pdi<ndi + DI_up    -> short      up + pdi<ndi + DI_down  -> no trade
down + pdi>ndi + DI_up  -> no trade  down + pdi>ndi + DI_down -> short
down + pdi<ndi + DI_up  -> short     down + pdi<ndi + DI_down -> long
```

Type A (up + pdi>ndi + DI_up) is **long-only, never reversed** (user ruling).

## Exit logic

base mode: **middle band does not exit**, only records (price crossing mid sets `mid_seen`).

1. **Opposite-rail take profit**: long `high>=upper`, short `low<=lower`, with `mid_seen=True` → market close.
2. **Hard stop**: `entry ∓ 1.5×ATR (frozen at entry bar1)`, server-side.
3. **Timeout**: no opposite rail within 24 H1 bars → close.
4. No exit decision on the entry bar itself.

## Rationale (2x2 matrix)

| Entry \ Exit | base | v4 |
|---|---|---|
| Strict (touch outer rail first) | +3383 PF1.414 | +2504 PF1.386 |
| **Mid-band included (this)** | **+5025 PF1.442** ✅ | +2633 PF1.329 |

H1 mid-band+base is best of four cells, all three segments positive. The 249 mid-only trades are
all "falling ADX + mid-band short" and contribute +1641.7 under base; only +128.9 under v4
(retention 7.9%), so v4 is **not combined**.

## Risk and observation

- All decisions read closed bar1; fills next bar, no lookahead.
- Exit state persisted; independent per ticket.
- Paper fills at **market**, so results differ from backtest limit-price assumptions.
- Mid-band shorts rely on downtrend; re-evaluate if regime turns bullish.
- Evaluate modeD (trend-only reversal) or M15 rollout only after sufficient observation.

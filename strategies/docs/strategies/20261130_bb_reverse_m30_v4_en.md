---
name: bb_reverse_m30
magic: 662108
type: Reversal + Trend
display: BB Reverse M30 v4 — Three-Branch Entry (outer rails + total gate) + v4 Momentum Exit
desc: M30 Bollinger strategy. Three-branch entry: at rising ADX>=40 high-level reversal or trend-follow; falling ADX uses 8-combo; rising ADX<40 uses 8-combo. v3 adds a total gate blocking all mid-band entries; v4 fixes the DI direction backfill bug. v4 momentum exit: trend same-rail with fading momentum halves, counter-trend at mid halves if momentum holds / fully exits if fading; 1.0xATR stop, 48-bar timeout
display_en: BB Reverse M30 v4 — Three-Branch Entry (outer rails + total gate) + v4 Momentum Exit
category: Reversal
comfort_zone_cn: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo at outer rails; trend continuation when momentum is aligned and rising
comfort_zone_en: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo at outer rails; trend continuation when momentum is aligned and rising
---

# BB Reverse · M30 · v4

> **vs H1**: both v4 remove mid-band entry (total gate); the difference is exit — H1 uses base
> (hold to opposite rail), M30 uses v4 momentum exit. They share `bb_reverse_core.py`.

## Basic Info

| Property | Value |
|------|-----|
| Name | bb_reverse_m30 |
| Version / Magic | **v4 / 662108** (v1's 662106 never pooled, backed up; v2/v3 upgraded in place, no magic change) |
| Timeframe / Max positions | M30 / 2 |
| File | `strategies/20261130_bb_reverse_m30_v4.py` |
| Shared logic | `strategies/bb_reverse_core.py` (`BBReverseMixin`, no magic registration) |
| State persistence | `data/strategy_state/bb_reverse_m30_exit_state.json` (atomic write + 15s throttle + 7d TTL) |
| Indicator source | EA-supplied `adx/pdi/ndi/bb/atr` + bar1 OHLC series; bar1 read-only |
| Hard stop / TP | SL = 1.0xATR (frozen at bar1); K_TP=99 |
| Protection layer | `PROTECTION_TICK=False` |
| Rule spec | `research/bb_primary_strategy_spec.md` §28 / §33 |
| Status | DI backfill bug fixed 2026-11-30, hot restart, live paper observation |

## v4 Change: fix direction backfill bug (2026-11-30, P81)

generate_signal used to write iv["direction"]=0 **before** _decide(), while mark_extreme_entry
reads that key to choose di_key (BUY should be pdi). Result: every trade used ndi, so BUY momentum
was judged on the wrong DI — the backtester uses the correct DI, causing a backtest/live divergence.
v4 moves the direction backfill to **after** _decide(), together with family/note.

- **M30 benefits** (v4 exit reads di_key): net **+827 to +1119 / PF 1.150 to 1.195**,
  all difference from 82 BUY trades, SELL unchanged. H1 base exit ignores DI (zero impact).
- **magic unchanged (662108)**; no live positions at upgrade time. Exit thresholds untouched.

## v3 Change: Remove Mid-Band Entry (user ruling 2026-11-27 21:12)

In v2, although `STRICT_RAIL=True` gated falling-ADX FADE mid entries, the ADX>=40 HI_REVERSE/HI_TREND
and rising-ADX<40 TREND branches **never checked rail** — mid entries still opened (101 leaked mid
signals historically, of which TREND mid 99 trades PF0.578 / avg 3.3 bars = the live 261126013
"chase-high then stop-out" family). v3 adds `BLOCK_MID_ENTRY=True` at `_decide()` entry: `rail=="mid"`
is blocked for **all branches**.

- **Magic stays 662108**: changing it would orphan the 2 in-flight positions (exit hooks filter by
  magic) and split history. Version upgrade instead of magic swap.
- **Exit logic unchanged** (still v4).
- **Backtest improvement**: M30 net +1164 -> +1431 / PF 1.204 -> 1.281 (mid-band net -363, so removing helps).
  Opposite of H1 (H1 mid-band was profitable), but user ruled to remove on both timeframes.

## Entry Logic (signal bar = bar1, fill next bar)

Same three branches + total gate as H1.

**Total gate (before all branches)**: `rail=="mid"` -> no entry.

| Branch | Condition | Action |
|---|---|---|
| Gate | `rail==mid` | **No entry** (new in v3, covers the three branches v2 missed) |
| A High | `v1 and adx>=40` | exhaustion/two-bar reverse -> reversal (short upper / long lower); else `v3` -> trend; otherwise no trade |
| B Falling | `not v1` | 8-combo direction; mid already gated |
| C Rising low | `v1 and adx<40` | 8-combo direction; `v3` -> TREND else FADE |

## Exit Logic v4 (unchanged)

**Momentum**: `momentum_ok = (adx >= entry adx) and (position DI >= entry DI)`.

| Family | Trigger | Momentum holds | Momentum fades |
|---|---|---|---|
| Trend (TREND/HI_TREND) | same-rail touch | hold full | **half exit** |
| Counter (FADE/HI_REVERSE) | mid touch | **half exit** | **full exit** |

Plus: 3-bar flat -> forced half; leave-band full exit; opposite-rail full exit; hard stop
`entry ∓ 1.0xATR` server-side; 48-bar timeout; no exit on entry bar; half exit once per position
(`partial_bar` dedup), child tickets use `ticketp1`.

## Validation

- v2 (strict but three branches leaked mid) 2x2: strict+v4 +1112 PF1.197.
- v3 (total gate removes mid) `research/bb_mid_entry_removal_out.txt`: net +1431 PF1.281,
  segments +123/-332/+1639; blocked 826 mid candidates, of which TREND mid 99 trades PF0.578 is the
  live 013 family.

## Risk & Observation

- All entries/exits read closed bar1 only; fill next bar, no lookahead; per-bar dedup, per-ticket state.
- v4 half exit depends on global `partial_exit_enabled=true` (currently on).
- Paper fills at market + partial child tickets, so results differ from backtest limit-price convention.
- Unified mid removal on both timeframes was a user ruling; H1 mid-band was profitable in backtest,
  M30 mid-band was losing — structurally opposite, needs live verification.

---
name: bb_reverse_h1
magic: 662107
type: Reversal + Trend
display: BB Reverse H1 v4 — Three-Branch Entry (outer rails only) + Hold to Opposite Rail
desc: H1 Bollinger strategy. Three-branch entry: at rising ADX>=40, high-level reversal on exhaustion/two-bar reverse or trend-follow on rising active DI; falling ADX uses 8-combo; rising ADX<40 uses 8-combo. v3 adds a total gate: rail==mid is never entered (mid-band entry removed); v4 fixes DI backfill. Exit holds to opposite rail with mid_seen gate, 1.5xATR stop, 24-bar timeout
desc_en: H1 Bollinger strategy. Three-branch entry: at rising ADX>=40, high-level reversal on exhaustion/two-bar reverse or trend-follow on rising active DI; falling ADX uses 8-combo; rising ADX<40 uses 8-combo. v3 adds a total gate blocking mid-band entries. Exit holds to opposite rail with mid_seen gate, 1.5xATR stop, 24-bar timeout
display_en: BB Reverse H1 v4 — Three-Branch Entry (outer rails only) + Hold to Opposite Rail
category: Reversal
comfort_zone_cn: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo at outer rails; adequate 1.5xATR stop room
comfort_zone_en: Rising ADX>=40 exhaustion/two-bar reverse; falling ADX 8-combo at outer rails; adequate 1.5xATR stop room
---

# BB Reverse · H1 · v4

> **vs bb_osc**: bb_osc's BB is a U/D chained state machine (rail -> mid -> opposite rail).
> This strategy treats all three rails as decision points bound to trade direction, with its own
> magic; bb_osc is untouched.

## Basic Info

| Property | Value |
|------|-----|
| Name | bb_reverse_h1 |
| Version / Magic | **v4 / 662107** (v1's 662105 never pooled, backed up; v2/v3 upgraded in place, no magic change) |
| Timeframe / Max positions | H1 / 2 |
| File | `strategies/20261130_bb_reverse_h1_v4.py` |
| Shared logic | `strategies/bb_reverse_core.py` (`BBReverseMixin`, no magic registration) |
| State persistence | `data/strategy_state/bb_reverse_h1_exit_state.json` (atomic write + 15s throttle + 7d TTL) |
| Indicator source | EA-supplied `adx/pdi/ndi/bb/atr` + bar1 OHLC series; bar1 read-only |
| Hard stop / TP | SL = 1.5xATR (frozen at bar1); K_TP=99 (disables engine ATR take-profit race) |
| Protection layer | `PROTECTION_TICK=False` (strategy manages its own exits) |
| Rule spec | `research/bb_primary_strategy_spec.md` §28 / §33 |
| Status | DI backfill bug fixed 2026-11-30, hot restart, live paper observation |

## v4 Change: fix shared-core direction backfill bug (2026-11-30, P81)

bb_reverse_core.generate_signal used to write iv["direction"]=0 **before** _decide(). v4 moves
the backfill to **after** _decide(), together with family/note (fixes BUY DI mislabeled as ndi).

- **H1 exit behavior unchanged**: the base exit (hold to opposite rail + mid_seen + timeout)
  does not read di_key; the fix only aligns the shared core with M30. Verified: H1 base n560
  net +3275 / PF 1.392, identical before and after.
- **magic unchanged (662107)**; entry/exit rules and thresholds untouched.

## v3 Change: Remove Mid-Band Entry (user ruling 2026-11-27 21:12)

In v2 only the falling-ADX FADE branch was gated by `STRICT_RAIL`; the ADX>=40 HI_REVERSE/HI_TREND
and rising-ADX<40 TREND branches **never checked rail**, so mid-band entries still opened.
v3 adds a total gate at `_decide()` entry: `BLOCK_MID_ENTRY=True` blocks `rail=="mid"` for **all
branches**, effective on both H1 and M30.

- **Magic stays 662107**: changing it would orphan the 2 in-flight positions (exit hooks filter by
  magic) and split history. Version upgrade instead of magic swap, consistent with followave v2.5->v2.6.
- **Exit logic unchanged** (still base).
- **Backtest cost (user ruled to remove despite this)**: H1 net +4976 -> +3008 / PF 1.433 -> 1.392,
  cutting the profitable mid-band FADE +1642 / TREND +268. Removing on both timeframes was a user decision,
  not the backtest-optimal choice.

## Entry Logic (signal bar = closed bar1, fill next bar)

Read bar1 `adx/pdi/ndi/bb(upper/mid/lower)/high/low/close/open`; active DI uses same-variable
bar-over-bar comparison: `v1 = adx>adx_prev`, `v2 = pdi>ndi`, `v3 = (v2?pdi:ndi) > same var prev`.

**Total gate (before all branches)**: `rail not in (up,down)` (i.e. `mid`) -> no entry.

| Branch | Condition | Action |
|---|---|---|
| Gate | `rail==mid` | **No entry** (new in v3) |
| A High | `v1 and adx>=40` | Long-wick exhaustion (>=50%) or two-bar reverse -> reversal: short at upper / long at lower; else `v3` -> trend; otherwise no trade |
| B Falling | `not v1` | User 8-combo direction; `STRICT_RAIL=True` (outer rails only, mid already gated) |
| C Rising low | `v1 and adx<40` | User 8-combo direction; `v3` -> TREND else FADE |

## Exit Logic (unchanged)

base mode: **mid-band does not close**, only books `mid_seen` (price crossing mid).

1. **Opposite-rail TP**: long `high>=upper`, short `low<=lower`, and `mid_seen=True` -> market close.
2. **Hard stop**: `entry ∓ 1.5xATR` (frozen at entry bar1), server-side.
3. **Timeout**: 24 H1 bars without opposite rail -> close.
4. No exit decision on entry bar (same order as backtest "exit before entry").

## Validation

- v2 (with mid) 2x2 matrix: with-mid+base +5025 PF1.442 (best of four).
- v3 (no mid) `research/bb_mid_entry_removal_out.txt`: net +3008 PF1.392, segments +27/+585/+2396.
  User ruled to remove mid-band entries on both timeframes despite H1's mid-band being profitable in backtest.

## Risk & Observation

- All entries/exits read closed bar1 only; fill on next bar, no lookahead.
- Exit state persisted, restart-safe; per-ticket management.
- Paper fills at **market**, so results differ from backtest limit-price convention.
- Fewer signals after removing mid (808->509), thinner sample; observe exit quality live.

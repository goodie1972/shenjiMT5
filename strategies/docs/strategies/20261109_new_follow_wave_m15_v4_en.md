---
name: new_follow_wave_m15
magic: 662004
type: Trend
display: New Follow Wave M15 — Swing Structure + ADX Throttle + X3 Structural Exit
desc: M15 trend-following. Regime by swing structure, ADX[15,25), EMA20/60 and ±DI alignment, MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0×ATR hard stop
desc_en: M15 trend-following. Regime by swing structure, ADX[15,25), EMA20/60 and ±DI alignment, MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0×ATR hard stop
display_en: New Follow Wave M15 — Swing Structure + ADX Throttle + X3 Structural Exit
---

# New Follow Wave · M15 · v4

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | new_follow_wave_m15 |
| Version | v4 |
| Magic | 662004 |
| Timeframe | M15 |
| Max positions | 1 (PER_STRATEGY_MAX_POSITIONS) |
| File | `strategies/20261109_new_follow_wave_m15_v4.py` |
| Shared logic | `strategies/nfw_v4_core.py` (mixin, not a strategy) |
| State persistence | `data/strategy_state/new_follow_wave_m15_exit_state.json` |
| Backtest scripts | `research/nfw_x3_sl_sweep.py`, `research/nfw_cross_2x2.py` |
| Status | Paper observation (one week from 2026-11-09) |

## Strategy Positioning

Decide whether a trend exists, then its direction, then whether momentum is sufficient, and only then the entry point. The regime is classified by **swing structure** independently — EMA relative position is never used to infer a trend (EMA20>EMA60 only means bullish *inside* a trend, it cannot establish one).

ADX is a throttle only: it measures strength, never direction. **25 is the ceiling, not the floor** — a 20-year study showed `[15,25)` outperforms `[25,∞)`.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| ① | Swing structure HH+HL | Highest high of the last SW=5 bars above the prior 5, lowest low above the prior 5; structure `flat` means no trade |
| ② | ADX in [15,25) | Strength filter only; <15 no trend, ≥25 overheated (25 is the ceiling, 20-year verdict) |
| ③ | Direction alignment | EMA20>EMA60 (fallback EMA21/50) and PDI−NDI>2.0, both must align with ① |
| ④ | Momentum | MFI direction up/flat (or missing, allowed); ATR rank below 0.90 within the last 200 bars |
| ⑤ | Per-bar dedup | At most one signal per closed bar1 |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| ① | Swing structure LH+LL | Highest high of the last SW=5 bars below the prior 5, lowest low below the prior 5 |
| ② | ADX in [15,25) | Same as long side; strength filter only |
| ③ | Direction alignment | EMA20<EMA60 (fallback EMA21/50) and NDI−PDI>2.0, both must align with ① |
| ④ | Momentum | MFI direction down (or missing, allowed); ATR rank below 0.90 |
| ⑤ | Per-bar dedup | At most one signal per closed bar1 |

All conditions read closed bars only (bar1 = `candles[-2]`); indicators come from `get_indicator` / `get_indicator_series`, never recomputed per tick.

## Exit Logic

| Priority | Method | Trigger |
|---|---|---|
| 1 | 3.0×ATR hard stop | Price worse than entry ∓3.0×ATR(14) (ATR frozen at entry); a server-side stop order also exists as backup |
| 2 | X3 structural exit (partial 50%) | 3 consecutive closes that left the band and reversed or stalled + latest bar made no new high/low + BB total width contracting vs previous bar → close 50% |
| 3 | Remainder at next closed bar | After the partial, the remaining half is closed at the next closed bar's close (same semantics as the backtest `pending` state) |

No trailing stop, no breakeven, no time stop. No reverse entry after exit.

## Parameters

| Parameter | Value | Note |
|-----------|-------|------|
| SWING_BARS | 5 | Structure window (M15) |
| ADX_MIN / ADX_MAX | 15.0 / 25.0 | Left-closed, right-open |
| DI_GATE | 2.0 | Minimum PDI−NDI gap |
| ATR_PCT_MAX | 0.90 | ATR percentile cap over 200 bars |
| SL_ATR_MULT | 3.0 | Hard stop multiple, frozen at entry |
| EXIT_BAND_CONSEC | 3 | Consecutive out-of-band bars |
| PARTIAL_FRAC | 0.5 | Fraction closed on first exit |
| PROTECTION_TICK | False | Must stay disabled, otherwise the engine protection layer takes over exits |

## Backtest Baseline

Single position (max_pos=1), bar1 read-only, prices rounded to 2 decimals, partials fully booked, no costs.

| Window | PF | Net | Note |
|---|---|---|---|
| 1Y | 1.25 | +1119 | |
| 3Y | 1.22 | +1684 | Live reference; stop rate 17.6%, avg trade 1.03, avg hold 13.8 bars |
| 5Y | 1.18 | +1802 | Risk reference |
| 20Y | 1.09 | +1966 | Full sample, regime-robustness reference only |

With 0.5 spread per trade: 3Y +864, and the 20-year full sample turns negative.

## Known Limitations

- The 20-year full sample turns negative after costs; the edge exists only in the recent regime (post-2019) and is not a cross-regime steady state.
- Max positions is 1, so only one position at a time; in dense signal clusters later signals are crowded out.
- SW=5 is shorter than M30's 15, so it flips faster and can chop around the boundary.

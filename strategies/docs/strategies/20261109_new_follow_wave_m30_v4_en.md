---
name: new_follow_wave_m30
magic: 662005
type: Trend
display: New Follow Wave M30 — Swing Structure + ADX Throttle + X3 Structural Exit
desc: M30 trend-following. Regime by swing structure, ADX[15,25), EMA20/60 and ±DI alignment, MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0×ATR hard stop
desc_en: M30 trend-following. Regime by swing structure, ADX[15,25), EMA20/60 and ±DI alignment, MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0×ATR hard stop
display_en: New Follow Wave M30 — Swing Structure + ADX Throttle + X3 Structural Exit
---

# New Follow Wave · M30 · v4

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | new_follow_wave_m30 |
| Version | v4 |
| Magic | 662005 |
| Timeframe | M30 |
| Max positions | 1 (PER_STRATEGY_MAX_POSITIONS) |
| File | `strategies/20261109_new_follow_wave_m30_v4.py` |
| Shared logic | `strategies/nfw_v4_core.py` (mixin, not a strategy) |
| State persistence | `data/strategy_state/new_follow_wave_m30_exit_state.json` |
| Backtest scripts | `research/nfw_x3_sl_sweep.py`, `research/nfw_cross_2x2.py` |
| Status | Paper observation (one week from 2026-11-09) |

## Strategy Positioning

Decide whether a trend exists, then its direction, then whether momentum is sufficient, and only then the entry point. The regime is classified by **swing structure** independently — EMA relative position is never used to infer a trend.

ADX is a throttle only: it measures strength, never direction. **25 is the ceiling, not the floor.** The only parameter difference from the M15 version is the structure window SW=15 — an M30 bar carries more information, and a longer window is needed so normal pullbacks are not mistaken for structural breaks.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| ① | Swing structure HH+HL | Highest high of the last SW=15 bars above the prior 15, lowest low above the prior 15; `flat` means no trade |
| ② | ADX in [15,25) | Strength filter only; <15 no trend, ≥25 overheated |
| ③ | Direction alignment | EMA20>EMA60 (fallback EMA21/50) and PDI−NDI>2.0, both must align with ① |
| ④ | Momentum | MFI direction up/flat (or missing, allowed); ATR rank below 0.90 within the last 200 bars |
| ⑤ | Per-bar dedup | At most one signal per closed bar1 |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| ① | Swing structure LH+LL | Highest high of the last SW=15 bars below the prior 15, lowest low below the prior 15 |
| ② | ADX in [15,25) | Same as long side; strength filter only |
| ③ | Direction alignment | EMA20<EMA60 (fallback EMA21/50) and NDI−PDI>2.0, both must align with ① |
| ④ | Momentum | MFI direction down (or missing, allowed); ATR rank below 0.90 |
| ⑤ | Per-bar dedup | At most one signal per closed bar1 |

All conditions read closed bars only (bar1 = `candles[-2]`); indicators come from `get_indicator` / `get_indicator_series`.

## Exit Logic

| Priority | Method | Trigger |
|---|---|---|
| 1 | 3.0×ATR hard stop | Price worse than entry ∓3.0×ATR(14) (ATR frozen at entry); a server-side stop order also exists as backup |
| 2 | X3 structural exit (partial 50%) | 3 consecutive closes that left the band and reversed or stalled + latest bar made no new high/low + BB total width contracting vs previous bar → close 50% |
| 3 | Remainder at next closed bar | After the partial, the remaining half is closed at the next closed bar's close |

No trailing stop, no breakeven, no time stop.

## Parameters

| Parameter | Value | Note |
|-----------|-------|------|
| SWING_BARS | 15 | Structure window (M30; M15 uses 5) |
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
| 1Y | 1.31 | +771 | |
| 3Y | 1.36 | +1563 | Live reference; stop rate 18.3%, avg trade 2.35, avg hold 14.7 bars |
| 5Y | 1.28 | +1518 | Risk reference |
| 20Y | 1.16 | +2015 | Full sample, regime-robustness reference only |

With 0.5 spread per trade: 3Y +1230, 20-year full sample −162.

Adding the 3.0×ATR stop raises M30 net versus no stop (+1323 → +1563). The mechanism is not the stop itself earning money but **the freed single slot letting later signals in**; that gain is cost-sensitive.

## Known Limitations

- The gain from the stop depends on "cut fast, re-enter fast" and is sensitive to spread and slippage; rising costs eat it first.
- The 20-year full sample is negative after costs (−162), same nature as M15, not a steady state.
- Max positions is 1, so in dense signal clusters later signals are crowded out.

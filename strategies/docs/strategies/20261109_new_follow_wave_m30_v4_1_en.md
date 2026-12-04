---
name: new_follow_wave_m30
magic: 662005
type: trend
display: New Follow Wave M30 v4.1 -- Swing Structure + ADX Throttle + DI Ceiling
desc: M30 trend-following. Swing structure + ADX[15,25) + |DI diff|<=10 ceiling (v4.1) + EMA20/60 and +/-DI alignment + MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0xATR hard stop
desc_en: M30 trend-following. Swing structure + ADX[15,25) + |DI diff|<=10 ceiling (v4.1) + EMA20/60 and +/-DI alignment + MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0xATR hard stop
display_en: New Follow Wave M30 v4.1 -- Swing Structure + ADX Throttle + DI Ceiling
category: Trend (early-stage)
comfort_zone_cn: ADX [15,25); |DI diff|<=10; SW=15 window; swing initial onset
comfort_zone_en: ADX [15,25); |DI diff|<=10 ceiling (v4.1); SW=15 window; swing structure initial onset
---

# New Follow Wave · M30 · v4.1

> This document describes the currently deployed version `strategies/20261109_new_follow_wave_m30_v4_1.py`
> (STRATEGY_VERSION=v4.1, magic 662005). Core logic shared via `strategies/nfw_v4_core.py`.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | new_follow_wave_m30 |
| Version | v4.1 |
| Magic | 662005 |
| Timeframe | M30 |
| Max positions | 1 (PER_STRATEGY_MAX_POSITIONS) |
| File | `strategies/20261109_new_follow_wave_m30_v4_1.py` |
| Shared logic | `strategies/nfw_v4_core.py` (mixin, not a strategy) |
| State persistence | `data/strategy_state/new_follow_wave_m30_exit_state.json` |
| Backtest scripts | `research/nfw_x3_sl_sweep.py`, `research/nfw_cross_2x2.py` |
| Status | Paper observation period (since 2026-11-09) |

## Strategy Positioning

Decide whether a trend exists, then its direction, then whether momentum is sufficient, and only then the entry point. The regime is classified by **swing structure** independently -- EMA relative position is never used to infer a trend.

ADX is a throttle only: it measures strength, never direction. **25 is the ceiling, not the floor.** The only difference from the M15 version is `SWING_BARS=15` instead of 5 -- M30 bars carry more information per bar so a longer window prevents treating normal pullbacks as structure breaks.

### Diagnosed Optimal Entry Interval (new in v4.1)

The M30 sample is currently small (7 trades, all losses), but the ADX x DI-diff pattern is identical to M15 since both share `nfw_v4_core.py`:

| ADX Range | DI Diff Range | Verdict |
|---|---|---|
| **20-25 & |DI| <= 10** | See M15 data below | Winner -- weak trend just starting |
| **20-25 & |DI| > 10** | See M15 data below | Loser -- trend already exhausted |
| < 20 | Any | Ineffective -- momentum not yet formed |

With `DI_MAX=10` applied in v4.1, all known losing patterns from the M15 analysis are blocked. More M30-specific samples (target >=15 trades) are needed to confirm this rule independently.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| 1 | Swing structure HH+HL | Last SW=15 highs above prior 15, lows above prior 15; `flat` = no trade |
| 2 | ADX in [15,25) | Strength filter; <15 no trend, >=25 overheated |
| 3 | **|DI diff| <= 10** | **v4.1: DI diff ceiling prevents entering tired trends** |
| 4 | Direction alignment | EMA20>EMA60 (fallback EMA21/50) and +/-DI aligned with 1 |
| 5 | Momentum | MFI direction up/flat (or missing, allowed); ATR rank below 0.90 within 200 bars |
| 6 | Per-bar dedup | At most one signal per closed bar1 |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| 1 | Swing structure LH+LL | Last SW=15 highs below prior 15, lows below prior 15 |
| 2 | ADX in [15,25) | Same as long side |
| 3 | |DI diff| <= 10 | v4.1, symmetric rule |
| 4 | Direction alignment | EMA20<EMA60 (fallback EMA21/50) and +/-DI aligned with 1 |
| 5 | Momentum | MFI direction down (or missing, allowed); ATR rank below 0.90 |
| 6 | Per-bar dedup | At most one signal per closed bar1 |

All conditions read closed bars only (bar1 = `candles[-2]`).

## Exit Logic

| Priority | Method | Trigger |
|---|---|---|
| 1 | 3.0xATR hard stop | Price worse than entry minus 3.0xATR(14) (ATR frozen at entry) |
| 2 | X3 structural exit (partial 50%) | 3 consecutive closes left the band and reversed/stalled + no new high/low + BB width contracting -> close 50% |
| 3 | Remainder at next closed bar | Remaining half closed at next closed bar's close |

No trailing stop, no breakeven, no time stop.

## Parameters

| Parameter | Value | Note |
|-----------|-------|------|
| SWING_BARS | 15 | Structure window (M30; M15 uses 5) |
| ADX_MIN / ADX_MAX | 15.0 / 25.0 | Left-closed, right-open |
| DI_GATE | 2.0 | Minimum PDI-NDI gap |
| **DI_MAX** | **10.0** | **v4.1: maximum |PDI-NDI|; prevents entering exhausted trends** |
| ATR_PCT_MAX | 0.90 | ATR percentile cap over 200 bars |
| SL_ATR_MULT | 3.0 | Hard stop multiple, frozen at entry |
| EXIT_BAND_CONSEC | 3 | Consecutive out-of-band bars |
| PARTIAL_FRAC | 0.5 | Fraction closed on first exit |
| PROTECTION_TICK | False | Must stay disabled |

## Paper Trading Diagnosis (Nov 9-17, 2026)

| Metric | Value |
|---|---|
| Total trades | 7 (paper, all losses) |
| Total PnL | -$43.38 |
| Win rate | 0% |

M30 sample too small for confident segmentation. The `DI_MAX=10` gate will prevent future entries that match the M15 loss profile. Target accumulating >=15 trades before evaluating M30-specific parameter tuning.

## Known Limitations

- Current paper sample is too small (7 trades, all losses) to validate the DI_MAX=10 rule on M30 independently -- relies on M15 cross-validation.
- 20-year backtest PF nears parity after costs; edge exists primarily in recent regimes post-2019.
- Viable entry window is narrowly defined: **ADX 20-25 AND |DI-diff| <= 10**.

## Version History

| Version | Date | Change |
|---------|------|--------|
| v4.1 | 2026-11-18 | Added DI_MAX=10 ceiling; optimal entry interval locked to ADX 20-25 & |DI|<=10 (inherited from M15 core logic) |
| v4 | 2026-11-09 | E2 entry (5-layer) + X3 structural exit + 3.0xATR hard stop; SW=15; shared nfw_v4_core.py |

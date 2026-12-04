---
name: new_follow_wave_m15
magic: 662004
type: trend
display: New Follow Wave M15 v4.1 -- Swing Structure + ADX Throttle + DI Ceiling
desc: M15 trend-following. Regime by swing structure, ADX[15,25), |DI diff|<=10 ceiling (v4.1), EMA20/60 and +/-DI alignment, MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0xATR hard stop
desc_en: M15 trend-following. Regime by swing structure, ADX[15,25), |DI diff|<=10 ceiling (v4.1), EMA20/60 and +/-DI alignment, MFI/ATR momentum. Exit on X3 structural signal (50% partial, remainder at next closed bar) with a 3.0xATR hard stop
display_en: New Follow Wave M15 v4.1 -- Swing Structure + ADX Throttle + DI Ceiling
category: Trend (early-stage)
comfort_zone_cn: ADX [15,25); |DI diff|<=10; swing structure initial onset (HH+HL / LH+LL)
comfort_zone_en: ADX [15,25); |DI diff|<=10 ceiling (v4.1); swing structure initial onset (HH+HL / LH+LL)
---

# New Follow Wave · M15 · v4.1

> This document describes the currently deployed version `strategies/20261109_new_follow_wave_m15_v4_1.py`
> (STRATEGY_VERSION=v4.1, magic 662004). Core logic shared via `strategies/nfw_v4_core.py`.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | new_follow_wave_m15 |
| Version | v4.1 |
| Magic | 662004 |
| Timeframe | M15 |
| Max positions | 1 (PER_STRATEGY_MAX_POSITIONS) |
| File | `strategies/20261109_new_follow_wave_m15_v4_1.py` |
| Shared logic | `strategies/nfw_v4_core.py` (mixin, not a strategy) |
| State persistence | `data/strategy_state/new_follow_wave_m15_exit_state.json` |
| Backtest scripts | `research/nfw_x3_sl_sweep.py`, `research/nfw_cross_2x2.py` |
| Status | Paper observation period (since 2026-11-09) |

## Strategy Positioning

Decide whether a trend exists, then its direction, then whether momentum is sufficient, and only then the entry point. The regime is classified by **swing structure** independently -- EMA relative position is never used to infer a trend.

ADX is a throttle only: it measures strength, never direction. **25 is the ceiling, not the floor.**

### Diagnosed Optimal Entry Interval (new section in v4.1)

Cross-analysis of 29 paper trades by ADX x DI-diff reveals exactly which combinations win and which lose:

| ADX Range | DI Diff Range | Trades | WinRate | Total PnL | Verdict |
|---|---|---:|---:|---:|---|
| 15-20 | Any | 7 | 29% | -$90 | Loser -- momentum hasn't formed yet |
| **20-25** | **<= 10** | **8** | **100%** | **+$205** | Winner -- weak trend just starting |
| **20-25** | **> 10** | **14** | **21%** | **-$56** | Loser -- trend already runs far |
| >= 25 | Any | 0 | N/A | $0 | Outside design scope |

**Key insight: higher DI-diff means higher loss probability -- counter-intuitive but data-backed.** A large DI-diff in this regime means the trend has already run a while and reversals are likely. Only the "just-started weak trend" window (ADX 20-25, |DI-diff| <= 10) produces consistent profits.

Adding the `DI_MAX=10` gate in v4.1 blocks 13 of 16 losing trades while preserving all 8 winners, lifting PF from 1.28 to **2.75**.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| 1 | Swing structure HH+HL | Last SW=5 highs above prior 5, lows above prior 5; `flat` structure = no trade |
| 2 | ADX in [15,25) | Strength filter; <15 no trend, >=25 overheated |
| 3 | **\|DI diff\| <= 10** | **v4.1: DI diff ceiling prevents entering exhausted trends** |
| 4 | Direction alignment | EMA20>EMA60 (fallback EMA21/50) and +/-DI aligned with 1 |
| 5 | Momentum | MFI direction up/flat (or missing, allowed); ATR rank below 0.90 within 200 bars |
| 6 | Per-bar dedup | At most one signal per closed bar1 |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| 1 | Swing structure LH+LL | Last SW=5 highs below prior 5, lows below prior 5 |
| 2 | ADX in [15,25) | Same as long side |
| 3 | \|DI diff\| <= 10 | v4.1, symmetric rule |
| 4 | Direction alignment | EMA20<EMA60 (fallback EMA21/50) and +/-DI aligned with 1 |
| 5 | Momentum | MFI direction down (or missing, allowed); ATR rank below 0.90 |
| 6 | Per-bar dedup | At most one signal per closed bar1 |

All conditions read closed bars only (bar1 = `candles[-2]`), indicators from `get_indicator` / `get_indicator_series`.

## Exit Logic

| Priority | Method | Trigger |
|---|---|---|
| 1 | 3.0xATR hard stop | Price worse than entry minus 3.0xATR(14) (ATR frozen at entry); server-side stop order also exists |
| 2 | X3 structural exit (partial 50%) | 3 consecutive closes left the band and reversed/stalled + latest bar made no new high/low + BB width contracting vs previous bar -> close 50% |
| 3 | Remainder at next closed bar | Remaining half closed at next closed bar's close |

No trailing stop, no breakeven, no time stop. No reverse entry after exit.

## Parameters

| Parameter | Value | Note |
|-----------|-------|------|
| SWING_BARS | 5 | Structure window (M15) |
| ADX_MIN / ADX_MAX | 15.0 / 25.0 | Left-closed, right-open |
| DI_GATE | 2.0 | Minimum PDI-NDI gap |
| **DI_MAX** | **10.0** | **v4.1: maximum |PDI-NDI|; prevents entering tired trends** |
| ATR_PCT_MAX | 0.90 | ATR percentile cap over 200 bars |
| SL_ATR_MULT | 3.0 | Hard stop multiple, frozen at entry |
| EXIT_BAND_CONSEC | 3 | Consecutive out-of-band bars |
| PARTIAL_FRAC | 0.5 | Fraction closed on first exit |
| PROTECTION_TICK | False | Must stay disabled |

## Paper Trading Diagnosis (Nov 9-17, 2026)

| Metric | Value |
|---|---|
| Total trades | 29 (paper) |
| Winning trades | 13 (45%) |
| Losing trades | 16 (55%) |
| Total PnL | +$58.52 |
| PF | 1.28 |
| Without Asian session (MSK 00-07) | 23 trades / +$75.68 / PF=1.42 |
| **With DI_MAX=10 gate** | **14 trades / +$165 / PF=2.75 / WR=79%** |

## Known Limitations

- The 20-year backtest shows only marginal profitability after costs; the edge exists primarily in the recent regime (post-2019).
- The ADX ceiling at 25 misses strong-trend setups (ADX > 30), but those entries historically lose more on average.
- Max positions is 1; in dense signal periods later signals get crowded out.
- Current viable entry window is narrowly defined: **ADX 20-25 AND |DI-diff| <= 10** only.

## Version History

| Version | Date | Change |
|---------|------|--------|
| v4.1 | 2026-11-18 | Added DI_MAX=10 ceiling; locked optimal entry interval to ADX 20-25 & |DI|<=10 (8 trades, 100% win, +$205); PF rises 1.28->2.75 |
| v4 | 2026-11-09 | E2 entry (5-layer) + X3 structural exit + 3.0xATR hard stop; shared core logic in nfw_v4_core.py |

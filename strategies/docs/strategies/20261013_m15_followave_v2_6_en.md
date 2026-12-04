---
name: m15_followave
magic: 661408
type: trend
display: M15 FollowAve v2.6 -- Stoch + BBI + BB Trend Following (ADX Ceiling + Session Filter + Momentum Gate)
desc: M15 trend following. Dual ADX band [10,15) union [25,40] excludes 15-25 transition zone and ADX>40 exhaustion; MSK 00:00-07:00 Asian session globally skipped; active-DI peak-decay gate (>=70% of 20-bar peak) rejects exhausted entries. +/-DI spread + Stoch cross + BBI/BB-mid positioning for entry; three-leg exit (1.5xATR partial, 0.85xATR engine breakeven, 4.5/2.5xATR trailing)
desc_en: M15 trend following. Dual ADX band [10,15) union [25,40] excludes the 15-25 transition zone and ADX>40 exhaustion; MSK 00:00-07:00 session globally skipped; active-DI peak-decay gate (>=70% of 20-bar peak) rejects exhausted entries. +/-DI spread, Stoch cross and BBI/BB-mid positioning for entry; three-leg exit (1.5xATR partial, 0.85xATR engine breakeven, 4.5/2.5xATR trailing)
display_en: M15 FollowAve v2.6 -- Stoch + BBI + BB Trend Following (ADX Ceiling + Session Filter + Momentum Gate)
category: Trend
comfort_zone_cn: ADX [25,40]; MSK 08:00-23:00; significant +/-DI spread; active DI >=70% of 20-bar peak
comfort_zone_en: ADX [25,40]; MSK 08:00-23:00 (Asian session 00:00-07:00 globally skipped); significant +/-DI spread; active DI >=70% of 20-bar peak
---

# M15 FollowAve · v2.6

> This document describes the currently deployed version `strategies/20261013_m15_followave_v2_5.py`
> (STRATEGY_VERSION=v2.6, magic 661408). Documents for earlier versions are kept as
> backtest records; this file and the source CHANGELOG are authoritative for parameters.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | m15_followave |
| Version | v2.6 |
| Magic | 661408 (legacy 661401 / 661404 / 661405 / 661406) |
| Timeframe | M15 |
| Max positions | 1 (see runtime_config.json) |
| File | `strategies/20261013_m15_followave_v2_6.py` |
| State persistence | `data/strategy_state/m15_followave_exit_state.json` |
| Backtest scripts | `backtest/followave_v19_recent_windows.py`, `backtest/followave_exit_combo_M15.json` |
| Status | Live in the paper pool |

## Strategy Positioning

The Stoch cross provides entry timing, BBI and the BB midline provide price location, +/-DI provides direction, and ADX provides the market regime. The core finding (since v1.9) is that **the ADX 15-25 transition zone is the sole source of full-sample loss**. Since v2.5 two additional quality gates were added:
- ADX ceiling `ADX_MAX_STRONG_TREND=40`: entries with ADX>40 averaged -$10.5/trade (43 trades, -$452 total), a clear exhaustion-zone bleed source
- MSK 00:00-07:00 Asian session skip: the lowest-liquidity window, 62 trades all losing $218

Combined filter backtest: 130 trades / PF=1.11 / WR=53.1%, versus original 213 trades / PF=0.83 / WR=49.8%.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| 1 | Dual ADX band + ceiling | `10 <= ADX < 15` or `25 <= ADX <= 40`; the 15-25 zone and anything above 40 is skipped |
| 2 | Asian session filter | Signals generated when the completed bar falls in MSK (UTC+3) hour 00-06 are rejected |
| 3 | +/-DI spread | `PDI > NDI` and `|PDI - NDI| > 2` |
| 4 | Close vs BBI | `close > BBI` |
| 5 | Stoch golden cross | On the closed bar `K > D` and previous `K <= D`, with `K < 80` (not overbought) |
| 6 | BB midline | `close >= BB mid` |
| 7 | Active-DI peak decay (v2.6) | `get_indicator_series("pdi",20)`: `pdi >= 0.70 x 20-bar pdi peak`, else reject (pass if series insufficient) |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| 1 | Dual ADX band + ceiling | Same as long, `[10,15) U [25,40]` |
| 2 | Asian session filter | Same as long |
| 3 | +/-DI spread | `NDI > PDI` and `|PDI - NDI| > 2` |
| 4 | Close vs BBI | `close < BBI` |
| 5 | Stoch death cross | On the closed bar `K < D` and previous `K >= D`, with `K > 20` (not oversold) |
| 6 | BB midline | `close <= BB mid` |
| 7 | Active-DI peak decay (v2.6) | `get_indicator_series("ndi",20)`: `ndi >= 0.70 x 20-bar ndi peak`, else reject (pass if series insufficient) |

All criteria use the **closed bar1** (`candles[-2]`), read exclusively through `get_indicator()` -- no per-tick recomputation, no forming bar0. `generate_signal` returns an 8-tuple whose 8th item reports five numeric gates (the last, `pdi_peak_ratio`, added in v2.6) (`adx_band` / `di_diff` / `price_bbi` / `stoch_cross`); the 7th is a `None` placeholder, otherwise the engine would treat gates as confidence and drop them. Since v2.1 `_verify_entry` has been removed and Athlete admits the ticket on the first tick.

## Exit Logic

| Priority | Method | Trigger |
|---|---|---|
| 1 | Server-side hard stop | `max(2.5xATR, 30.0)` from entry, TP=0 |
| 2 | Partial take-profit (engine protection, per tick) | Profit reaches `1.5xATR` (ATR frozen at entry) -> close 50%; skipped when 0.01 lot cannot be split |
| 3 | Engine breakeven arming | Profit reaches `0.85xATR` -> SL moved to entry (`PROTECTION_BE_TRIGGER_ATR=0.85`) |
| 4 | Overbought/oversold cross TP | Touched BB upper/lower band (+/-3 points tolerance) + Stoch K>80 death cross / K<20 golden cross -> full close |
| 5 | Trend reversal | `close < BBI` (`> BBI` for shorts) with `bb_mid_direction` down/up for 3 consecutive bars (profit phase) / 2 bars (loss phase) -> full close |
| 6 | Trailing | Drawdown from peak of `4.5xATR` (before partial) / `2.5xATR` (after partial) -> full close |
| 7 | Post-partial breakeven | After partial, close returns to entry price -> full close |

Since v2.4 `BB_HARD_STOP_ENABLED=False`, the BB band hard-stop branches no longer fire. While the engine protection layer owns partial exits it **does not call the strategy's `check_partial_exit`** (prevents double partials on one ticket).

## Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| ADX_MIN_STRONG_RANGING / MAX | 10 / 15 | Strong-range zone, left-closed right-open |
| ADX_MIN_STRONG_TREND / MAX | 25 / 40 | Strong-trend band, v2.5 adds upper bound 40 |
| DI_GATE | 2 | +/-DI absolute difference must strictly exceed this |
| MOMENTUM_PEAK_WINDOW / RATIO | 20 / 0.70 | v2.6 active-DI peak-decay floor over 20 bars; reject below |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | K boundary at entry |
| SL_ATR_MULT | 2.5 | Server hard-stop multiplier (floor 30 points) |
| PARTIAL_TP_ATR / FRAC | 1.5 / 0.5 | Partial TP distance and fraction |
| PROTECTION_BE_TRIGGER_ATR | 0.85 | Engine breakeven arming line (lowered from 1.0 in v2.4) |
| TRAIL_ATR / PARTIAL_TRAIL_ATR | 4.5 / 2.5 | Trailing before / after partial |
| EXIT_CONFIRM_BARS | 3 | Consecutive bars to confirm reversal (profit phase) |
| EXIT_CONFIRM_BARS_LOSS | 2 | Accelerated confirmation when underwater (v2.4 added) |
| BB_HARD_STOP_ENABLED | False | BB hard stop disabled in v2.4 |
| BB_EXTREME_TOLERANCE | 3 | Band-touch tolerance (points) |

## Backtest Evidence

v2.0 three-factor exit scan (`backtest/followave_v19_recent_windows.py`, multi-position parallel max_positions=5):

| Window | Combo (sl/pt/trail) | Trades | Win% | Net PnL | Win/Loss | ex-Top5 |
|---|---|---:|---:|---:|---:|---:|
| 3Y | **2.5 / 4.0 / 4.5** | 4,143 | 57.0% | +6,475 | 0.84 | +4,985 |
| 5Y | **2.5 / 4.0 / 4.5** | 7,089 | 56.4% | +2,760 | 0.80 | +1,270 |

v2.5 entry quality upgrade (paper-trading counterfactual validation):

| Filter | Preserved | Total PnL | PF | WinRate |
|---|---:|---:|---:|---:|
| None (original v2.4) | 213 trades | -$437 | 0.83 | 49.8% |
| ADX<=40 only | 170 trades | +$15 | 1.01 | 50.6% |
| No MSK 00-07 only | 151 trades | -$219 | 0.88 | 51.7% |
| **Both combined** | **130 trades** | **+$138** | **1.11** | **53.1%** |

## Deployment & Contract

- `generate_signal()` returns an 8-tuple; signals use bar1. `candles[-1]`, live ticks and self-computed indicators are prohibited (pre-commit gate E12).
- Exit hooks: `check_partial_exit` (0~1 partial), `check_ema20_exit` (full close), `mark_extreme_entry`.
- Exit state `_exit_state` uses atomic writes + 15s throttle + 48h TTL + 50-ticket cap.
- Indicator sourcing follows DataFactory v19: EA/DF direct values take priority over TA-Lib fallback.

## Known Limitations

- The ADX ceiling at 40 rejects some very strong trending moves (e.g., ADX=52.6 trade 261109011), but backtest proves those entries lose more on average.
- The Asian session filter sacrifices all MSK 00-07 opportunity (historically all-loss) while preserving the high-value European/American overlap hours (MSK 20-23).
- While the protection layer is active, the strategy-side partial hook is not called.
- A 0.01 lot cannot be split, so partial TP never fires and only breakeven + trailing apply.
- Structurally positive over the recent 3-5 years but negative over full history.

## Version History

| Version | Date | Change |
|---|---|---|
| v2.6 | 2026-11-24 | Added active-DI peak-decay gate (pk20_r70, >=70% of 20-bar own peak); rejects exhausted entries. Six-context validated. gate self-report adds `pdi_peak_ratio`. Magic unchanged |
| v2.5 | 2026-11-13 | Entry quality upgrade: ADX ceiling at 40 (rejects exhaustion-phase entries averaging -$10.5), MSK 00-07 session filter; combined PF rises to 1.11, magic stays 661408 |
| v2.4 | 2026-11-04 | Three-leg exit: engine breakeven 1.0->0.85xATR, BB hard stop disabled, partial line 2.0->1.5xATR; PF improved on all three windows |
| v2.2 | 2026-10-29/30 | Engine protection layer aligned; 8th tuple item reports four numeric gates, 7th is None placeholder |
| v2.1 | 2026-10-23 | Removed `_verify_entry`, fixing mass voided tickets |
| v2.0 | 2026-10-21 | 3Y/5Y scans re-derived exit parameters (SL 2.5 / PT 4.0 / Trail 4.5) |
| v1.9 | 2026-10-20 | Dual ADX band `[10,15)U[25,infty)`, excluding the 15-25 zone |
| v1.8 | 2026-10-13 | Range-regime exit optimization: 2.5ATR partial + breakeven + 2.5 remaining trail |
| v1.7 | 2026-10-14 | Exit-state persistence, fixing trail_peak amnesia on restart |
| v1 | 2026-08-21 | First release |

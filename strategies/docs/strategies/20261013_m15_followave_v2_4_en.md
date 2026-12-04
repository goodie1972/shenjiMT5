---
name: m15_followave
magic: 661408
type: trend
display: M15 FollowAve v2.4 — Stoch + BBI + BB Trend Following
desc: M15 trend following. Dual ADX band [10,15) or [25,∞) excludes the 15-25 transition zone, with ±DI spread, Stoch cross and BBI/BB-mid positioning for entry; three-leg exit (1.5xATR partial, 0.85xATR engine breakeven, 4.5/2.5xATR trailing)
desc_en: M15 trend following. Dual ADX band [10,15) or [25,∞) excludes the 15-25 transition zone, with ±DI spread, Stoch cross and BBI/BB-mid positioning for entry; three-leg exit (1.5xATR partial, 0.85xATR engine breakeven, 4.5/2.5xATR trailing)
display_en: M15 FollowAve v2.4 — Stoch + BBI + BB Trend Following
---

# M15 FollowAve · v2.4

> This document describes the currently deployed version `strategies/20261013_m15_followave_v2_3.py`
> (STRATEGY_VERSION=v2.4, magic 661408). Documents for v1.8 / v1.9 / v2.0 are kept as
> backtest records; this file and the source CHANGELOG are authoritative for parameters.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | m15_followave |
| Version | v2.4 |
| Magic | 661408 (legacy 661401 / 661404 / 661405 / 661406) |
| Timeframe | M15 |
| Max positions | 1 (see runtime_config.json) |
| File | `strategies/20261013_m15_followave_v2_3.py` |
| State persistence | `data/strategy_state/m15_followave_exit_state.json` |
| Backtest scripts | `backtest/followave_v19_recent_windows.py`, `backtest/followave_exit_combo_M15.json` |
| Status | Live in the paper pool |

## Strategy Positioning

The Stoch cross provides entry timing, BBI and the BB midline provide price location, ±DI provides direction, and ADX provides the market regime. The core finding is that **the ADX 15–25 transition zone (trend formation / false breakouts) is the sole source of full-sample loss**; since v1.9 the strategy only trades `[10,15)` (strong range) and `[25,∞)` (strong trend). v2.0 re-derived the three exit parameters from systematic 3Y/5Y window scans, and v2.4 converged on a three-leg combination: breakeven arming at 0.85, BB hard stop disabled, partial line at 1.5.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| ① | Dual ADX band | `10 ≤ ADX < 15` or `ADX ≥ 25`; the 15–25 zone is skipped |
| ② | ±DI spread | `PDI > NDI` and `|PDI − NDI| > 2` |
| ③ | Close vs BBI | `close > BBI` |
| ④ | Stoch golden cross | On the closed bar `K > D` and previous `K ≤ D`, with `K < 80` (not overbought) |
| ⑤ | BB midline | `close ≥ BB mid` |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| ① | Dual ADX band | Same as long, `[10,15) ∪ [25,∞)` |
| ② | ±DI spread | `NDI > PDI` and `|PDI − NDI| > 2` |
| ③ | Close vs BBI | `close < BBI` |
| ④ | Stoch death cross | On the closed bar `K < D` and previous `K ≥ D`, with `K > 20` (not oversold) |
| ⑤ | BB midline | `close ≤ BB mid` |

All criteria use the **closed bar1** (`candles[-2]`), read exclusively through `get_indicator()` — no per-tick recomputation, no forming bar0. `generate_signal` returns an 8-tuple whose 8th item reports four numeric gates (`adx_band` / `di_diff` / `price_bbi` / `stoch_cross`); the 7th is a `None` placeholder, otherwise the engine would treat gates as confidence and drop them. Since v2.1 `_verify_entry` has been removed and Athlete admits the ticket on the first tick — previously it rejected closed-bar signals using the forming bar, producing mass `voided` tickets.

## Exit Logic

| Priority | Method | Trigger |
|---|---|---|
| 1 | Server-side hard stop | `max(2.5×ATR, 30.0)` from entry, TP=0 |
| 2 | Partial take-profit (engine protection, per tick) | Profit reaches `1.5×ATR` (ATR frozen at entry) → close 50%; skipped when 0.01 lot cannot be split |
| 3 | Engine breakeven arming | Profit reaches `0.85×ATR` → SL moved to entry (`PROTECTION_BE_TRIGGER_ATR=0.85`; only this leg is engine-managed) |
| 4 | Overbought/oversold cross TP | Touched BB upper/lower band (±3 points tolerance) + Stoch K>80 death cross / K<20 golden cross → full close |
| 5 | Trend reversal | `close < BBI` (`> BBI` for shorts) with `bb_mid_direction` down/up for 3 consecutive closed bars → full close |
| 6 | Trailing | Drawdown from peak of `4.5×ATR` (before partial) / `2.5×ATR` (after partial) → full close |
| 7 | Post-partial breakeven | After partial, close returns to entry price → full close |

Since v2.4 `BB_HARD_STOP_ENABLED=False`, the BB band hard-stop branches no longer fire. While the engine protection layer owns partial exits it **does not call the strategy's `check_partial_exit`** (prevents double partials on one ticket); the hook remains for scenarios with the protection layer disabled.

## Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| ADX_MIN_STRONG_RANGING / MAX | 10 / 15 | Strong-range zone, left-closed right-open |
| ADX_MIN_STRONG_TREND | 25 | Strong-trend lower bound, no upper bound |
| DI_GATE | 2 | ±DI absolute difference must strictly exceed this |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | K boundary at entry |
| SL_ATR_MULT | 2.5 | Server hard-stop multiplier (floor 30 points) |
| PARTIAL_TP_ATR / FRAC | 1.5 / 0.5 | Partial TP distance and fraction |
| PROTECTION_BE_TRIGGER_ATR | 0.85 | Engine breakeven arming line (lowered from 1.0 in v2.4) |
| TRAIL_ATR / PARTIAL_TRAIL_ATR | 4.5 / 2.5 | Trailing before / after partial |
| EXIT_CONFIRM_BARS | 3 | Consecutive bars to confirm reversal |
| BB_HARD_STOP_ENABLED | False | BB hard stop disabled in v2.4 |
| BB_EXTREME_TOLERANCE | 3 | Band-touch tolerance (points) |

## Backtest Evidence

v2.0 three-factor exit scan (`backtest/followave_v19_recent_windows.py`, multi-position parallel max_positions=5):

| Window | Combo (sl/pt/trail) | Trades | Win% | Net PnL | Win/Loss | ex-Top5 |
|---|---|---:|---:|---:|---:|---:|
| 3Y | **2.5 / 4.0 / 4.5** | 4,143 | 57.0% | +6,475 | 0.84 | +4,985 |
| 5Y | **2.5 / 4.0 / 4.5** | 7,089 | 56.4% | +2,760 | 0.80 | +1,270 |

Versus v1.9 (sl=3.0 / pt=2.5 / trail=4.0): 3Y win/loss 0.65→0.84, ex-Top5 +66%, 5Y ex-Top5 from -980 to +1,270. The full 20-year sample is still negative; use the 3Y window for live reference and prepare risk control for the 5Y drawdown.

The v2.4 three-leg combination (`backtest/followave_exit_combo_M15.json`) improves all three data sources simultaneously: kline PF 0.82→0.84, am 1.03→1.17, db 1.04→1.21. Lowering the partial line to 1.5 alone degrades kline results — **the three legs must be applied together**. Breakeven 0.5 is a cliff; 0.85 is the left edge of the plateau.

## Deployment & Contract

- `generate_signal()` returns an 8-tuple; signals use bar1. `candles[-1]`, live ticks and self-computed indicators are prohibited (pre-commit gate E12).
- Exit hooks: `check_partial_exit` (0~1 partial), `check_ema20_exit` (full close), `mark_extreme_entry`.
- Exit state `_exit_state` (exit_count / trail_peak / last_bar_time / touched_bb_extreme / partial_done / partial_atr) uses atomic writes + 15s throttle + 48h TTL + 50-ticket cap, fixing trail_peak amnesia after a full process restart.
- Indicator sourcing follows DataFactory v19: EA/DF direct values take priority over TA-Lib fallback, frozen into one authoritative snapshot per closed bar.

## Known Limitations

- The dual ADX band skips all 15–25 regimes (including some genuine trends) in exchange for PF and ex-Top5 robustness.
- While the protection layer is active, the strategy-side partial hook is not called; parameter changes must distinguish the engine layer from the strategy-side post-partial layer.
- A 0.01 lot cannot be split, so partial TP never fires and only breakeven + trailing apply.
- Structurally positive over the recent 3–5 years but negative over full history; not a cross-regime steady-state strategy.

## Version History

| Version | Date | Change |
|---------|------|--------|
| v2.4 | 2026-11-04 | Three-leg exit: engine breakeven 1.0→0.85×ATR, BB hard stop disabled, partial line 2.0→1.5×ATR; PF improved on all three windows, magic stays 661408 |
| v2.2 | 2026-10-29/30 | Engine protection layer aligned; 8th tuple item reports four numeric gates, 7th is a None placeholder; no trading-behavior change |
| v2.1 | 2026-10-23 | Removed `_verify_entry`, fixing mass voided tickets caused by the forming bar rejecting closed-bar signals |
| v2.0 | 2026-10-21 | 3Y/5Y scans re-derived exit parameters (SL 2.5 / PT 4.0 / Trail 4.5), magic 661406 |
| v1.9 | 2026-10-20 | Dual ADX band `[10,15)∪[25,∞)`, excluding the 15-25 zone, magic 661405 |
| v1.8 | 2026-10-13 | Range-regime exit optimization: 2.5ATR partial + breakeven + 2.5 remaining trail, magic 661404 |
| v1.7 | 2026-10-14 | Exit-state persistence, fixing trail_peak amnesia on restart |
| v1 | 2026-08-21 | First release |

---
name: m30_followave_st3_obs_v1
magic: 661410
type: trend
display: M30 FollowAve ST3 Observer v1.1 — Read-Only Classic 3.0x SuperTrend
desc: M30 trend following (FollowAve v2.2 trading skeleton) plus a read-only classic 3.0x SuperTrend observer. Entry by ADX≥20, ±DI, Stoch cross and BBI/BB-mid; ST direction/line values are recorded in the signal snapshot and gate panel only, with pass_ always True and no trade interception
desc_en: M30 trend following (FollowAve v2.2 trading skeleton) plus a read-only classic 3.0x SuperTrend observer. Entry by ADX≥20, ±DI, Stoch cross and BBI/BB-mid; ST direction/line values are recorded in the signal snapshot and gate panel only, with pass_ always True and no trade interception
display_en: M30 FollowAve ST3 Observer v1.1 — Read-Only Classic 3.0x SuperTrend
---

# M30 FollowAve ST3 Observer · v1.1

> This document describes the currently deployed version `strategies/20261109_m30_followave_st3_obs_v1_1.py`
> (STRATEGY_VERSION=v1.1, magic 661410). It replaced the retired `m30_followave` (661409) on 2026-11-05;
> v1.1 (2026-11-09) only corrects docstring version text, with no trading-logic change.
> **This is an observation build**: SuperTrend participates in no entry or exit decision; it only records
> bar1 observations for later research.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | m30_followave_st3_obs_v1 |
| Version | v1.1 |
| Magic | 661410 |
| Timeframe | M30 |
| Max positions | 1 (see runtime_config.json) |
| File | `strategies/20261109_m30_followave_st3_obs_v1_1.py` |
| State persistence | `data/strategy_state/m30_followave_st3_obs_v1_exit_state.json` |
| Research basis | STQQE multi-timeframe backtest report, 2026-11-04 (research archive `organized_docs/06`; exact filename in the Chinese document) |
| Status | Live with a read-only observer gate (no trade interception) |

## Strategy Positioning

It keeps the complete FollowAve v2.2 trading skeleton (M30 single ADX gate ≥20, Stoch cross + BBI/BB-mid location, three-stage partial / breakeven / trailing exit). The **only addition** is registering a classic fixed 3.0x SuperTrend as a read-only bar1 indicator. Observations are written to two places: `generate_signal`'s 6th item `indicator_values["st_obs"]`, and the 8th item's `st_classic_3` gate (`pass_` always `True`). It therefore changes no trade, and only accumulates live samples of "ST direction / line value on a closed bar vs subsequent price action".

STQQE research conclusions (STQQE multi-timeframe backtest report, 2026-11-04, in the research archive):
- On M15 / H1, using the ST line as trailing is negative at every multiplier (2.0–6.0);
- On M30, only 3.0–4.0 outperforms by parameter fitting (E6 3Y PF 1.626, E5 3Y 1.312), attributable to **exit-width effects** rather than inherent ST-line superiority; 2.0x is negative on all three timeframes;
- M15 and M30 disagree, so FollowAve's dual-timeframe rule fails → **must not be deployed as an exit**;
- The only deployable item: fixed 3.0x ST as a read-only indicator, recomputed in full by DataFactory on each new bar and frozen into a snapshot — never recomputed per tick.

> ⚠️ This strategy depends on `st_classic_os/ts/line`, provided since DataFactory v18 (using TA-Lib ATR(10), not Pine ATR). That is acceptable for observation; if it were ever wired into trading, the Pine lossless calculation would be required first.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| ① | ADX trend gate | `ADX ≥ 20` (M30 single gate, unlike M15's dual band) |
| ② | ±DI spread | `PDI > NDI` and `|PDI − NDI| > 2` |
| ③ | Close vs BBI | `close > BBI` |
| ④ | Stoch golden cross | On the closed bar `K > D` and previous `K ≤ D`, with `K < 80` |
| ⑤ | BB midline | `close ≥ BB mid` |
| ⑥ | ST read-only observation | Records `st_os` / `st_ts` / `st_line` (bar1); **not part of the decision** |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| ① | ADX trend gate | `ADX ≥ 20` |
| ② | ±DI spread | `NDI > PDI` and `|PDI − NDI| > 2` |
| ③ | Close vs BBI | `close < BBI` |
| ④ | Stoch death cross | On the closed bar `K < D` and previous `K ≥ D`, with `K > 20` |
| ⑤ | BB midline | `close ≤ BB mid` |
| ⑥ | ST read-only observation | Same as long, record only |

All criteria use the closed bar1 (`candles[-2]`), read via `get_indicator()`. `generate_signal` returns an 8-tuple whose 8th item reports five gates (`adx_min` / `di_diff` / `price_bbi` / `stoch_cross` / `st_classic_3`); the last is an observation slot with `pass_=True` always.

## Exit Logic

| Priority | Method | Trigger |
|---|---|---|
| 1 | Server hard stop | `max(3.0×ATR, 30.0)` from entry, TP=0 |
| 2 | Partial take-profit | Closed bar1 reaches `entry ± 2.0×ATR` (ATR frozen at entry) → close 50%; 0.01 lot is not split |
| 3 | Overbought/oversold cross TP | Touched BB upper/lower band (±3 points) + Stoch K>80 death cross / K<20 golden cross → full close |
| 4 | Trend reversal | `close < BBI` (`> BBI` for shorts) with `bb_mid_direction` down/up for 3 consecutive closed bars → full close |
| 5 | BB hard stop | Close breaks below the lower / above the upper BB band → full close (**enabled** in this build, unlike M15 v2.3) |
| 6 | Post-partial breakeven | After partial, close returns to entry → full close |
| 7 | Trailing | Drawdown from peak of `2.5×ATR` (before partial) / `1.5×ATR` (after partial) → full close |

`PROTECTION_BE_TRIGGER_ATR=0.0` disables the engine's tick-level breakeven (inherited from v2.2); breakeven is handled by the strategy-side post-partial branch. ST observations participate in **none** of the rules above.

## Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| ADX_MIN | 20 | M30 single trending-market gate |
| DI_GATE | 2 | ±DI absolute difference must strictly exceed this |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | K boundary at entry |
| PARTIAL_TP_ATR / FRAC | 2.0 / 0.5 | Partial TP distance and fraction |
| TRAIL_ATR / PARTIAL_TRAIL_ATR | 2.5 / 1.5 | Trailing before / after partial |
| PARTIAL_BE_ENABLED | True | Post-partial breakeven enabled |
| PROTECTION_BE_TRIGGER_ATR | 0.0 | Engine tick-level breakeven disabled |
| EXIT_CONFIRM_BARS | 3 | Consecutive bars to confirm reversal |
| BB_EXTREME_TOLERANCE | 3 | Band-touch tolerance (points) |
| ST observer multiplier | 3.0 (fixed) | `st_classic_os/ts/line` supplied by DataFactory |

## Research Basis & Backtest Note

**This strategy has no independent backtest** — v1 changes no trading logic versus v2.2 and the observer gate always passes, so theoretical trades are identical. The table below is the STQQE study's verdict on "ST line as trailing", explaining **why only observation was deployed**; it is not performance data for this strategy:

| Research item | Conclusion |
|---|---|
| Classic 2.0–6.0x ST trailing on M15/H1 | Negative at every multiplier |
| M30 3.0–4.0x | Outperforms by parameter fitting (E6 3Y PF 1.626, E5 3Y 1.312), attributed to exit-width effect |
| M15 vs M30 | Disagree; FollowAve dual-timeframe rule fails |
| C−B 27-combination control | 24 negative / 27 with reduced PF |

> Note: do not use "classic 3.0x PnL ≤ 0 without exception" as an argument — M30 has 7 positive cells; that premise was overturned by the QA second-layer review.

## Deployment & Contract

- `generate_signal()` returns an 8-tuple; signals use bar1. `candles[-1]`, live ticks and self-computed indicators are prohibited (E12).
- Exit hooks: `check_partial_exit`, `check_ema20_exit`, `mark_extreme_entry`; exit state persisted under `data/strategy_state/` (atomic write + 15s throttle + 48h TTL + 50-ticket cap).
- Indicator sourcing follows DataFactory v19: EA/DF direct values take priority over TA-Lib fallback, frozen into one authoritative snapshot per closed bar; ST observation comes from `_ta_only_indicators`, fully recomputed and frozen on each new bar.
- Version discipline: magic 661410 retained, no legacy magic; the old `m30_followave` (661409) was retired on 2026-11-05.

## Known Limitations

- The observation build delivers no trading improvement while occupying a runtime slot and a position allowance; its value is accumulating live ST samples.
- The ST line uses TA-Lib ATR(10), which differs from Pine RMA (RSI/ATR up to 2.3 / 0.17 points); **not suitable for exact porting or trading**.
- Shares the FollowAve skeleton with `m15_followave`, so directions are highly correlated; watch overlapping positions in the same pool.
- M30 uses the single ADX≥20 gate while M15 uses a dual band; cross-timeframe comparisons must be kept separate.

## Version History

| Version | Date | Change |
|---------|------|--------|
| v1.1 | 2026-11-09 | Maintenance: docstring first line changed from "v2.2 skeleton" to v1.1 to align with `STRATEGY_VERSION` (former E11 ERROR); magic, entry, exit, ST observation and all parameters unchanged |
| v1 | 2026-11-05 | Added read-only classic 3.0x SuperTrend observation based on STQQE research, replacing retired `m30_followave` (661409); trading logic inherited from the v2.2 skeleton |

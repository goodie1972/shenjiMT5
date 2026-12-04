---
name: m30_followave_st3_obs_v1
magic: 661410
type: trend
display: M30 FollowAve ST3 Observer v1.3 -- Read-Only 3.0x SuperTrend + ADX Ceiling 25
desc: M30 trend following (FollowAve v2.2 trading skeleton) plus a read-only classic 3.0x SuperTrend observer. Entry by ADX>=25 (raised from 20 in v1.3 to reject the all-loss ADX 20-25 "death zone"), +/-DI spread, Stoch cross and BBI/BB-mid; ST direction/line values recorded in signal snapshot only, pass_ always True
desc_en: M30 trend following (FollowAve v2.2 trading skeleton) plus a read-only classic 3.0x SuperTrend observer. Entry by ADX>=25 (raised from 20 in v1.3 to reject the all-loss ADX 20-25 death zone), +/-DI spread, Stoch cross and BBI/BB-mid; ST direction/line values recorded in signal snapshot only, pass_ always True
display_en: M30 FollowAve ST3 Observer v1.3 -- Read-Only Classic 3.0x SuperTrend + ADX Ceiling 25
category: Trend
comfort_zone_cn: ADX >=25; MSK 08:00-23:00; SuperTrend aligned with +/-DI
comfort_zone_en: ADX >=25 (rejects 20-25 death zone); MSK 08:00-23:00; SuperTrend direction aligned with +/-DI
---

# M30 FollowAve ST3 Observer · v1.3

> This document describes the currently deployed version `strategies/20261109_m30_followave_st3_obs_v1_3.py`
> (STRATEGY_VERSION=v1.3, magic 661410). Documents for v1.1 / v1.2 are kept as records in backup/.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | m30_followave_st3_obs_v1 |
| Version | v1.3 |
| Magic | 661410 |
| Timeframe | M30 |
| Max positions | 1 (see runtime_config.json) |
| File | `strategies/20261109_m30_followave_st3_obs_v1_3.py` |
| State persistence | `data/strategy_state/m30_followave_st3_obs_v1_exit_state.json` |
| Research basis | `organized_docs/06_研究存档/STQQE_回测与多周期验证报告_2026-11-04.md` |
| Status | Live in the paper pool (enabled=true, max_positions=1) |

## Strategy Positioning

This strategy uses the full FollowAve v2.2 trading skeleton for M30 (**ADX >= 25** single gate, Stoch cross + BBI/BB-mid positioning, three-leg exit with partial/breakeven/trailing), **plus** registering the classic fixed 3.0x SuperTrend as a bar1 read-only observer metric. The ST value is written to `indicator_values["st_obs"]` and the gate panel (8th tuple item, `st_classic_3`, `pass_=True`) but does not affect any entry or exit decision.

### Why raise ADX_MIN from 20 to 25 (v1.3 upgrade rationale)

Full historical analysis across 22 paper trades reveals a clear bifurcation:

| ADX Range | Trades | Win% | Total PnL | Avg/Trade |
|---|---:|---:|---:|---:|
| **20-25** | **5** | **0%** | **-$91** | **-$18.3** |
| 25-30 | 9 | 89% | +$212 | +$23.6 |
| 30-35 | 5 | 80% | +$55 | +$11.1 |
| 40-45 | 2 | 100% | +$41 | +$20.5 |

The ADX 20-25 band is the "grey zone" where the trend has just started but momentum is insufficient -- the gate opens but price can't sustain a move, leading to whipsaw stop-outs. The Nov 16-17 triple loss streak (ADX=20.8, 21.8, 20.2) all fell in this death zone. v1.3 filters these out entirely.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| 1 | ADX threshold | `ADX >= 25` (v1.3: raised from 20 to reject the ADX 20-25 death zone) |
| 2 | +/-DI spread | `PDI > NDI` and `|PDI - NDI| > 2` |
| 3 | Close vs BBI | `close > BBI` |
| 4 | Stoch golden cross | On the closed bar `K > D` and previous `K <= D`, with `K < 80` |
| 5 | BB midline | `close >= BB mid` |
| 6 | ST read-only observer | Records `st_os` / `st_ts` / `st_line` on bar1, **does not participate in decisions** |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| 1 | ADX threshold | `ADX >= 25` |
| 2 | +/-DI spread | `NDI > PDI` and `|PDI - NDI| > 2` |
| 3 | Close vs BBI | `close < BBI` |
| 4 | Stoch death cross | On the closed bar `K < D` and previous `K >= D`, with `K > 20` |
| 5 | BB midline | `close <= BB mid` |
| 6 | ST read-only observer | Same as long side, recording only |

All criteria use the closed bar1 (`candles[-2]`), read through `get_indicator()`. The 8th tuple reports 5 gates: `adx_min` / `di_diff` / `price_bbi` / `stoch_cross` / `st_classic_3`; the last is an observation slot with `pass_=True` always.

## Exit Logic

| Priority | Method | Trigger |
|---|---|---|
| 1 | Server-side hard stop | `max(3.0xATR, 30.0)` from entry, TP=0 |
| 2 | Partial take-profit | Bar1 close reaches `entry +/- 2.0xATR` (ATR frozen at entry) -> close 50%; skipped at 0.01 lot |
| 3 | Overbought/oversold cross TP | Touched BB upper/lower band (+/-3 points) + Stoch K>80 death cross / K<20 golden cross -> full close |
| 4 | Trend reversal | `close < BBI` (`> BBI` for shorts) with `bb_mid_direction` down/up for 3 consecutive bars -> full close |
| 5 | BB hard stop | Close below BB lower band / above BB upper band -> full close (**enabled** in this version) |
| 6 | Post-partial breakeven | After partial, close returns to entry price -> full close |
| 7 | Trailing | Drawdown from peak of `2.5xATR` (pre-partial) / `1.5xATR` (post-partial) -> full close |

`PROTECTION_BE_TRIGGER_ATR=0.0` disables engine-level tick breakeven (inherited from v2.2); post-partial breakeven is handled by the strategy's own branch.

## Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| ADX_MIN | 25 | v1.3 raised from 20; ADX 20-25 death zone rejected (0W/5L/-91) |
| DI_GATE | 2 | +/-DI absolute difference must strictly exceed this |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | K boundary at entry |
| PARTIAL_TP_ATR | 2.0 | Partial TP distance (ATR frozen at entry) |
| TRAIL_ATR / PARTIAL_TRAIL_ATR | 2.5 / 1.5 | Trailing before / after partial |
| EXIT_CONFIRM_BARS | 3 | Consecutive bars for trend reversal confirmation (profit phase) |
| EXIT_CONFIRM_BARS_LOSS | 2 | Accelerated confirmation when underwater (v1.2 added) |
| PROTECTION_BE_TRIGGER_ATR | 0.0 | Engine breakeven disabled, strategy post-partial breakeven takes over |
| BB_HARD_STOP_ENABLED | True | BB hard stop enabled (differs from m15 followave) |
| BB_EXTREME_TOLERANCE | 3 | Band-touch tolerance (points) |

## Backtest Evidence (Historical Paper Trades)

| Window | Trades | PF | WR | Total PnL |
|---|---:|---:|---:|---:|
| Full history | 22 | 1.98 | 64% | +$205 |
| **ADX >= 25 (v1.3 filter)** | **17** | **3.50** | **82%** | **+$296** |
| ADX 20-25 (old gate) | 5 | 0.00 | 0% | -$91 |

With v1.3's gate, theoretical performance: 17 trades / PF=3.50 / WR=82%.

## Known Limitations

- Raising the ADX gate may miss some genuine trend starts that begin in the ADX 20-25 range (false negatives).
- The ST observer depends on DataFactory v18 (TA-Lib ATR(10)口径); if ever connected to actual exits, switch to Pine ATR first.
- Structurally positive over recent years but negative over full 20-year history.

## Version History

| Version | Date | Change |
|---------|------|--------|
| v1.3 | 2026-11-18 | ADX_MIN raised 20->25, rejecting the ADX 20-25 death zone (5 trades, 0 wins, -$91 total). Magic/exit/ST observer unchanged |
| v1.2 | 2026-11-12 | Dynamic trend-reversal confirmation window: 3 bars (profit phase) / 2 bars (loss phase) |
| v1.1 | 2026-11-09 | Docstring alignment fix only, zero logic changes |
| v1 | 2026-11-05 | Initial release: FollowAve v2.2 skeleton + SuperTrend 3.0x read-only observer |

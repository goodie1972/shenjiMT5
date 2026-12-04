---
name: m30_followave_st3_obs_v1
magic: 661410
type: trend
display: M30 FollowAve ST3 Observer v1.5 -- ADX Ceiling 45 + Read-Only 3.0x SuperTrend
desc: M30 trend following (FollowAve v2.2 trading skeleton) plus a read-only classic 3.0x SuperTrend observer. Entry by ADX band 25<=ADX<=45 (v1.5 adds the 45 ceiling to reject exhaustion; v1.3 raised the floor from 20 to reject the all-loss ADX 20-25 "death zone"), +/-DI spread, Stoch cross and BBI/BB-mid; ST direction/line values recorded in signal snapshot only, pass_ always True
desc_en: M30 trend following (FollowAve v2.2 trading skeleton) plus a read-only classic 3.0x SuperTrend observer. Entry by ADX>=25 (raised from 20 in v1.3 to reject the all-loss ADX 20-25 death zone), +/-DI spread, Stoch cross and BBI/BB-mid; ST direction/line values recorded in signal snapshot only, pass_ always True
display_en: M30 FollowAve ST3 Observer v1.5 -- ADX Ceiling 45 + Read-Only Classic 3.0x SuperTrend
category: Trend
comfort_zone_cn: 25<=ADX<=45; MSK 08:00-23:00; SuperTrend aligned with +/-DI
comfort_zone_en: 25<=ADX<=45 (rejects 20-25 death zone and >45 exhaustion); MSK 08:00-23:00; SuperTrend direction aligned with +/-DI
---


# M30 FollowAve ST3 Observer · v1.5

> This document describes the currently deployed version `strategies/20261109_m30_followave_st3_obs_v1_5.py`
> (STRATEGY_VERSION=v1.5, magic 661410). Documents for earlier versions are kept in backup/.
> v1.5 (2026-11-23) entry quality: adds `ADX_MAX=45`; ADX>45 is treated as trend exhaustion and rejected. See `research/followave_st3_risk_control_study_2026-11-23.md`: cap=45 gives 193 trades / PF 0.86, cap=35 only 125 / PF 0.77; user chose 45. Six-step release: new `_v1_5.py`, old v1.4 moved to backup/.
> v1.4 (2026-11-18) protection fix: `PROTECTION_BE_TRIGGER_ATR` restored from `0.0` to `1.0` (global default), re-enabling engine tick-level breakeven. ADX_MIN=25 / ST observer / magic 661410 unchanged.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | m30_followave_st3_obs_v1 |
| Version | v1.5 |
| Magic | 661410 |
| Timeframe | M30 |
| Max positions | 1 (see runtime_config.json) |
| File | `strategies/20261109_m30_followave_st3_obs_v1_5.py` |
| State persistence | `data/strategy_state/m30_followave_st3_obs_v1_exit_state.json` |
| Research basis | `organized_docs/06_研究存档/STQQE_回测与多周期验证报告_2026-11-04.md` |
| Status | Live in the paper pool (enabled=true, max_positions=1) |

## Strategy Positioning

This strategy uses the full FollowAve v2.2 trading skeleton for M30 (**25<=ADX<=45** dual gate, Stoch cross + BBI/BB-mid positioning, three-leg exit with partial/breakeven/trailing), **plus** registering the classic fixed 3.0x SuperTrend as a bar1 read-only observer metric and the v1.5 ADX ceiling 45 (rejecting exhaustion readings). The ST value is written to `indicator_values["st_obs"]` and the gate panel (8th tuple item, `st_classic_3`, `pass_=True`) but does not affect any entry or exit decision.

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
| 1 | ADX threshold | `25 <= ADX <= 45` (v1.3 raised floor 20→25 to reject death zone; v1.5 adds ceiling 45 to reject exhaustion) |
| 2 | +/-DI spread | `PDI > NDI` and `|PDI - NDI| > 2` |
| 3 | Close vs BBI | `close > BBI` |
| 4 | Stoch golden cross | On the closed bar `K > D` and previous `K <= D`, with `K < 80` |
| 5 | BB midline | `close >= BB mid` |
| 6 | ST read-only observer | Records `st_os` / `st_ts` / `st_line` on bar1, **does not participate in decisions** |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| 1 | ADX threshold | `25 <= ADX <= 45` |
| 2 | +/-DI spread | `NDI > PDI` and `|PDI - NDI| > 2` |
| 3 | Close vs BBI | `close < BBI` |
| 4 | Stoch death cross | On the closed bar `K < D` and previous `K >= D`, with `K > 20` |
| 5 | BB midline | `close <= BB mid` |
| 6 | ST read-only observer | Same as long side, recording only |

All criteria use the closed bar1 (`candles[-2]`), read through `get_indicator()`. The 8th tuple reports 5 gates: `adx_band` / `di_diff` / `price_bbi` / `stoch_cross` / `st_classic_3`; the last is an observation slot with `pass_=True` always. v1.5 renamed `adx_min` to `adx_band` (threshold displayed as range `[25,45]`).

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

`PROTECTION_BE_TRIGGER_ATR=1.0` (restored in v1.4): once unrealized PnL reaches 1.0xATR (frozen at entry), the engine moves the server SL to entry on tick, closing the gap left by v1.1-v1.3. The strategy's own post-partial breakeven branch is retained. Note that partial TP is skipped at 0.01 lot, so the post-partial branch was effectively dead for paper trades before v1.4 -- this is exactly why v1.4 restored engine-level breakeven.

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
| PROTECTION_BE_TRIGGER_ATR | 1.0 | v1.4 restored engine tick-level breakeven (0.0 in v1.1-v1.3) |
| BB_HARD_STOP_ENABLED | True | BB hard stop enabled (differs from m15 followave) |
| BB_EXTREME_TOLERANCE | 3 | Band-touch tolerance (points) |

## Backtest Evidence (Historical Paper Trades)

| Window | Trades | PF | WR | Total PnL |
|---|---:|---:|---:|---:|
| Full history | 22 | 1.98 | 64% | +$205 |
| **ADX >= 25 (v1.3 filter)** | **17** | **3.50** | **82%** | **+$296** |
| ADX 20-25 (old gate) | 5 | 0.00 | 0% | -$91 |

With v1.3's gate, theoretical performance: 17 trades / PF=3.50 / WR=82% (backtest used v1.3 parameters; v1.4 only restored engine breakeven and has not been re-run over the full sample -- verify with live fills).

## Known Limitations

- Raising the ADX gate may miss some genuine trend starts that begin in the ADX 20-25 range (false negatives).
- The ST observer depends on DataFactory v18 (TA-Lib ATR(10)口径); if ever connected to actual exits, switch to Pine ATR first.
- Structurally positive over recent years but negative over full 20-year history.

## Version History

| Version | Date | Change |
|---------|------|--------|
| v1.5 | 2026-11-23 | Entry quality: adds ADX ceiling 45 (25<=ADX<=45), rejecting >45 exhaustion. cap=45 PF 0.86 vs no-cap 0.82 and cap=35 0.77; magic / exits / breakeven unchanged |
| v1.4 | 2026-11-18 | Protection fix: PROTECTION_BE_TRIGGER_ATR 0.0->1.0, restoring engine tick-level breakeven and fixing the dead post-partial branch at 0.01 lot. Magic / entry / ST observer / other exits unchanged |
| v1.3 | 2026-11-18 | ADX_MIN raised 20->25, rejecting the ADX 20-25 death zone (5 trades, 0 wins, -$91 total). Magic/exit/ST observer unchanged |
| v1.2 | 2026-11-12 | Dynamic trend-reversal confirmation window: 3 bars (profit phase) / 2 bars (loss phase) |
| v1.1 | 2026-11-09 | Docstring alignment fix only, zero logic changes |
| v1 | 2026-11-05 | Initial release: FollowAve v2.2 skeleton + SuperTrend 3.0x read-only observer |

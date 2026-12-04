# Chan Lun ZS Breakout Strategy zs_breakout · v2.1

> **2026-10-29 change (engine protection layer)**: protective exits are now executed tick-by-tick by the engine —
> **partial take-profit enabled at 2.0×ATR / 50%** (was disabled in v2.0), breakeven **1.0×ATR**, trailing **3.0×ATR**;
> **magic stays 661803** (version bumps do not change magic; only renames/new strategies do); a partial requires ≥0.02 lots (0.01 lots are managed by breakeven + trailing).
> The rest of this document is the design/backtest record of v2.1; the strategy file is authoritative
> (see its CHANGELOG entry v2.2).


## Basic Info

| Property | Value |
|----------|-------|
| Strategy Name | zs_breakout |
| Version | v2.1 |
| Magic | 661803 |
| Timeframe | M30 |
| Max Positions | See runtime_config.json |
| File | `strategies/20261024_zs_breakout_v3.py` |
| State Persistence | `data/strategy_state/zs_breakout_exit_state.json` |

## Strategy Overview

Chan Lun central-pivot (ZS) breakout: K-line inclusion merging → fractals (require j+2 confirmation) → 4 consecutive endpoints define ZS → close breaks ZS range ± margin×ATR for entry.

v2.0 is the optimized version based on 70-parameter grid scan + MAE death-zone analysis + walk-forward validation. Key changes: partial exit disabled, hold 24→32, SL 2.0→3.0, trend filter disabled.

## Entry Logic

1. **ZS confirmation**: Within LOOKBACK(600) window, inclusion_stream → fractals_with_confirm → zhongshu_events, use most recent confirmed ZS `zs[-1]`.
2. **Breakout**: bar1 close > `z.high + 0.25×ATR` → long; close < `z.low - 0.25×ATR` → short. Each ZS triggered once (`_triggered` dedup).
3. **Per-bar dedup**: Same closed bar1 emits at most one signal.
4. **H4 slope gate** (enabled): Recent 4 closed H4 close avg vs prev 4 avg, direction must match breakout. Insufficient data → pass.
5. **Trend filter** (v2.0 disabled): M30 ema20 vs ema60. Backtest showed disabling improves PnL -5016→-4205; H4 gate suffices.

## Exit Logic

| Exit Method | Trigger Condition | Priority |
|-------------|-------------------|----------|
| Hard SL | Server 3.0×ATR | 1 (highest) |
| hold_bars | 32 M30 bars (16h) elapsed | 2 |
| ZS mid cross | bar1 close crosses back through ZS mid + profit≥0.5×ATR | 3 |
| Partial exit | v2.0 disabled (partial_atr=0.0) | — |

## Parameter Table

| Parameter | v1.2 | v2.0 | Description |
|-----------|------|------|-------------|
| hold_bars | 24 | **32** | Max hold bars, plateau center |
| atr_margin | 0.25 | 0.25 | Breakout threshold (unchanged) |
| use_h4_gate | True | True | H4 slope gate (unchanged, required) |
| use_trend_filter | True | **False** | M30 trend filter (disabled) |
| sl_atr_mult | 2.0 | **3.0** | Hard SL multiplier (MAE death zone) |
| exit_cross_atr_min | 0.5 | 0.5 | Mid cross min profit (unchanged) |
| partial_atr | 1.0 | **0.0** | Partial exit trigger (disabled) |
| partial_frac | 0.5 | **0.0** | Partial fraction (disabled) |
| LOOKBACK | 600 | 600 | ZS scan window (unchanged) |

## Backtest Baseline

M30 full 243,595 bars (2006-10 ~ 2026-10), multi-position parallel mp5, cost included.

### v1.2 → v2.0 Backtest Comparison

| Metric | v1.2 | v2.0 | Change |
|--------|------|------|--------|
| Trades | 17929 | 12073 | -33% |
| Win% | 59.6 | 43.9 | -15.7pp (low win, high payoff) |
| Net PnL | -5016 | +17422 | +22438 |
| Drawdown | 6908 | 2822 | -59% |
| Sharpe* | -2.43 | 4.32 | +6.75 |
| Sortino | — | 8.32 | — |
| Calmar | — | 6.17 | — |
| PF | — | 1.16 | — |
| 3yr PnL | +1065 | +11154 | +10089 |
| 1yr PnL | +252 | +11154 | +10902 |

### Parameter Grid Scan Comparison

70-parameter grid (hold 24~60 × sl 2.0~5.0) Sharpe heatmap:
- **Plateau** (Sharpe>4.0): hold 28~44 × sl 2.5~4.0, 15 parameter sets
- v2.0 params (hold=32, sl=3.0) at plateau center (Sharpe=4.32)
- Adjacent params (hold±4, sl±0.5) Sharpe change < 0.7 → robust selection

### Walk-forward Comparison

| Combo | IS Sharpe(06-20) | OOS Sharpe(21-26) | OOS/IS | Verdict |
|-------|-----------|------------|--------|---------|
| v2.0 (h32,sl3.0) | 3.29 | 3.14 | 95.4% | Most robust |
| opt1 (h36,sl3.0) | 3.41 | 2.95 | 86.5% | Robust |
| opt2 (h48,sl3.0) | 3.32 | 2.63 | 79.2% | OOS decay |
| opt_sl40 (h36,sl4.0) | 3.08 | 2.96 | 96.0% | Lowest IS |

v2.0 chose hold=32 over 36/48: highest IS→OOS retention (95.4%), plateau center, adjacent param Sharpe change < 0.4.

## CHANGELOG

- **v2.0** (2026-10-20): Optimized params based on 70-grid scan + MAE death-zone + walk-forward. hold 24→32, SL 2.0→3.0, partial exit disabled, trend filter disabled. Backtest: 12073 trades/43.9%/+17422/Sharpe4.32/DD2822.
- **v1.2** (2026-10-13): Full rewrite. Self-contained Chan Lun functions, per-bar dedup, state persistence.
- **v1.1** (2026-10-13): Fixed reload_config crash (Ellipsis placeholder).
- **v1** (2026-10-12): Initial entry into pool.

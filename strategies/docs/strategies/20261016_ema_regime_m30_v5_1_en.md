# EMA Regime Dual-Layer Resonance Trend Strategy · v5.1

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | ema_regime_m30_v5_1 |
| Version | v5.1 |
| Magic | 661705 (shared with v5) |
| Takeover legacy magics | 661701, 661703, 661704 |
| Timeframe | M30 |
| Direction | Long-only |
| Max positions | See runtime_config.json |
| File | `strategies/20261016_ema_regime_m30_v5_1.py` |
| State persistence | `data/strategy_state/ema_regime_m30_v5_1_exit_state.json` |
| Backtest scripts | `backtest/ema_regime_v5_grid.py`, `backtest/ema_regime_v5_1_dual_period.py`, `backtest/ema_regime_v5_1_yearly.py` |

## Positioning

EMA Regime is a **long-only trend-following strategy built on EMA20/60 + BBI dual-layer resonance**. Core idea: the moving-average layer (EMA20 > EMA60 with the fast-line slope advantage widening) and the oscillator-energy layer (BBI dual lines diverging in the same direction) jointly confirm "an uptrend is accelerating"; combined with an ADX trend gate, an ATR 30th-percentile volatility gate, and pullback positioning, it only enters on trend pullbacks. Exits use a three-stage structure: BBI death-cross partial exit, EMA death-cross full close, with Chandelier peak tracking and a time stop as backstops.

v5.1 is the **best combination #6** of the v5 grid scan (36 combinations) and the only ema_regime version kept in `strategies/` (v1–v4 archived to `backup/20261017_135529/`).

Last-3-year validation (vs the v5 baseline):

| Metric | v5 | v5.1 | Change |
|--------|-----|------|--------|
| Trades | — | 32 | — |
| Win rate | 20.7% | **40.6%** | +96% |
| Net PnL | +$49.88 | **+$185.77** | +272% |
| Sharpe | 0.89 | **2.86** | +221% |
| PF | — | 1.82 | — |
| Calmar | — | 1.09 | — |
| PnL ex-Top5 | -$218.54 | -$151.97 | improved $66 |

All backtest targets (3Y Sharpe ≥ 1.0, PF ≥ 1.5, win rate ≥ 40%) **achieved**.

## Entry Logic

All conditions evaluated on closed bar1 (`candles[-2]`); the forming bar0 must never be used:

1. **ADX gate**: ADX ≥ 15 (trending-market filter).
2. **ATR volatility gate**: current ATR ≥ 30th percentile of the last 200 historical ATR values (activated only with ≥ 50 samples; linear-interpolation percentile). No entry in low-volatility regimes.
3. **L1 moving-average layer (EMA20/60)**:
   - Direction: `ema_20 > ema_60` (trade with the trend, longs only);
   - Slope spread: `dnsp_ema = slope(ema_20) − slope(ema_60) ≥ 0.02`, slope defined as `(s[-1]−s[-2])/2` (identical to the backtest, computed on DB-aligned `get_indicator_series` data — one value per bar, naturally deduplicated);
   - Pullback positioning: `(close − ema_20) / ATR ∈ [−0.3, +0.5]` — board only near the moving-average pullback, never chase.
4. **L2 oscillator-energy layer (BBI dual lines)**:
   - Direction: `bbi_a > bbi_b`;
   - Slope spread: `dnsp_bbi = slope(bbi_a) − slope(bbi_b) ≥ 0.01`;
   - v5.1 **removed the BBI lead gate** (`BBI_LEAD_EMA: 0.2 → 0`), loosening entry.
5. **Per-bar dedup**: at most one signal per closed bar1 (guarded by `_last_signal_bar_ts`, persisted immediately to prevent duplicate entries after restart).

## Exit Logic

| Exit method | Trigger | Action | Priority |
|-------------|---------|--------|----------|
| Hard SL | Server-side 2.2×ATR (from entry price) | Full-close backstop | 1 (highest) |
| BBI death-cross partial | `bbi_a < bbi_b` sustained for 3 confirmed closed bars | Close 70% (once per ticket) | 2 |
| EMA death cross | On closed bar1, `ema_20 < ema_60` | Full close | 3 |
| Chandelier | `price ≤ peak − 2.2×atr0` (tick-level peak) | Full close | 3 |
| Time stop | Holding ≥ 12 hours (bar1 timestamp delta) | Full close | 3 |

Engine-side exit mechanisms (`breakeven` / `profit_drawdown` / `trailing_stop`) are all disabled — exits are fully owned by the strategy hooks (`check_partial_exit` + `check_ema20_exit`); no fixed TP (`get_dynamic_sl_tp` returns TP=0).

## Parameter Table

| Parameter | Value | Notes |
|-----------|-------|-------|
| ADX_MIN | 15.0 | Trend threshold (kept from v5) |
| ATR_PERCENTILE_MIN | 0.3 | Lower bound of ATR percentile gate |
| EMA_PULLBACK_MIN / MAX | −0.3 / +0.5 | Pullback range (×ATR, kept from v5) |
| DNSP_EMA_MIN | 0.02 | EMA slope-spread threshold (kept from v5) |
| DNSP_BBI_MIN | 0.01 | BBI slope-spread threshold (kept from v5) |
| BBI_LEAD_EMA | 0.0 | **v5.1: removed** BBI lead gate (was 0.2) |
| EXIT_PARTIAL_RATIO | 0.7 | Partial-exit ratio on BBI death cross |
| BBI_CROSS_CONFIRM_BARS | 3 | **v5.1:** death-cross persistence confirmation (was 1 bar) |
| CHANDELIER_MULT | 2.2 | **v5.1:** widened (was 2.0), more room for the trend |
| TIME_STOP_HOURS | 12 | Time-stop hours |

## v5.1 Optimization Highlights (grid scan #6/36)

1. **Removed the BBI lead gate** (0.2→0): looser entry, significant lift in trades and win rate.
2. **BBI death-cross persistence** (1→3 bars): cuts false partial exits from short-term jitter.
3. **Widened Chandelier** (2.0→2.2): lets profits run, less likely to be washed out by volatility.
4. Pullback range, ADX gate, and all other parameters unchanged.

## 2026-10-17 Engineering Fixes (parameters and magic unchanged)

The original v5.1 was written against a contract that does not exist in this engine; the scanner import failed and the strategy was silently skipped. This revision fixed three fatal defects:

1. **Aligned interfaces to the real engine contract**: removed `from models.models import Bar`, the custom `on_tick(bar0,bar1)`, `OrderType.CLOSE`, `get_positions()`, `data_provider.get_bar_index()`; switched to the standard `generate_signal()` 6-tuple + `check_partial_exit` / `check_ema20_exit` / `mark_extreme_entry` hooks; `get_dynamic_sl_tp` matched to the engine's actual signature.
2. **Fixed slope distortion**: the old `_update_histories` appended the same bar's value on every tick without dedup, so in live trading one M30 bar was accumulated hundreds of times → slope was always 0 → never entered. Now EMA/BBI slopes and the ATR 30th percentile are computed via `get_indicator_series` (DB-aligned per bar), identical to the backtest definition.
3. **Exit-state persistence**: `_exit_state` (peak/atr0/entry_bar_ts/partial_done/bbi_cross_start_ts) flushed to `data/strategy_state/` (atomic write + 15s throttle + 48h TTL + max 50 tickets); restarts no longer lose the Chandelier peak or death-cross confirmation progress.

## Deployment

### Prerequisites

- DataFactory v15+ (provides the `bbi_a` / `bbi_b` keys)
- DataFactory v13+ (provides the `ema_20` / `ema_60` keys)
- `atr`, `adx` provided by EA F043 or TA-Lib fallback, normally available
- When DB history for a new key has fewer than 2 bars, the slope returns None and the strategy waits in warm-up (fail-safe, no false entries)

### Engine Contract

- `generate_signal()` returns a 6-tuple (`OrderType.BUY, score_long, score_short, factors_long, factors_short, indicator_values`), longs only
- Signals based on bar1 (`candles[-2]`, closed)
- Exits via `check_partial_exit` (BBI death-cross 70% partial) + `check_ema20_exit` (full-close, three conditions)
- Hard SL attached server-side at 2.2×ATR via `get_dynamic_sl_tp`, TP=0
- Fail-loud on missing critical indicators: warn once, never a silent paralysis

### runtime_config.json pool entry

```json
{
  "ema_regime_m30_v5_1": {
    "file": "20261016_ema_regime_m30_v5_1",
    "class": "EmaRegimeM30V51Strategy",
    "timeframe": "M30",
    "magic": 661705,
    "enabled": true
  }
}
```

## Risk Notes

- Only 32 trades over the last 3 years — a small sample; headline metrics (Sharpe 2.86) carry overfitting risk; PnL ex-Top5 remains negative (−$151.97), **profits depend heavily on a few large trend moves**.
- Long-only: zero contribution in one-sided downtrend years; pair with short-side/mean-reversion strategies (e.g. fish_eaten) for diversification.
- The ATR 30th-percentile gate may miss entries at the very start of an extremely quiet trend (combined with the ADX gate, entry conditions are strict).
- The 12h time stop may exit at a low point during weekend liquidity gaps.
- Version discipline: any parameter change must bump `STRATEGY_VERSION` and append a CHANGELOG entry; pure engineering fixes keep v5.1 and the magic unchanged.

<!-- MANUAL-CONTENT-BELOW -->

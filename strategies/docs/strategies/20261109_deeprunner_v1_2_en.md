---
name: deeprunner
magic: 661903
type: trend
display: DeepRunner v1.2 — Trend + Volume Momentum
desc: M30 trend following. EMA20/60 alignment, ADX≥20 and rising, volume surge confirmation; entry at trend establishment, exit on volume fade plus BB contraction with a 3.5xATR wide trailing
desc_en: M30 trend following. EMA20/60 alignment, ADX≥20 and rising, volume surge confirmation; entry at trend establishment, exit on volume fade plus BB contraction with a 3.5xATR wide trailing
display_en: DeepRunner v1.2 — Trend + Volume Momentum
category: Trend
comfort_zone_cn: ADX>=20 and rising; EMA20/60 aligned; volume surge confirmation; 3.5xATR trailing
comfort_zone_en: ADX>=20 and rising; EMA20/60 aligned in trend direction; volume surge at entry; 3.5xATR wide trailing
---

# DeepRunner Trend + Volume Momentum Strategy · v1.2

> **Status: paper forward validation (2026-10-30).** v1.2 (2026-11-09) only
> adds gate self-reporting; no trading-logic change. v1.1 only adds the
> "ADX rising" entry gate and `PARTIAL_TRAIL_ATR=2.5`; all other entry, stop,
> trailing and magic 661903 settings are unchanged. It has not met live-trading criteria.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | deeprunner |
| Version | v1.2 |
| Magic | 661903 |
| Timeframe | M30 |
| Max positions | See runtime_config.json |
| File | `strategies/20261109_deeprunner_v1_2.py` |
| State persistence | `data/strategy_state/deeprunner_exit_state.json` |
| Backtest script | `backtest/deeprunner_combo_bt.py` + `backtest/deeprunner_protection_bt.py` |

## Strategy Positioning

DeepRunner is a **trend-following** strategy transformed from deepreturn (BB extreme + MFI extreme → mean reversion). Core idea: major trend (EMA20/60 alignment + ADX≥20) + volume surge confirmation → enter in trend direction; volume fade + BB width contraction → exit. Essence: "trend + momentum confirmation, trade in direction."

Validation of this transformation:
- deepreturn (reversion) full-sample PnL = **-5224** (reversion ineffective on gold)
- deeprunner (trend-following) full-sample PnL = **+1631** (trend-following effective on gold)

## Entry Logic

1. **Trend determination**: bar1 EMA20 > EMA60 (bullish) or EMA20 < EMA60 (bearish), with ADX ≥ 20.
2. **Trend establishment moment**: bar1 trend direction ≠ bar2 trend direction (previous bar not established or different direction). Only enters when the trend is freshly established. bar2 values read via `get_indicator_series` for EMA20/EMA60/ADX — no look-ahead.
3. **ADX rising (v1.1)**: bar1 ADX must be strictly above bar2 ADX; insufficient ADX history fails closed.
4. **Volume confirmation (surge mode C)**: bar1 volume > average of prior 3 bars' volume × 1.5. A trendless volume move is not trusted.
5. **Per-bar dedup**: same closed bar1 triggers at most one signal (`_last_signal_bar_ts` guard).

## Exit Logic

| Exit method | Trigger condition | Priority |
|-------------|-------------------|----------|
| Hard SL | Server-side 2.0×ATR backstop | 1 (highest) |
| ATR trailing | Chandelier: peak - close > 3.5×ATR (long) / close - trough > 3.5×ATR (short) | 2 |
| Max hold | Position held 96 M30 bars (48h) | 3 |
| Volume + BB exit | VOLR < 0.7 AND BB width contracting (both conditions) | 4 |

The engine protection layer also runs per tick: partial 2.0×ATR / 50%, breakeven 1.0×ATR;
**v1.1 trailing after partial = 2.5×ATR** via the strategy class constant `PARTIAL_TRAIL_ATR`.

Exit philosophy: **wait for momentum exhaustion, don't lock in profit early.** The 3.5×ATR wide trailing lets profits run; volume fade + BB contraction are structural signals of trend momentum decay.

## Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| ADX_MIN | 20.0 | ADX≥20 required to classify as trending market |
| ADX rising gate | enabled | v1.1: ADX(bar1) > ADX(bar2), otherwise reject |
| SURGE_MULT | 1.5 | Volume surge multiplier: vol > prior 3-bar avg × 1.5 |
| SURGE_LOOKBACK | 3 | Number of bars to look back for surge |
| VOLR_LO | 0.7 | Volume fade threshold: VOLR < 0.7 = fading |
| VOL_SMA_PERIOD | 20 | VOLR denominator = SMA20 of volume |
| HARD_SL_ATR | 2.0 | Server-side hard stop multiplier |
| TRAIL_ATR | 3.5 | Chandelier trailing multiplier |
| PARTIAL_TRAIL_ATR | 2.5 | v1.1: trailing multiplier after partial exit |
| MAX_HOLD_BARS | 96 | Max holding period in bars (48h) |

## v1.1 Paper Forward-Validation Evidence

Protection-aligned research backtest (M30 OHLC synthetic-tick approximation, not exact tick replay):

| Setup | Campaigns | Net PnL | PF | 2021–2025 PF | 2026 PF |
|-------|----------:|--------:|---:|-------------:|--------:|
| Current protection, v1 | 1,193 | +321.16 | 1.053 | 0.986 | 1.220 |
| v1.1 (ADX rising + partial trail 2.5) | 1,121 | +840.83 | 1.154 | 1.091 | 1.489 |

Production DB small sample (since 2026-04): v1 19–20 campaigns PF 1.27; v1.1 19 campaigns PF 1.533.
The sample is small and research/production volume sources differ, so this remains paper-only.

## Optimization History

### Round 1: 27-Combination Full Scan

Volume 3 types × Entry 3 types × Exit 3 types = 27 combinations:

| Dimension | Definition A | Definition B | Definition C |
|-----------|-------------|-------------|-------------|
| Volume | VOLR≥1.5 | Rolling 100-bar percentile top 20% | Surge (current > prior 3 avg × 1.5) |
| Entry | Trend confirm immediate | Pullback to EMA20±0.3×ATR | Volume breakout of 20-bar high/low |
| Exit | Vol fade + BB contract (both) | Either condition | Stepped (vol fade halves, both = full exit) |

Best full-sample: C/A/A (surge + confirm entry + both-conditions exit), but full-sample only +26, recent 1Y +234.

### Round 2: Parameter Relaxation Breakthrough

Fixed best framework C/A/A, relaxed trailing/SL/volume thresholds:

| Config | Trades | Win% | PnL | DD | Sharpe | PF | Avg bars |
|--------|--------|------|-----|-----|---------|-----|----------|
| trail=1.5, volr_lo=1.0 | 1295 | 37.4% | +26 | 650 | 0.04 | 1.01 | 6.8 |
| trail=2.5, volr_lo=1.0 | 1248 | 37.8% | +810 | 620 | 1.23 | 1.16 | 7.5 |
| **trail=3.5, volr_lo=0.7** | **1202** | **38.5%** | **+1631** | **615** | **1.79** | **1.21** | **8.6** |

Key finding: trailing 1.5→3.5 was the decisive improvement (PnL +26→+1631, Sharpe 0.04→1.79); volr_lo 1.0→0.7 further improved results. Entry B (pullback) all failed, confirming entry A as optimal.

### Round 3: Four-Window Validation

Reran best config on parquet 5Y/3Y windows + DB live-period data (market_data.db):

| Window | Trades | Win% | Net PnL | DD | Sharpe | PF | Avg bars |
|--------|--------|------|---------|-----|---------|-----|----------|
| parquet full sample | 1202 | 38.5% | +1631 | 615 | 1.79 | 1.21 | 8.6 |
| parquet 5Y | 364 | 43.7% | +981 | 450 | 1.31 | 1.27 | 8.2 |
| parquet 3Y | 215 | 46.5% | +1075 | 251 | 1.50 | 1.39 | 9.0 |
| DB 6 months | 20 | 50.0% | +476 | 115 | 1.32 | 1.96 | 14.6 |

Core conclusions:
- **More recent data → higher win rate / PF** (38.5%→50%, PF 1.21→1.96)
- **Longer average holding period** (8.6→14.6 bars), indicating stronger trend persistence
- **DB and parquet same-period directionally consistent**, data is trustworthy
- Strategy benefits from gold's high-volatility structural regime in recent years

## Three-Strategy Comparison: DeepRunner vs FollowAve vs FishEaten

### Essential Differences

| Dimension | deeprunner (new) | followave v1.9 | fish_eaten v4/v5 |
|-----------|------------------|----------------|-------------------|
| **Essence** | Trend + momentum confirmation, trade in direction | Moving-average trend following | Mean reversion (counter-trend) |
| **Direction determination** | EMA20/60 alignment + ADX≥20 | BBI above/below + ±DI direction + ADX≥20 gate | H4 macro anchor direction, counter-trend on lower TF |
| **Volume role** | **Core entry condition**: volume surge confirms momentum | Not used; ADX indirectly reflects strength | Not used |
| **Entry** | Trend establishment moment + volume present (confirm entry) | Stoch golden/death cross + price above BBI and BB mid | BB touch + Stoch stalling + BBI distance extreme (triple scoring) |
| **Exit** | **Volume fade + BB contraction** (momentum decay = exit) + 3.5×ATR trailing | 2.0×ATR partial TP → breakeven → remaining Trail 1.5×ATR + overbought death cross / break BBI | "Eat fish" exit: Stoch armed + return inside band → half position, then full close |
| **Holding period** | ~9–15 M30 bars (0.5–1 day) | Staged, avg 8–10 M30 bars | H1 timeframe, exit on reversion, shorter |
| **Market preference** | High-volatility unilateral trend (gold in recent years) | Moderate-strength trending market | Range / reversion market |
| **Difference from deeprunner** | — | Entry via price structure, deeprunner via volume confirmation; followave locks profit early, deeprunner waits for momentum exhaustion | Completely opposite direction: fish_eaten counter-trend reversion, deeprunner trend-momentum |

One-line summary: **deeprunner chases "volume", followave chases "price", fish_eaten trades "reversion".**

### Portfolio Complementarity

- deeprunner and followave are both M30 trend-following; correlation is high — a diversification weakness.
- fish_eaten is the true negatively-correlated hedge: its ADX upper-limit gate (v5 uses [15, ADX_MAX]) is offset from deeprunner's ADX≥20 lower-limit gate, entering only in range markets.
- The three complement each other across market regimes: deeprunner/followave capture trending markets, fish_eaten captures ranging markets.

## Deployment Notes

### Prerequisites

- DataFactory v13+ (provides `ema_20`, `ema_60` computed by TA-Lib, not in `_EA_CACHE_KEYS`)
- `bb_width` / `bb_width_direction` computed by DataFactory
- `volume_sma_20` provided by EA F043 (falls back to manual calculation from candles if unavailable)

### Engine Contract

- Successful `generate_signal()` branches return an 8-tuple (first 6 items `OrderType.BUY/SELL, score_long, score_short, factors_long, factors_short, indicator_values`; 7th is a `None` placeholder, 8th reports four structured gates: trend / new trend / rising ADX / volume surge)
- Signal based on bar1 (`candles[-2]`, closed bar); using forming bar0 is prohibited
- Signal exits via `check_ema20_exit`; partial/breakeven/remaining trailing run in the engine protection layer
- Hard stop via `get_dynamic_sl_tp` sets server-side 2.0×ATR
- Exit state persisted to `data/strategy_state/deeprunner_exit_state.json` (atomic write + 15s throttle + 48h TTL)

### runtime_config.json Pool Entry

```json
{
  "deeprunner": {
    "file": "20261109_deeprunner_v1_2",
    "class": "DeepRunnerStrategy",
    "timeframe": "M30",
    "magic": 661903,
    "enabled": true
  }
}
```

### Hot-Reloadable Parameters

The following parameters can be hot-reloaded via `dashboard/runtime_config.json` (prefix `deeprunner_`):

| Config key | Default | Description |
|------------|---------|-------------|
| `deeprunner_adx_min` | 20.0 | ADX trend threshold |
| `deeprunner_surge_mult` | 1.5 | Volume surge multiplier |
| `deeprunner_volr_lo` | 0.7 | Volume fade threshold |
| `deeprunner_trail_atr` | 3.5 | Chandelier trailing multiplier |
| `deeprunner_hard_sl_atr` | 2.0 | Hard stop multiplier |
| `deeprunner_max_hold_bars` | 96 | Max holding period in bars |

## Risk Disclaimers

- Full-sample (20-year) PnL is positive but win rate is only 38.5%; profitability depends on a few large trend episodes.
- Structurally positive in the recent 3–5 years, but historical years still show losses. Use 3Y window for live reference; prepare risk control for 5Y drawdown.
- High correlation with followave; be mindful of position overlap risk when running both in the same pool.
- The 3.5×ATR wide trailing means per-trade drawdown can be significant (average holding 8–15 M30 bars).

## Version History

| Version | Date | Change |
|---------|------|--------|
| v1.2 | 2026-11-09 | Maintenance: successful `generate_signal` branches now return an 8-tuple whose 8th item reports structured gates (trend / new trend / rising ADX / volume surge), so the decision panel no longer shows "not recorded". Trading logic, parameters and magic 661903 are unchanged. |
| v1.1 | 2026-10-30 | Added rising-ADX entry gate (fail-closed) and 2.5xATR trailing after partial exit. |
| v1 | 2026-10-21 | First release: trend + volume confirmation. |

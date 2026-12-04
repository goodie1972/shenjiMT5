---
name: ema_regime_m30_v5_2
magic: 661705
type: trend
display: EMA Regime M30 v5.2 — EMA/BBI Dual-Layer Resonance (Long & Short)
desc: M30 trend following. EMA20/60 and BBI dual-layer resonance with ADX≥15, ATR 30th-percentile gate and EMA20 pullback entry; v5.2 adds an MFI divergence gate and DI-reversal exit, plus BBI-cross 70% partial, 2.2xATR Chandelier and 12h time stop
desc_en: M30 trend following. EMA20/60 and BBI dual-layer resonance with ADX≥15, ATR 30th-percentile gate and EMA20 pullback entry; v5.2 adds an MFI divergence gate and DI-reversal exit, plus BBI-cross 70% partial, 2.2xATR Chandelier and 12h time stop
display_en: EMA Regime M30 v5.2 — EMA/BBI Dual-Layer Resonance (Long & Short)
---

# EMA Regime · M30 · v5.2

> This document describes the currently deployed version `strategies/20261016_ema_regime_m30_v5_2.py`
> (STRATEGY_VERSION=v5.2, magic 661705), the only ema_regime version kept under `strategies/`.
> The v5.1 document describes the older long-only version and does not apply to this file.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | ema_regime_m30_v5_2 |
| Version | v5.2 |
| Magic | 661705 (legacy 661701 / 661703 / 661704) |
| Timeframe | M30 |
| Direction | Long and short (symmetric short branch added 2026-11-01 in v5.1) |
| Max positions | 1 (see runtime_config.json) |
| File | `strategies/20261016_ema_regime_m30_v5_2.py` |
| State persistence | `data/strategy_state/ema_regime_m30_v5_2_exit_state.json` |
| Backtest scripts | `backtest/ema_regime_v5_grid.py`, `backtest/di_mfi_combo_bt.py` |
| Status | Live in the paper pool |

## Strategy Positioning

A moving-average layer (EMA20 > EMA60 with widening slope spread) and an oscillator-energy layer (BBI lines diverging in the same direction) must **both confirm accelerating trend**, supplemented by an ADX trend gate, an ATR 30th-percentile volatility gate and a pullback location filter. Entries only occur near the EMA20 pullback, never chasing. Exits are multi-stage: BBI cross partial, EMA cross full close, DI reversal full close, Chandelier peak trailing and a time stop.

v5.1 is the best combination #6 of a 36-combination grid scan; v5.2 (2026-11-05) adds the MFI divergence gate and DI-reversal exit. Prior research `backtest/di_mfi_combo_bt.py` (20-year M30 full sample) showed DI golden/death crosses **as entry signals** achieve only 24% win rate and PF 0.78–0.85 and cannot be used standalone; as an exit confirmation (DI reversal) and a capital-divergence filter (MFI) they add value.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| ① | ADX gate | `ADX ≥ 15` |
| ② | ATR volatility gate | Current ATR ≥ 30th percentile of the last 200 ATR values (requires ≥50 samples, linear interpolation) |
| ③ | EMA direction | `ema_20 > ema_60` |
| ④ | EMA slope spread | `dnsp_ema = slope(ema_20) − slope(ema_60) ≥ 0.02`, with `(s[-1]−s[-2])/2` |
| ⑤ | Pullback location | `(close − ema_20)/ATR ∈ [−0.3, +0.5]` |
| ⑥ | BBI resonance | `bbi_a > bbi_b` and `dnsp_bbi ≥ 0.01` |
| ⑦ | MFI divergence gate (v5.2) | `mfi_direction` must not be `down` (price rising while capital flows out = bull trap) |
| ⑧ | Per-bar dedup | At most one signal per closed bar1, flushed to disk immediately to prevent duplicate entries after restart |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| ① | ADX gate | `ADX ≥ 15` |
| ② | ATR volatility gate | Same as long |
| ③ | EMA direction | `ema_20 < ema_60` |
| ④ | EMA slope spread | Mirrored `dnsp_ema = slope(ema_60) − slope(ema_20) ≥ 0.02` |
| ⑤ | Pullback location | Mirrored range `[−0.5, +0.3]×ATR` |
| ⑥ | BBI resonance | `bbi_a < bbi_b` and mirrored slope spread `≥ 0.01` |
| ⑦ | MFI divergence gate (v5.2) | `mfi_direction` must not be `up` (price falling while capital flows in = bear trap) |
| ⑧ | Per-bar dedup | Same as long |

All indicators are read through `get_indicator()` / `get_indicator_series()` (DB-aligned per bar, naturally deduplicated); history series serve slope and ATR-percentile calculations. Per-tick in-memory appends of the same bar are prohibited. `generate_signal` returns an 8-tuple whose 8th item reports six numeric gates (adx / atr_pctl / dnsp_ema / dnsp_bbi / pullback / mfi_diverge).

## Exit Logic

| Priority | Method | Trigger | Action |
|---|---|---|---|
| 1 | Server hard stop | `2.2×ATR` from entry, TP=0 | Full-close backstop |
| 2 | BBI cross partial | Long `bbi_a < bbi_b` / short `bbi_a > bbi_b` for 3 consecutive closed bars | Close 70% (once per ticket) |
| 3 | EMA cross | Long `ema_20 < ema_60` / short `ema_20 > ema_60` | Full close |
| 4 | DI reversal (v5.2) | Long `pdi < ndi` / short `ndi < pdi` | Full close; detects trend exhaustion earlier than Chandelier |
| 5 | Chandelier | Long `price ≤ peak − 2.2×atr0` / short `price ≥ peak + 2.2×atr0` (tick-level peak) | Full close |
| 6 | Time stop | Held ≥ 12 hours (bar1 timestamp difference) | Full close |

Engine-side exit mechanisms (`breakeven` / `profit_drawdown` / `trailing_stop`) are all disabled. Exits are fully owned by the strategy's own `check_partial_exit` + `check_ema20_exit` hooks; there is no fixed TP.

## Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| ADX_MIN | 15.0 | Trend gate |
| ATR_PERCENTILE_MIN | 0.3 | Lower ATR-percentile bound (last 200 bars) |
| EMA_PULLBACK_MIN / MAX | −0.3 / +0.5 | Long pullback range (×ATR), mirrored for shorts |
| DNSP_EMA_MIN | 0.02 | EMA slope-spread threshold |
| DNSP_BBI_MIN | 0.01 | BBI slope-spread threshold |
| BBI_LEAD_EMA | 0.0 | BBI lead gate removed in v5.1 (was 0.2) |
| EXIT_PARTIAL_RATIO | 0.7 | BBI-cross partial fraction |
| BBI_CROSS_CONFIRM_BARS | 3 | Consecutive confirmation bars (1→3 in v5.1) |
| CHANDELIER_MULT | 2.2 | Peak give-back multiplier (2.0→2.2 in v5.1), also server hard stop |
| TIME_STOP_HOURS | 12 | Time-stop hours |
| DI_EXIT_ENABLED | True | v5.2 DI-reversal exit switch |
| MFI_DIVERGE_ENABLED | True | v5.2 MFI divergence gate switch |

## Backtest Evidence

v5.1 optimal combination #6/36 (3-year window, from source docstring and prior document):

| Metric | v5 baseline | v5.1 | Change |
|--------|------------:|-----:|-------:|
| Trades | — | 32 | — |
| Win rate | 20.7% | 40.6% | +96% |
| Net PnL | +$49.88 | +$185.77 | +272% |
| Sharpe | 0.89 | 2.86 | +221% |
| PF | — | 1.82 | — |
| Calmar | — | 1.09 | — |
| ex-Top5 PnL | −$218.54 | −$151.97 | +$66 |

All 3-year targets (Sharpe ≥1.0, PF ≥1.5, win rate ≥40%) were met. The v5.2 DI/MFI enhancement derives from a 20-year M30 full-sample study and is a structural increment; **no separate multi-position parallel forward backtest was rerun**, so the deployed version remains under paper observation.

## Deployment & Contract

- `generate_signal()` returns an 8-tuple; signals use closed bar1, while exits may use live prices (Chandelier uses a tick-level peak).
- Exit state `_exit_state` (peak / atr0 / entry_bar_ts / partial_done / bbi_cross_start_ts) uses atomic writes + 15s throttle + 48h TTL + 50-ticket cap; a restart does not lose the Chandelier peak or cross-confirmation progress.
- Fix history: an early v5.1 appended the same bar per tick without dedup, making slopes permanently zero so the strategy never entered; switching to `get_indicator_series` aligned the calculation with backtests.
- Indicator sourcing follows DataFactory v19: EA/DF direct values take priority over TA-Lib fallback, frozen into one authoritative snapshot per closed bar.

## Known Limitations

- ex-Top5 PnL is still negative (−$151.97); profit depends on a few large trend trades.
- Relies on DB history for `bbi_a/bbi_b` and `ema_20/ema_60`; when new keys have fewer than 2 bars the slope series rejects entry (log message indicates warm-up).
- v5.2's MFI direction comes from DataFactory; if EA does not supply the key the divergence gate effectively relaxes (not fail-closed).
- The backtest baseline covers only the v5.1 long-only version; the short branch and v5.2 enhancement lack equivalent forward validation.

## Version History

| Version | Date | Change |
|---------|------|--------|
| v5.2 | 2026-11-05 | Added MFI divergence entry gate and DI-reversal exit (prior study `backtest/di_mfi_combo_bt.py`); parameters and magic unchanged |
| v5.1 | 2026-11-01 | Symmetric short branch: mirrored EMA/BBI, mirrored pullback, BBI golden-cross 70% partial, bidirectional time stop |
| v5.1 | 2026-10-17 | Engineering fixes: interface aligned to real engine contract (6-tuple + three hooks), slopes via `get_indicator_series`, exit-state persistence |
| v5.1 | 2026-10-16 | Grid #6 optimum: removed BBI lead gate, cross confirmation 1→3 bars, Chandelier 2.0→2.2 |
| v5 and earlier | archived 2026-10-17 | v1–v4 moved to `backup/20261017_135529/` |

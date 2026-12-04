---
name: fish_eaten_v5
magic: 661305
type: reversion
display: FishEaten v5.3 — BBI Mean Reversion + H4 Macro Anchor (H1)
desc: H1 mean reversion. Hard gates ADX [15,45], DI spread ≥5, BB touch within 0.25xATR and dual Stoch stalling; 7-point score ≥3 requiring divergence or wick reclaim, H4 macro anchor for direction; armed two-stage exit with 48-bar time stop and MFE lock
desc_en: H1 mean reversion. Hard gates ADX [15,45], DI spread ≥5, BB touch within 0.25xATR and dual Stoch stalling; 7-point score ≥3 requiring divergence or wick reclaim, H4 macro anchor for direction; armed two-stage exit with 48-bar time stop and MFE lock
display_en: FishEaten v5.3 — BBI Mean Reversion + H4 Macro Anchor (H1)
---

# FishEaten v5 · v5.3

> This document describes the currently deployed version `strategies/20261109_fish_eaten_v5_bbi_v5_3.py`
> (STRATEGY_VERSION=v5.3, magic 661305). `20261020_fish_eaten_v5_bbi_en.md` is the historical
> v5/v5.2 document; v5.3 makes no trading-logic change, adding only exit-state persistence and gate self-reporting.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | fish_eaten_v5 |
| Version | v5.3 |
| Magic | 661305 |
| Timeframe | H1 (the only profitable timeframe in multi-position parallel backtests) |
| Max positions | 1 (see runtime_config.json) |
| File | `strategies/20261109_fish_eaten_v5_bbi_v5_3.py` |
| State persistence | `data/strategy_state/fish_eaten_v5_exit_state.json` |
| Backtest script | `backtest/bbi_mr_test_v2.py` |
| Status | Live in the paper pool |

## Strategy Positioning

A **mean-reversion** system built on BBI-distance divergence, Stoch(14,3,3) stalling and Bollinger band touches. It is a different system from fish_eaten v4's RSI/MFI exhaustion scoring and does not share `fish_eaten_entry.py` (scoring is fully inline). The H4 macro anchor constrains the reversal direction so the strategy does not counter-trade a higher-timeframe unilateral trend. Its direction is opposite to deeprunner / followave, making it the ranging-market hedge in the pool.

## Entry Logic

### BUY (Long)
| # | Condition | Detail |
|---|---|---|
| ① | ADX range | `15 ≤ ADX ≤ 45` (trend present but not extreme; avoids no-trend and over-strong trend reversals) |
| ② | DI spread | `|+DI − −DI| ≥ 5`; sufficient directional disagreement and reversible momentum |
| ③ | BB touch | `low ≤ lower band + 0.25×ATR` (ATR-normalized since v5.2; ±5 points fallback when ATR missing) |
| ④ | Stoch stalling | `K ≤ 20 and D ≤ 20`, both Stoch(14,3,3) lines oversold |
| ⑤ | 7-point score | Wick reclaim / Stoch cross-out / 20-bar extreme of `a` / divergence (+2) / shrinking volume / bandwidth contraction, total `≥ 3` |
| ⑥ | Mandatory form | `REQUIRE_FORM=True`: the score must include divergence (+2) or wick reclaim (+1), blocking weak "indicator warm-up" scores |
| ⑦ | H4 macro anchor | Reversal direction must agree with the H4 trend from EMA20 or ±DI; only closed H4 bars (`open+4h ≤ bar1_time`), fewer than 40 bars fails closed |

### SELL (Short)
| # | Condition | Detail |
|---|---|---|
| ① | ADX range | `15 ≤ ADX ≤ 45`, same as long |
| ② | DI spread | `|+DI − −DI| ≥ 5`, same as long |
| ③ | BB touch | `high ≥ upper band − 0.25×ATR` (±5 points fallback when ATR missing) |
| ④ | Stoch stalling | `K ≥ 80 and D ≥ 80`, both lines overbought |
| ⑤ | 7-point score | Mirrored criteria, total `≥ 3` |
| ⑥ | Mandatory form | Same as long; divergence or wick reclaim required |
| ⑦ | H4 macro anchor | Same as long; only closed H4 bars, insufficient data rejects |

Here `a = close − BBI`; divergence means price makes a new low while `a` does not (mirrored for shorts). All entry criteria use the closed bar1 and indicators are read via `get_indicator()`, never recomputed per tick. Since v5.3 `generate_signal` returns an 8-tuple whose 8th item reports five numeric gates (ADX range / ±DI / Stoch stalling / BBI score / H4 anchor).

## Exit Logic

| # | Method | Trigger | Action |
|---|---|---|---|
| ① | Hard stop | `max(3.0×ATR, 15.0)`, server-side | Full close |
| ② | Stoch arming | Long K≥80 and D≥80 / short K≤20 and D≤20 (opposite extreme zone) | Sets the armed flag only |
| ③ | Time stop | Unarmed position held ≥ 48 H1 bars (FIXED48) | Full close |
| ④ | First partial | armed + either line leaves the extreme zone + price returns inside the band | Close 50% |
| ⑤ | "Eat fish" backstop | Remaining position armed + leaves + returns inside the band | Full close |
| ⑥ | MFE lock | After partial, MFE ≥ 1×ATR and 30% give-back from peak | Close remainder |
| ⑦ | Engine partial | 2.0×ATR / 50% (protection layer, per tick) | Close 50% |

**Engine breakeven and trailing are explicitly disabled** (`PROTECTION_BE_TRIGGER_ATR=0.0`, `PROTECTION_TRAIL_ATR=0.0`) to avoid conflicting with the strategy's own eat-fish / MFE lock. `_init_or_adopt` adopts the original exit state (armed / partial_done / MFE) by lot matching when a live F072 partial close changes the ticket number; `_last_exit_detail` records `exit_type` (time_stop / fish_exit / mfe_lock) for the engine's trade context.

## Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| ADX_MIN / ADX_MAX | 15.0 / 45.0 | Trend range, inclusive |
| DI_DIFF_MIN | 5.0 | Lower bound on absolute ±DI difference |
| BB_ENTRY_ATR_MULT | 0.25 | Band-touch tolerance (×ATR, v5.2); `BB_ENTRY_OFFSET=5.0` is the fallback |
| STOCH_OS / STOCH_OB | 20 / 80 | Dual-line stalling thresholds |
| SCORE_MIN | 3 | 7-point score threshold |
| REQUIRE_FORM | True | Divergence or wick reclaim mandatory |
| DIV_LOOKBACK / BBI_A_LOOKBACK | 10 / 20 | Divergence lookback / `a` extreme lookback |
| TIME_STOP_BARS | 48 | H1 bars while unarmed |
| PARTIAL_FRAC | 0.5 | First-exit fraction |
| LOCK_DD_PCT / LOCK_MIN_ATR | 0.3 / 1.0 | MFE give-back 30% / minimum 1×ATR |
| SL_ATR_MULT / SL_MIN | 3.0 / 15.0 | Hard-stop multiplier and floor (points) |
| H4_ANCHOR_EMA_PERIOD / DI_PERIOD / MIN_BARS | 20 / 14 / 40 | H4 anchor parameters and minimum bars |
| PROTECTION_BE_TRIGGER_ATR / TRAIL_ATR | 0.0 / 0.0 | Engine breakeven and trailing explicitly off |

## Backtest Evidence

`backtest/bbi_mr_test_v2.py`, 0.02 lot, $1 cost per trade, multi-position parallel max_pos=5, 2006–2026 full sample:

| Window | Trades | Win% | Net PnL | Drawdown | Avg bars |
|---|---:|---:|---:|---:|---:|
| H1 FIXED48 mp5 full sample | 1,320 | 59.0% | +$1,463 | $967 | 32.8 |
| 3Y | 167 | 65.3% | +$1,279 | — | — |
| 1Y | 47 | 70.2% | +$1,359 | — | — |

v5.2 ATR-normalized band tolerance (fixed 5 points → 0.25×ATR, mainly tightening in low-volatility periods) improved 20Y PF 1.08→1.17 and 3Y 1.15→1.24; the consolidated exit ladder reached 20Y V21 +734 points / PF 1.23 versus baseline +482 / 1.08. M15/M30 parallel runs amplified losses, so only H1 is deployed.

## Deployment & Contract

- `generate_signal()` returns an 8-tuple; signals use bar1. `candles[-1]`, live ticks and self-computed indicators are prohibited (E12).
- Exit hooks: `check_partial_exit`, `check_ema20_exit`, `mark_extreme_entry`. v5.3 removed the `_verify_entry` stub that returned `True` unconditionally (Athlete's default behavior is equivalent).
- **New in v5.3 — state persistence**: `_v5_state` / `_pending_remainder` / `_last_exit_detail` use atomic writes + 15s throttle + 48h TTL + 50-ticket cap, fixing Stoch arming, partial remainder adoption and MFE peak amnesia after a full process restart.
- Indicator sourcing follows DataFactory v19: EA/DF direct values take priority over TA-Lib fallback, frozen into one authoritative snapshot per closed bar.

## Known Limitations

- Mean reversion is inherently counter-trend; in a very strong unilateral move the H4 anchor filters direction but cannot guarantee protection from repeated reversal stops.
- ADX > 45 blocks all trading, missing the first reversion after an extreme trend.
- The H4 anchor fails closed on insufficient data, so signals are sparse during warm-up in a new environment.
- Opposite in direction to deeprunner / followave; watch overlapping positions in the same period.

## Version History

| Version | Date | Change |
|---------|------|--------|
| v5.3 | 2026-11-09 | Maintenance, no trading-logic change: exit-state persistence (S010), removed `_verify_entry` stub (S012), 8-tuple with five numeric gates (W9/S008); magic unchanged |
| v5.2 | 2026-10-31 | ATR-normalized band tolerance, engine BE/trail explicitly disabled, only the engine's 2.0×ATR partial retained |
| v5.1 | 2026-10-20 | First BBI mean-reversion release: H1, Stoch arming, two-stage exit, magic 661305 |

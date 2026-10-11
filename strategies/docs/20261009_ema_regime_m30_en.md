# ema_regime_m30 v1.0 (MT5) — Strategy Document (English)

- Ported: 2026-10-09 | Lineage: MT4 `strategies/20261009_ema_regime_m30_v1.py` **v1** (line-by-line port, logic and parameters unchanged)
- Magic: **661701** (same as MT4 for cross-system reconciliation) | Timeframe: **M30**
- Status: ⚠️ **Archived in-pool, disabled (`enabled=false`)** — the 20-year backtest does not reach the go-live bar; see Limitations
- 5 interface adaptations are listed in the file header. Framework prerequisite: **MT5 v1.1** (`engine/indicators` registers ema_20/60, whitelist extended, `get_indicator_series` implemented against `indicator_snapshots`, new `data/database.get_recent_indicators`)

## Design (no golden/death cross)

EMA20/60 act only as a **state axis**: `sp/nsp = (ema20−ema60)/ATR` (direction + normalised band width), `sf/ss` = K=3 slopes of both lines, `z = (bar1.close−ema20)/ATR` (location). A cross only uses the sign of sp at the zero point, compressing continuous directional information into a discrete event.

## Entries (all on closed bar1; A takes precedence over B)

| Mode | Conditions |
|---|---|
| **A · pullback-continuation** | ① `abs(nsp) ≥ T_TREND` (0 here = off) ② `sf×dir>0` and `ss×dir>0` ③ long: `bar1.low ≤ ema20` and `bar1.close > ema20` and `z ≤ Z_MAX` (short mirrors) |
| **B · squeeze breakout** | ① `abs(nsp) ≥ T_TREND` ② within the last `EXPAND_LOOK` bars (excluding current) `abs(nsp) ≤ T_FLAT` was seen (each bar normalised by **its own ATR**) ③ `abs(bar1.close − bar1.open) > BODY_ATR × ATR` |

## Exits (three layers, strategy-side; SL is broker-side)

| Order | Condition | Note |
|---|---|---|
| ③ | Chandelier | `CHAND × atr0` give-back from peak (atr0 **frozen at entry**) — tick-level, evaluated first |
| ① | Band decay | `abs(nsp) < EXIT_RETAIN × abs(nsp0)` (nsp0 **frozen at entry**) → trend dies |
| ② | Fast-line slope reversal | `sf × dir < 0` for `SLOPE_REV=2` consecutive **closed bars** (de-duplicated per bar1 to match the backtest's per-bar accounting) |

SL = `EMA60 ∓ SL_ATR×ATR`; **TP = 0 (none)** — exits fully delegated. Attribution is written to `_last_exit_detail`.

## Parameters (same as MT4 = F0 no-filter tier of the 20-year data/kline backtest)

| Param | Value | | Param | Value |
|---|---|---|---|---|
| fast / slow | 20 / 60 | | SL_ATR | 0.5 |
| K | 3 | | EXIT_RETAIN | 0.35 |
| T_TREND | 0.0 | | SLOPE_REV | 2 |
| T_FLAT | 0.2 | | CHAND | 2.5 |
| EXPAND_LOOK | 6 | | H4_GATE | False |
| Z_MAX | 0.3 | | BODY_ATR | 0.5 |

## Backtest evidence (same source as MT4: data/kline 2006-2026 / M30 / AB / F0)

| Window | Trades | Net $ | Max DD $ | Sharpe | Sortino | Calmar | Win% | PF |
|---|---|---|---|---|---|---|---|---|
| Full 2007-2026 | 4834 | +2791 | −306 | 0.91 | 1.18 | 0.46 | 37.6 | 1.31 |
| Last 5 years 2021-2026 | 1207 | +1865 | −306 | 1.40 | 1.81 | 1.22 | 40.8 | 1.46 |

Controls: same params on M15 give a full-sample Sharpe of only 0.41; keeping filters (F2) gives M30 Sharpe 0.65 → **M15 is not usable and removing filters is better**. (0.01 lot, $0.30 spread per trade, no compounding.)

## Limitations (must be read together with the version) 🔴

1. **Absolute level is not tradeable**: 20-year Sharpe < 1, Calmar < 0.5, ≈$140/year at 0.01 lot
2. **Profit is concentrated in the last two years**: "5-year Sharpe 1.40" and "recent-two-year dominance" are the same fact stated twice
3. A mode is more regime-dependent (82–87% of its profit from the last two years); merging into AB dilutes this to ~56% via B
4. **Verdict: does not reach the go-live bar** → shipped as an archive with `enabled=false`

## MT5 validation record

- Compile: `py_compile` OK; visible to the scanner directory (not in the exclusion set)
- Indicator engine self-check: `ema_20/ema_60` are in `COMPUTED_KEYS` (`_bind` tuple) and whitelisted in the same release
- ⚠️ **Outstanding**: the T2.6 overlap signal reconciliation against the MT4 version (≥95% direction agreement) has **not** been run — the strategy **must not be enabled** before reconciliation and a FollowAve re-validation
- ⚠️ **Data prerequisite**: `indicator_snapshots` needs 7 M30 bars of ema_20/60 history (≈3.5 h) before any judgement

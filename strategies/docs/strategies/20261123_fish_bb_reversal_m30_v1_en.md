---
name: fish_bb_reversal_m30
magic: 880701
type: Reversal
display: Fish BB False-Break Reversal M30 — Rail Reclaim + Mid-Band DI Confluence
desc: M30 Bollinger false-breakout mean reversion. Enter on the first 1–3 bar reclaim of a broken band with ADX [20,25) and a rolling 100-bar narrow-band filter (no DI at entry); at the middle band require both DIs converging within 3 points to hold; at the opposite rail observe 2 bars and continue only if ADX rises by at least 2 and the middle band aligns. No time stop; 4×ATR0 hard SL plus the full engine protection layer
desc_en: M30 Bollinger false-breakout mean reversion. Enter on the first 1–3 bar reclaim of a broken band with ADX [20,25) and a rolling 100-bar narrow-band filter (no DI at entry); at the middle band require both DIs converging within 3 points to hold; at the opposite rail observe 2 bars and continue only if ADX rises by at least 2 and the middle band aligns. No time stop; 4×ATR0 hard SL plus the full engine protection layer
display_en: Fish BB False-Break Reversal M30 — Rail Reclaim + Mid-Band DI Confluence
category: Mean Reversion
comfort_zone_cn: BB窄带（带宽<过去100根中位）；ADX 20~25；破轨后1~3根内收盘回落
comfort_zone_en: Narrow BB (bandwidth below the 100-bar median); ADX 20–25 edge-trend zone; close back inside within 1–3 bars of the breakout
---

# Fish BB False-Break Reversal · M30 · v1

> Go-live on 2026-11-23, under paper-pool observation. This is a **separate strategy** from the retired `fish_eaten_v5` (magic 661305), not a revision of it; the new magic does not take over any legacy positions.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | fish_bb_reversal_m30 |
| Version / Magic | v1 / **880701** |
| Timeframe / Max positions | M30 / 1 |
| File | `strategies/20261123_fish_bb_reversal_m30_v1.py` |
| Shared logic | `strategies/fish_bb_core.py` (`FishBBCoreMixin`; same core as H1, parameters differ) |
| State persistence | `data/strategy_state/fish_bb_reversal_m30_exit_state.json` (atomic write, 15s throttle, 48h TTL) |
| Indicator source | DataFactory authoritative bar1 snapshot: `bb` / `bb_width` / `adx` / `pdi` / `ndi` / `atr` |
| Backtest scripts | `backtest/fish_bb_reversal_final_v1.py`, `backtest/fish_bb_reversal_atr_stop.py` |
| Rule spec | `research/fish_bb_reversal_M30_strategy.md`; overall study `research/fish_bb_reversal_entry_study.md` |
| Status | Live (paper-pool observation) |

## Strategy Positioning

When price closes beyond the BB upper/lower rail and returns inside **its own reclaim bar's rail** within 1–3 bars, the move is treated as a failed breakout and traded as mean reversion. At the middle band, DI structure filters genuine from false moves; at the opposite rail, rising ADX plus a directional middle band signals a trend restart and the position rides it. M30 uses a **rolling narrow-band** filter (bandwidth below the 100-bar median, look-ahead free); the H1 version uses a bearish-candle filter instead.

**Entry uses only candles + BB + ADX, never DI.** DI is consulted only at the moment the open position reaches the middle band. All rules read closed bar1 from the authoritative snapshot; no forming bar, no ticks, no local TA-Lib.

## Entry Logic (bar1 close confirmed, filled at the next bar's open)

### BUY (Long)

| # | Condition | Note |
|---|---|---|
| ① | Rail break | One of the past 1–3 bars `b` has `close[b] < lower[b]` (close below the BB lower rail) |
| ② | Reclaim | The first bar `i` after `b` (within 3 bars) with `close[i] > lower[i]` — back inside **its own** lower rail; only the first reclaim of a breakout segment counts, and a reclaim bar already claimed cannot be reused |
| ③ | ADX edge | `20 ≤ ADX[i] < 25`; data shows <20 is worse, so lower is not better |
| ④ | Narrow band | `bandwidth[i] < median(bandwidth[i-100..i-1])`; the window excludes the current bar, no look-ahead |
| ⑤ | Fill | Enter long at the close of `i`; no DI condition |

### SELL (Short)

| # | Condition | Note |
|---|---|---|
| ① | Rail break | One of the past 1–3 bars `b` has `close[b] > upper[b]` (close above the BB upper rail) |
| ② | Reclaim | The first bar `i` after `b` (within 3 bars) with `close[i] < upper[i]` — back inside **its own** upper rail |
| ③ | ADX edge | `20 ≤ ADX[i] < 25` |
| ④ | Narrow band | `bandwidth[i] < median(bandwidth[i-100..i-1])` |
| ⑤ | Fill | Enter short at the close of `i`; no DI condition |

## Position Phases and Exit Logic

Phase 1 (entry → middle band): hold, no evaluation.
Phase 2 (touching the middle band): check DI convergence and gap.
Phase 3 (opposite rail): observe 2 bars, then decide whether the trend has restarted.

| # | Exit | Trigger | Action |
|---|---|---|---|
| ① | Hard stop | Long: `bid ≤ entry − 4×ATR0`; short: `ask ≥ entry + 4×ATR0`. ATR0 is frozen at the entry bar; server-side SL only, no TP | Full close (catastrophe protection, not a trading stop) |
| ② | Mid-band DI veto | At the middle-band touch: for shorts `+DI` falling and `−DI` rising over 3 bars (mirrored for longs), **and** `abs(+DI − −DI) ≤ 3`; otherwise exit | Full close (main exit, about 75%) |
| ③ | Observation-window exit | On the 2nd bar after touching the target rail: ADX has not risen by ≥2 versus the touch bar, or the middle band is not aligned with the position (`abs(Δmid)/bandwidth < 0.3%`) | Full close at bar close |
| ④ | Trend-ride exit | While riding: close back through the middle band / ADX falling for 2 consecutive bars / 60 bars in the trend-ride segment | Full close |
| ⑤ | Engine protection layer | Tick by tick: breakeven at 1×ATR0; partial 50% at 2×ATR0; after partial trail 1.5×ATR0, otherwise 2.5×ATR0 | Engine-driven closes |

> There is **no general time stop**. The 60-bar limit in ④ applies only to positions already in the trend-ride segment and mirrors the backtest; it is not counted from entry. Shape exits run on closed bar1, while the hard SL and protection layer run tick by tick; they do not duplicate each other.

## Parameters

| Parameter | Value | Note |
|-----------|-------|------|
| BB | 20, 2.0 | BBANDS on the bar1 series |
| ADX / DI period | 14 | `adx` / `pdi` / `ndi` from bar1 |
| `BREAKOUT_LOOKBACK` | 3 | Breakout bar b ∈ [i−3, i−1] |
| `ADX_MIN` / `ADX_MAX` | 20.0 / 25.0 | [20, 25) edge-trend zone |
| `BAND_LOOKBACK` | 100 | Rolling narrow-band median, no look-ahead |
| `DI_CONV_WIN` / `DI_GAP_MAX` | 3 / 3.0 | DI convergence window and gap cap at the middle band |
| `OBS_WIN` / `AMP` | 2 / 2.0 | Observation bars and ADX expansion threshold at the rail |
| `MID_DIR_PCT` | 0.003 | Middle-band alignment threshold (0.3%) |
| `TREND_MAX_BARS` | 60 | Trend-ride segment cap (not a time stop) |
| `SL_ATR_MULT` | 4.0 | Hard SL, ATR0 frozen at entry, TP=0 |
| Protection constants | BE 1.0 / partial 2.0 (50%) / trail 1.5 & 2.5 | Engine tick layer; **`PROTECTION_TICK=False` is forbidden** |
| Backtest sizing | 2 oz, $1 per fill | A partial exit adds one extra fill cost |

## Backtest and Risk Evidence

DB M30, 2026 data, costs included. 60-trade signal-layer baseline: net +895 / PF 2.30; narrow-band lookback 50/100/200 gives PF 2.69/2.30/1.98, thirds PF 2.72/1.34/22.63, and excluding the largest winner still PF 2.05.

| Configuration | Net | PF | MDD | Worst trade | Thirds PF |
|---|---:|---:|---:|---:|---|
| Signal baseline (no SL / no protection) | +895 | 2.30 | −335 | −176 | 2.71/1.33/22.63 |
| Hard SL 4×ATR0 only | +742 | 1.95 | −246 | −109 | 0.95/1.84/5.59 |
| **Final: 4×ATR0 hard SL + full protection layer** | **+525** | **1.87** | **−212** | **−103** | **1.01/1.30/24.62** |

4×ATR0 is roughly one BB bandwidth: catastrophe protection rather than a trading stop; with the mandated protection layer the first third still has PF ≥1. PF is inflated by several small breakeven-ish losses, so net / MDD / worst trade / thirds PF are the primary criteria. Pre-launch offline verification: M30 entries 60/60 and exits 60/60 matched the backtest script trade by trade.

## Production Differences and Known Limits

1. Backtest fills at the close of bar `i`; production emits the signal after bar1 closes and fills after Athlete validation, so price and slippage differ.
2. Indicator source: full-precision parquet + TA-Lib versus two-decimal EA F043 values / DF fallback; the same-bar ADX can cross the 20 or 25 threshold.
3. MDD is computed on post-close equity and excludes intraday floating drawdown; production has real spread and swaps.
4. Only 60 samples; per the user's 2026-11-23 decision, no extra year of history and no "underperforms buy-and-hold" blocker.
5. The 4× higher-timeframe (H2) filter performed worse on the full chain and is **not enabled**.
6. 2 oz sits at the engine's partial-exit threshold (≥0.02 lots); verify live that the 50% partial really fires, otherwise breakeven plus trailing takes over the remainder (expected behaviour).

## Changelog

| Version | Date | Magic | Notes |
|---|---|---|---|
| v1 | 2026-11-23 | 880701 | First release: rail reclaim + 100-bar narrow band + ADX[20,25) entry; mid-band DI confluence; observation-window trend ride; 4×ATR0 hard SL plus full protection layer; no takeover of legacy fish_eaten_v5 positions |

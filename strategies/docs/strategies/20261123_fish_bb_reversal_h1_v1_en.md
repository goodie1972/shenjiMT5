---
name: fish_bb_reversal_h1
magic: 880702
type: Reversal
display: Fish BB False-Break Reversal H1 — Bearish Reclaim + Mid-Band DI Confluence
desc: H1 Bollinger false-breakout mean reversion. Enter on the first 1–3 bar bearish-candle reclaim of a broken band with ADX [20,25) (no DI at entry); at the middle band require both DIs converging within 3 points to hold; at the opposite rail observe 2 bars and continue only if ADX rises by at least 1 and the middle band aligns. No time stop; 3×ATR0 hard SL plus the full engine protection layer
desc_en: H1 Bollinger false-breakout mean reversion. Enter on the first 1–3 bar bearish-candle reclaim of a broken band with ADX [20,25) (no DI at entry); at the middle band require both DIs converging within 3 points to hold; at the opposite rail observe 2 bars and continue only if ADX rises by at least 1 and the middle band aligns. No time stop; 3×ATR0 hard SL plus the full engine protection layer
display_en: Fish BB False-Break Reversal H1 — Bearish Reclaim + Mid-Band DI Confluence
category: Mean Reversion
comfort_zone_cn: ADX 20~25；回落根阴线实体；破轨后1~3根内收盘回落
comfort_zone_en: ADX 20–25 edge-trend zone; bearish reclaim candle; close back inside within 1–3 bars of the breakout
---

# Fish BB False-Break Reversal · H1 · v1

> Go-live on 2026-11-23, under paper-pool observation. This is a **separate strategy** from the retired `fish_eaten_v5` (magic 661305), not a revision of it; the new magic does not take over any legacy positions.

## Basic Info

| Attribute | Value |
|-----------|-------|
| Strategy name | fish_bb_reversal_h1 |
| Version / Magic | v1 / **880702** |
| Timeframe / Max positions | H1 / 1 |
| File | `strategies/20261123_fish_bb_reversal_h1_v1.py` |
| Shared logic | `strategies/fish_bb_core.py` (`FishBBCoreMixin`; same core as M30, parameters differ) |
| State persistence | `data/strategy_state/fish_bb_reversal_h1_exit_state.json` (atomic write, 15s throttle, 48h TTL) |
| Indicator source | DataFactory authoritative bar1 snapshot: `bb` / `bb_width` / `adx` / `pdi` / `ndi` / `atr` |
| Backtest scripts | `backtest/fish_bb_reversal_final_v1.py`, `backtest/fish_bb_reversal_atr_stop.py` |
| Rule spec | `research/fish_bb_reversal_H1_strategy.md`; overall study `research/fish_bb_reversal_entry_study.md` |
| Status | Live (paper-pool observation) |

## Strategy Positioning

Same source logic as M30: a failed breakout reclaimed within 1–3 bars is traded as mean reversion, DI filters the move at the middle band, and rising ADX plus a directional middle band at the opposite rail turns it into a trend ride. Differences: H1 uses a **bearish reclaim candle** instead of a rolling narrow band; the rail ADX expansion threshold is 1.0 (M30: 2.0); the hard SL is 3×ATR0 (M30: 4×ATR0).

**Long entries also require a bearish reclaim candle** — this is what the backtest function `find_entries_h1_yin()` actually does, and a symmetric bullish-candle variant was never separately validated. The early research note saying "bullish candle for longs" was a mistake; this strategy and the backtest script are authoritative.

**Entry uses only candles + BB + ADX, never DI.** DI is consulted only at the moment the open position reaches the middle band. All rules read closed bar1 from the authoritative snapshot; no forming bar, no ticks, no local TA-Lib.

## Entry Logic (bar1 close confirmed, filled at the next bar's open)

### BUY (Long)

| # | Condition | Note |
|---|---|---|
| ① | Rail break | One of the past 1–3 bars `b` has `close[b] < lower[b]` (close below the BB lower rail) |
| ② | Reclaim | The first bar `i` after `b` (within 3 bars) with `close[i] > lower[i]` — back inside **its own** lower rail; only the first reclaim of a breakout segment counts |
| ③ | Bearish candle | `close[i] < open[i]` on the reclaim bar (**required for longs too**, matching the backtest) |
| ④ | ADX edge | `20 ≤ ADX[i] < 25`; no DI condition at entry |
| ⑤ | Fill | Enter long at the close of `i` |

### SELL (Short)

| # | Condition | Note |
|---|---|---|
| ① | Rail break | One of the past 1–3 bars `b` has `close[b] > upper[b]` (close above the BB upper rail) |
| ② | Reclaim | The first bar `i` after `b` (within 3 bars) with `close[i] < upper[i]` — back inside **its own** upper rail |
| ③ | Bearish candle | `close[i] < open[i]` on the reclaim bar (genuine-reclaim confirmation; stopped-out groups were mostly bullish) |
| ④ | ADX edge | `20 ≤ ADX[i] < 25` |
| ⑤ | Fill | Enter short at the close of `i` |

## Position Phases and Exit Logic

Phase 1 (entry → middle band): hold, no evaluation.
Phase 2 (touching the middle band): check DI convergence and gap.
Phase 3 (opposite rail): observe 2 bars, then decide whether the trend has restarted.

| # | Exit | Trigger | Action |
|---|---|---|---|
| ① | Hard stop | Long: `bid ≤ entry − 3×ATR0`; short: `ask ≥ entry + 3×ATR0`. ATR0 is frozen at the entry bar; server-side SL only, no TP | Full close (catastrophe protection) |
| ② | Mid-band DI veto | At the middle-band touch: for shorts `+DI` falling and `−DI` rising over 3 bars (mirrored for longs), **and** `abs(+DI − −DI) ≤ 3`; otherwise exit | Full close (main exit, about 64%) |
| ③ | Observation-window exit | On the 2nd bar after touching the target rail: ADX has not risen by ≥1 versus the touch bar, or the middle band is not aligned with the position (`abs(Δmid)/bandwidth < 0.3%`) | Full close at bar close |
| ④ | Trend-ride exit | While riding: close back through the middle band / ADX falling for 2 consecutive bars / 60 bars in the trend-ride segment | Full close |
| ⑤ | Engine protection layer | Tick by tick: breakeven at 1×ATR0; partial 50% at 2×ATR0; after partial trail 1.5×ATR0, otherwise 2.5×ATR0 | Engine-driven closes |

> There is **no general time stop**. The 60-bar limit in ④ applies only to positions already in the trend-ride segment and mirrors the backtest. Shape exits run on closed bar1, while the hard SL and protection layer run tick by tick; they do not duplicate each other.

## Parameters

| Parameter | Value | Note |
|-----------|-------|------|
| BB | 20, 2.0 | BBANDS on the bar1 series |
| ADX / DI period | 14 | `adx` / `pdi` / `ndi` from bar1 |
| `BREAKOUT_LOOKBACK` | 3 | Breakout bar b ∈ [i−3, i−1] |
| `ADX_MIN` / `ADX_MAX` | 20.0 / 25.0 | [20, 25) edge-trend zone |
| `ENTRY_MODE` | `yin` | Bearish-candle filter (both directions) |
| `DI_CONV_WIN` / `DI_GAP_MAX` | 3 / 3.0 | DI convergence window and gap cap at the middle band |
| `OBS_WIN` / `AMP` | 2 / 1.0 | Observation bars and ADX expansion threshold at the rail |
| `MID_DIR_PCT` | 0.003 | Middle-band alignment threshold (0.3%) |
| `TREND_MAX_BARS` | 60 | Trend-ride segment cap (not a time stop) |
| `SL_ATR_MULT` | 3.0 | Hard SL, ATR0 frozen at entry, TP=0 |
| Protection constants | BE 1.0 / partial 2.0 (50%) / trail 1.5 & 2.5 | Engine tick layer; **`PROTECTION_TICK=False` is forbidden** |
| Backtest sizing | 2 oz, $1 per fill | A partial exit adds one extra fill cost |

## Backtest and Risk Evidence

DB H1, 2026 data, costs included. 28-trade signal-layer baseline: net +921 / PF 2.11; thirds PF 1.99/1.17/15.63; the largest winner is 23% of gross profit and excluding it still yields PF 1.85; first/second half PF 2.01/1.97. Exit mix: 18 mid-band DI vetoes, 9 rail trend rides, 1 observation-window exit.

| Configuration | Net | PF | MDD | Worst trade | Thirds PF |
|---|---:|---:|---:|---:|---|
| Signal baseline (no SL / no protection) | +921 | 2.11 | −535 | −438 | 1.99/1.17/15.63 |
| Hard SL 3×ATR0 only | +1187 | 3.10 | −255 | −220 | 2.33/2.44/6.78 |
| **Final: 3×ATR0 hard SL + full protection layer** | **+892** | **7.04** | **−143** | **−110** | 444.77/1.73/87.27 |

3×ATR0 sits in the middle of the 2.5–3.5 plateau; the 2.5 peak was deliberately not used to avoid overfitting. With the protection layer, net is close to baseline (+892 vs +921) while MDD shrinks from −535 to −143. **PF 7.04 is heavily inflated by small breakeven-ish losses and must not be read as a standalone performance measure** — use net / MDD / worst trade. Pre-launch offline verification matched 27/27 entries and exits trade by trade.

## Production Differences and Known Limits

1. Backtest fills at the close of bar `i`; production emits the signal after bar1 closes and fills after Athlete validation, so price and slippage differ.
2. Indicator source: full-precision parquet + TA-Lib versus two-decimal EA F043 values / DF fallback; the same-bar ADX can cross the 20 or 25 threshold.
3. MDD is computed on post-close equity and excludes intraday floating drawdown; production has real spread and swaps.
4. Only 28 samples and a weak middle third (PF 1.73 even with risk controls); per the user's 2026-11-23 decision, no extra year of history and no "underperforms buy-and-hold" blocker.
5. The 4× higher-timeframe (H4) filter leaves only 5 samples on the full chain and is **not enabled**.
6. 2 oz sits at the engine's partial-exit threshold (≥0.02 lots); verify live that the 50% partial really fires, otherwise breakeven plus trailing takes over the remainder (expected behaviour).

## Changelog

| Version | Date | Magic | Notes |
|---|---|---|---|
| v1 | 2026-11-23 | 880702 | First release: bearish reclaim + ADX[20,25) entry (both directions require a bearish candle); mid-band DI confluence; observation-window trend ride; 3×ATR0 hard SL plus full protection layer; no takeover of legacy fish_eaten_v5 positions |

---
name: trend_breakout_buy_m30
magic: 661802
type: 趋势
version: v2
display: Trend Breakout BUY M30 — EMA Golden Cross + ADX Rising + CCI Strength Gate (Long Only)
desc: EMA20/60 golden-cross breakout on M30, gated by ADX>=20 rising, a 20-bar new high and CCI(14)>=150. Exits: 12xATR chandelier (hard SL at the same width), death cross needs 3 consecutive M30 bars, 192h time stop. Short side frozen. Equal-weight PF 2.735/2.183/2.134 (3Y/5Y/10Y); enabled=false pending paper shadow.
desc_en: EMA20/60 golden-cross breakout on M30, gated by ADX>=20 rising, a 20-bar new high and CCI(14)>=150. Exits: 12xATR chandelier (hard SL at the same width), death cross needs 3 consecutive M30 bars, 192h time stop. Short side frozen. Equal-weight PF 2.735/2.183/2.134 (3Y/5Y/10Y); enabled=false pending paper shadow.
display_en: Trend Breakout BUY M30 — EMA Golden Cross + ADX Rising + CCI Strength Gate (Long Only)
---

## Status (read this first)

- **Not enabled.** `dashboard/runtime_config.json` keeps `enabled=false`; the strategy places no live or paper orders until the Phase 5 paper shadow clears its pre-registered kill line.
- v1 (`trend_breakout_m30`, magic 661801) was ruled out and disabled on 2026-11-01. v1 never had any strategy document; this pair is the first for the line.
- v2 changes four things versus v1: **CCI>=150 entry gate**, **exit width 2.5xATR -> 12xATR with a 192h time stop**, **death-cross exit needs 3 consecutive M30 bars**, **short side frozen**.
- One admission line does not pass and is stated as measured (10Y positive years 8/11 = 72.7% against a 75% bar). It is structural, not a number that can be fixed by picking a different window.

## Basic information

| Field | Value |
|------|-----|
| Strategy name | `trend_breakout_buy_m30` (BUY in the name: it only produces longs) |
| Version | v2 / magic 661802 (v1 was 661801, disabled) |
| Timeframe | M30 |
| File | `strategies/20261102_trend_breakout_buy_m30_v2.py` |
| State file | `data/strategy_state/trend_breakout_buy_m30_exit_state.json` |
| Concurrency | set by pool `max_positions`; every backtest here used one position at a time |
| Evidence | five serial waves `bt_p3b/p3d/p3e/p3g/p3h`, adjudicated on the equal-weight metric |

## Thesis

Catch the first leg of a trend: EMA20 crosses above EMA60 within the last 3 M30 bars, while ADX is rising, price just made a 20-bar high, and CCI sits in the strong zone. Complements `ema_regime` (pullback-add style).

The Phase 1 event study (ATR-normalised, 10Y n=478) showed the entry **does carry information** and that it improves with horizon: +0.23@24h -> +1.14@2d -> +1.60@8d -> +3.41@14d, same sign in all three windows. It also identified the actual cause of v1's failure: the p90 adverse excursion before a winner turns positive is already **8-10xATR** at a 4-8 day horizon, while v1's stop was 2.5xATR — a week-long trend cannot be held with that stop.

## Entry logic

### Long (trend ignition confirmed)

| # | Condition | Threshold | Note |
|---|------|------|------|
| 1 | EMA golden cross | within last 3 bars | EMA20 crosses above EMA60 (`CROSS_LOOKBACK=3`) |
| 2 | ADX strength | >= 20.0 | `ADX_MIN` |
| 3 | ADX rising | 2 consecutive bars | `ADX_RISING_BARS` |
| 4 | 20-bar new high | bar1.high >= max of prior 19 | `EXTREME_LOOKBACK` |
| 5 | CCI strength gate | CCI(14) >= 150 | `CCI_MIN_LONG`, the new primary gate |

All indicators are read on **bar1** (the last closed M30 candle), never on the live bar. Gate values are same-source with live: MT4 EA `iCCI(14)` versus local TA-Lib disagreed on 3 of 3,159 bars at the 150 level (0.09%, r=0.999).

### Short (frozen, not "to be enabled later")

When a death cross plus a 20-bar low is detected, `generate_signal` returns None and emits a debug line, so "a short appeared and was frozen" stays visible in the logs.

The reason is measurement, not time: negative in four independent eras, and widening the exit only shrinks the loss.

| Short, equal weight | 3Y | 5Y | 10Y | 20Y | Bear era |
|---|---|---|---|---|---|
| v1 scale (2.5xATR) PF | 0.153 | 0.175 | 0.179 | 0.184 | 0.197 |
| v1 scale (2.5xATR) sum $/oz | -1,044.2 | -1,255.6 | -1,769.8 | -2,794.8 | -533.8 |
| CCI gate + 8xATR PF | 0.372 | 0.458 | 0.553 | — | — |
| CCI gate + 8xATR sum $/oz | -1,149.0 | -1,204.3 | -1,358.4 | — | — |

Phase 1 also explained the mechanism: the short rule ("death cross + new N-bar low") is a fade of capitulation spikes inside a long-run bullish regime; its edge is positive only within ~2 days (+0.37@24h) and turns negative by 4 days (-0.56). A usable short branch needs a redesign ("fade rallies inside an H4/D1 downtrend") and belongs to the Phase 5 hypothesis list, not to this file.

## Exit logic

| # | Condition | Trigger | Owner |
|---|------|------|------|
| 1 | Chandelier stop | price <= peak - 12 x ATR0 | strategy (`check_ema20_exit`) |
| 2 | Hard SL on order | entry - 12 x ATR0 (same width, MT4 side) | `get_dynamic_sl_tp` |
| 3 | Death-cross confirmation | EMA20 < EMA60 for **3 consecutive M30 bars** | strategy (`CROSS_GRACE_BARS=3`) |
| 4 | Partial take-profit | +12 x ATR0 closes 25%, then trails at 12 x ATR | engine protection tier |
| 5 | Time stop | holding >= 192 hours | strategy |

Condition 3 counts **bars**, not ticks: several ticks inside one M30 candle count once. An earlier tick-based counter made "grace=N" merely choose which intrabar tick exits, so those readings were isomorphic to tick order and have been voided.

## Engine protection tier declaration

Since 2026-10-28 partial take-profit is mandatory for every strategy, so v2 **declares** the tier instead of inheriting global defaults:

| Class constant | Value | Maps to `ProtectionConfig` |
|---|---|---|
| `PARTIAL_TP_ATR` | 12.0 | partial_tp_atr (same anchor as the exit width) |
| `PARTIAL_TP_FRAC` | 0.25 | partial_frac |
| `PARTIAL_TRAIL_ATR` | 12.0 | partial_trail_atr |
| `PROTECTION_BE_TRIGGER_ATR` | 0.0 | be_trigger_atr (breakeven off) |
| `PROTECTION_TRAIL_ATR` | 0.0 | trail_atr (global trail off) |

Why not leave it blank: the global default (2.0xATR / 50% / trail 1.5xATR) measured PF **0.304** on 10Y longs with a median hold of **8 bars** — the partial line harvests half the position right at trend start and turns a trend strategy into scalping. Why not `PROTECTION_TICK=False`: that switch is an emergency exit, and the standards do not allow it as a routine setting.

## Parameters

| Parameter | Value | Note |
|---|---|---|
| `CHANDELIER_MULT` | 12.0 | peak-retracement width, also the order hard SL |
| `TIME_STOP_HOURS` | 192 | 8 days; never fired in-sample (longest hold 274 bars ~137h), tail insurance |
| `CROSS_GRACE_BARS` | 3 | death-cross confirmations (selection process below) |
| `CCI_MIN_LONG` | 150 | long strength gate; a cross-era constant from 5-fold walk-forward, not a percentile of the current window |
| `ADX_MIN` / `ADX_RISING_BARS` | 20.0 / 2 | inherited from v1 |
| `EXTREME_LOOKBACK` | 20 | inherited from v1 |
| `STATE_MAX_AGE` | 168h | v1 used 72h and erased live positions' state (see Known defects) |
| `STATE_FLUSH_INTERVAL` | 15s | flush throttle |

## Backtest results (1 oz equal weight)

Method: one position = 1 oz; partial legs are oz-weighted inside the position; costs 0.41 $/oz round trip + 0.5 $ flat; positions still open at the end of the sample (eod) are dropped. Legs are never counted as separate trades — a split position writes two rows and the partial leg is a constructed +8-ATR winner, which inflates PF.

Windows: 3Y = 2023-11..2026-10, 5Y = 2021-11.., 10Y = 2016-11..

### v2 configuration (with the declared engine protection tier, same shape as live)

| Window | Positions | PF | Sum $/oz | Mean $/oz | Hit | Positive years | Max DD $/oz | Median hold | Split share |
|---|---|---|---|---|---|---|---|---|---|
| 3Y | 43 | 2.735 | 758.9 | 17.65 | 44.2% | 4/4 | 162.9 | 73 bars | 23.3% |
| 5Y | 82 | 2.183 | 911.2 | 11.11 | 42.7% | 6/6 | 162.9 | 71 bars | 23.2% |
| 10Y | 172 | 2.134 | 1,332.2 | 7.75 | 43.0% | **8/11** | 162.9 | 73 bars | 22.7% |

### Marginal contribution of each change (same position set, PROTECTION=off for attribution)

| Config | 3Y PF / sum | 5Y PF / sum | 10Y PF / sum | Positive years 3Y/5Y/10Y | DD |
|---|---|---|---|---|---|
| v1 scale (2.5xATR / 48h / no gate) | 0.797 / -154.9 | 0.633 / -394.6 | 0.551 / -712.1 | 2/4 . 1/6 . 1/11 | 755.5 |
| 8xATR + CCI gate | 2.132 / 631.4 | 1.800 / 688.6 | 1.757 / 964.7 | 4/4 . 5/6 . 7/11 | 297.8 |
| 12xATR + CCI gate (grace=1) | 2.233 / 655.6 | 2.005 / 843.4 | 1.975 / 1,208.3 | 4/4 . 6/6 . 8/11 | 253.5 |
| 12xATR + grace=3 | 2.645 / 719.5 | 2.153 / 887.8 | 2.107 / 1,301.2 | 4/4 . 6/6 . 8/11 | 162.9 |
| 12xATR + grace=3 + protection (=v2) | 2.735 / 758.9 | 2.183 / 911.2 | 2.134 / 1,332.2 | 4/4 . 6/6 . 8/11 | 162.9 |

The gate does the heavy lifting (3Y PF 1.350 -> 2.132 on an identical position set), width is the second term, grace and the protection tier each add a small step.

### Falsified / rejected candidates (kept on record so nobody re-tries them)

| Candidate | Reading | Why rejected |
|---|---|---|
| No protection declaration (global 2.0xATR/50%) | PF 0.307 / 0.310 / 0.304, median hold 8 bars | turns the trend strategy into scalping; positive years 1/4 . 0/6 . 0/11 |
| 16xATR exit | 3Y 2.242 / 5Y 2.105 / 10Y 2.073 | 3Y positive years drop 4/4 -> 3/4 for +0.009 PF |
| grace=2 | sum -6.9% / -5.8% / -0.2% (negative in all three) | the apparent gain came from tick counting; dead once counted by bar |
| grace=4 | 10Y PF 2.086 (< 2.107 at grace=3) | breaks "the more aggressive cell must be no worse in all three windows" |
| grace=5 / 6 | positions 172 -> 171 -> 169, 5Y positive years drop to 5/6 | different position set; adjacent cells trade wins = overfit signature |
| Delete the death-cross exit (grace=999) | 10Y PF 2.474, sum +84%, positive years 9/11 | median hold 70 -> 239 bars and >72h share 21% -> 73%: a different strategy, not a knob |

### Worst-era column (outside the admission lines, qualitative only)

| Segment | Config | PF | Sum $/oz | Positive years |
|---|---|---|---|---|
| 20Y full history 2006-11..2026-10 | 8xATR + gate | 1.243 | +621.0 | 10/21 |
| same | no gate | 1.014 | +55.1 | 7/21 |
| same | v1 scale | 0.424 | -1,575.9 | 1/21 |
| 2011-16 bear era | 8xATR + gate | 0.703 | -225.8 | 1/5 |
| same | v1 scale | 0.238 | -449.7 | 0/5 |

(Those cells are the 8xATR / grace=1 variant of the same gate, not the final 12xATR / grace=3 config — era controls were only run that far, so state it when quoting.)

Characterisation: **a trend-year capture device, not an all-weather system.** The bear era still loses, just at half of v1's damage.

## Admission lines

| Line | Definition | Result |
|---|---|---|
| G1 | long equal-weight PF > 1.2 per window | pass: 2.735 / 2.183 / 2.134 |
| G2 | delta ex-eod >= 0 versus v1 as-is | pass: +913.8 / +1,305.8 / +2,044.3 $/oz |
| G3 | positive years >= 3/4 (years with n>=5) | 3Y 4/4 pass, 5Y 6/6 pass, **10Y 8/11 = 72.7% fail** (negatives 2016 / 2018 / 2021) |
| G4 | holding scale aligned with the event-study edge horizon | partial: median 73 bars ~36h while the edge keeps growing out to 2-14 days; the cell that actually captures the 8-day horizon is "delete the death-cross exit", i.e. a different identity |

## Known defects and operations

1. **`STATE_MAX_AGE` amnesia (live-only, invisible to backtest, fixed in v2).**
   v1 used 72h, wrote `saved_at` only at entry, and pruned without checking whether the position was still open — while 19-22% of measured positions exceed 72h (longest 274 bars ~137h). Those positions had `peak`/`atr0` erased mid-trade, resetting the chandelier peak and silently disabling the 192h time stop (certain to happen after a restart).
   v2 renews `saved_at` on every exit check (heartbeat) and raises `STATE_MAX_AGE` to 168h (longer than the time-stop span including weekends), so pruning only collects tickets that already exited.
2. **Every new state key must be added to the `_load_state` whitelist.**
   v1 restored only `peak/atr0/entry_bar_ts/saved_at`; any other key vanished on restart, which would reset the grace counter. v2 also restores `cross_n` / `cross_bar_ts`.
3. **Engine entry gates are not modelled.**
   These runs used one position at a time. Live adds losing-streak blocks (3 -> 4h freeze), $30 cumulative-loss freeze, same-direction unrealised-loss block and pool `max_positions`. They reduce trade count; they do not flip the sign of the per-trade expectation.
4. **Constant spread.**
   0.41 $/oz round trip + 0.5 $ flat, no overnight swap, no slippage. Against a 10Y mean of $7.75/oz, a swap increase eats a material share — the real exposure of a low-frequency trend capture device.

## Rollout path

`enabled=false` -> Phase 5 paper shadow -> pre-registered kill: **PF < 0.8 within the first 30 trades stops it** (no judgement call needed) -> only then discuss live. Do not enter the live pool before the shadow, and do not skip the shadow because "the backtest PF looks high".

## Reproduction

```
# wave scripts live in %TEMP%; run serially, never two waves at once (they race on one json)
bt_p3b.py   # CCI gate x 8xATR (with regression control)
bt_p3d.py   # exit width ladder 8/12/16xATR
bt_p3e.py   # engine protection tier takeover (E_default counter-evidence)
bt_p3g.py   # width x grace cross cells after the bar-counting fix
bt_p3h.py   # grace slope probe g4/g5/g6 + protection re-check
bt_eq2.py   # authoritative per-position equal-weight metric
```

## Data and metric caveats

- Long history comes from `data/kline/XAUUSD_M30.parquet` (2006..2026, 237,344 bars, 3-decimal prices). Before 2026-03-25 there is no external price anchor; only internal continuity is verified, so every 2016-2025 reading carries this caveat.
- This strategy uses M30 only, so the H1 ghost-bar contamination and the H4/D1 bucket-origin mismatch do not apply.
- `ohlcv.timestamp` is a UTC+3 server label, 3h ahead of trades/logs wall clock; convert before matching individual fills.

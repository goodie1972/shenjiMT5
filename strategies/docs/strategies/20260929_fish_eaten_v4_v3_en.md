---
name: fish_eaten_v4
magic: 661304
version: v4.2
type: Mean Reversion (Counter-Trend, exhaustion scoring + H4 regime anchor)
display: fish_eaten v4 — M30 H4-Anchor + Partial-Exit Strategy
desc: Exhaustion-scored entry (v4.2: ADX 15-45, threshold 3, mandatory divergence-or-pierce score component) plus H4 regime anchor filter; exit reworked to first-trigger 50% partial close + MFE drawdown profit lock
desc_en: Exhaustion-scored entry (v4.2: ADX 15-45, threshold 3, mandatory divergence-or-pierce score component) plus H4 regime anchor filter; exit reworked to first-trigger 50% partial close + MFE drawdown profit lock
display_en: fish_eaten v4 — M30 H4-Anchor + Partial-Exit Strategy
---

**Timeframe:** M30 (H4 is used only as the regime anchor reference; it never generates signals)
**Code:** `strategies/20260929_fish_eaten_v4_v3.py` (v4.2 entry recalibration)
**Entry module:** `strategies/fish_eaten_entry.py` (pure-function scoring, shared by live and backtest)

> ## Design Motivation
> v3.1 has negative expectancy over full history (-$1486) for two reasons: (1) **Counter-trend by design** — exhaustion scoring is inherently a counter-trend bet, and in the trending 2025/2026 regime it kept catching falling knives (the 9-03 pattern: 26 counter-trend shorts, -$730); (2) **Premature exit arming** — the fish-eating condition is met during the first impulse wave, closing the whole position and capturing only ~29% of the move.
> v4 fixes both: entry gains an **H4 regime anchor** (empirically the only valid discriminator between V-reversals and trending continuation — all M30-level exhaustion features failed testing), and the exit becomes **P0 partial close + MFE drawdown profit lock**.
> v4.2 addresses the P0-B zero-signal issue: **recalibrate the three entry parameters and protect quality with a mandatory score-component gate**, so the "price already moved, ADX not yet caught up" segment becomes tradeable while purely indicator-rebound signals stay out.

## Entry Logic

### Stage 1: Exhaustion scoring (v4.2 recalibration: ADX 15/45 + threshold 3 + mandatory form score)

Gates (all required):
| # | Condition | Rationale |
| --- | --- | --- |
| ① | 15 ≤ ADX ≤ 45 | v4.2: lower bound 22→15 compensates the lagging ADX at trend birth (measured: ADX only 15.5 at the break, 22 arrives 5 M30 bars later); upper bound 60→45 avoids counter-trend reversals inside super-strong trends |
| ② | ∣+DI − -DI∣ > 5 | Clear trend direction |
| ③ | ≥ 12 bars of history | Required for divergence detection |

Direction: `−DI > +DI` → LONG (short exhaustion, fade up); `+DI > −DI` → SHORT.

6 exhaustion signals (each +1; score ≥ SCORE_MIN=3 to advance, and the score must contain a divergence or pierce-and-reclaim component):
① ADX turning down ② DI spread converging ③ bandwidth contracting ④ pierce-and-reclaim (bar1) ⑤ RSI leaving OB/OS zone ⑥ bottom/top divergence (8-bar lookback).

### Mandatory form score (new in v4.2, REQUIRE_FORM)

After the score passes (≥3), the score composition must contain at least one **hard form component**: bottom/top divergence or pierce-and-reclaim. Scores built purely from indicator rebounds (DI converging, RSI/MFI ticking up) are rejected; rejections emit a `形态分不足` info log for zero-signal attribution counts.

- **Why**: dropping the threshold from 4 to 3 doubles the candidate pool (M30 post-gate 31→60); without a quality gate weak signals would slip in;
- **Measured contribution**: about +590 on M30 (6 trades +1819.7 versus the bare relaxation's 7 trades +1229.8), and win rate rises from 73% to 91%;
- **Filtering strength**: under v4.2 rules, 15 of the 54 roots scoring ≥3 (**28%**) are rejected by this condition (example: a 3-point combo of DI converging + RSI up + MFI up with no form component).

### Stage 2: H4 regime anchor (new in v4)

> Semantics: **with the regime, against the intraday move = a genuine fish tail (rideable)**; counter-regime reversal = most likely the wrong side of a V (rejected).

| Item | Setting | Notes |
| --- | --- | --- |
| Anchor | H4 **EMA20** ∪ H4 **±DI** (union) | The reversal direction must align with **either** the EMA20 slope or the ±DI dominance |
| Data | **Closed** H4 bars only (open+4h ≤ bar1 time) | No look-ahead; forming bars are discarded |
| Minimum data | 40 closed H4 bars | Fail-closed: insufficient data rejects entry (matches backtest semantics) |
| Implementation | Pure Python (`_ema_last` / `_wilder_di_last`) | Verified against talib: EMA20 zero error, ±DI direction agreement 100%; removes engine talib dependency |
| Caching | Computed once per H4 bar rollover | Reused within the same H4 bar |

**Why union, not intersection:** intersection is stricter (3-year V-rate 76%) but leaves too few candidates (only 5–11 in 2026's one-sided bull); union (n=113, V-rate 64.6%, +0.58ATR, positive in all three years) balances filtering counter-regime trades against keeping opportunities. In backtest the union alone flipped 2026 from -$934 to +$687.

**Honest cost disclosure:** the best bottom-fishing trades in sharp crashes (9-02 type) are filtered out — during a crash both EMA20 and ±DI point down. This trades away occasional heroic entries to systematically exclude 9-03-style counter-regime bleeding; the full-year net effect is positive.

## Exit Logic (rewritten in v4: P0 partial exit; unchanged in v4.2)

### Exit chain (by priority)
| # | Exit | Trigger | Size | Notes |
| --- | --- | --- | --- | --- |
| ① | **P0 first-trigger partial close** | Fish-eating condition met for the **first** time (armed + either extreme indicator leaving + price confirmation; judged on closed bar1 indicators + latest price) | **50%** | Via engine hook `check_partial_exit`; once per trade (partial_done guard); even 0.01 lots can split (PARTIAL_MIN_LOTS=1, backed by the v5 engine remain=0 fallback) |
| ② | MFE drawdown profit lock (remainder) | MFE ≥ 1.0×ATR (frozen at entry) and price retraces **30%** from peak favorable excursion | all remainder | MFE is tick-level max favorable offset |
| ③ | Fish-eating fallback (remainder) | Same fish-eating exit condition as v3 fires again | all remainder | Safety net if the lock line is never reached |
| ④ | Time stop | Fish-eating incomplete after 48 bars (M30 = 24h) | all | Dead-trade backstop |
| ⑤ | Hard stop | `max(ATR×3.0, 15)` ≈ $36 | all | Wide-stop backstop |

**Lot-size note (precondition for a true half-close):** 0.02 lots = a real half close (0.01 + 0.01); with 0.01 lots, `round(0.01×0.5,2)=0.01` and remain 0, so the v5 engine fallback closes the **whole** position (equivalent to a full exit). The current paper config `paper_trading.lot_size=0.02` satisfies the true-half condition; switching back to live with top-level `lot_size=0.01` degrades the half close into a full close and all backtest amounts must be halved.

### Remainder adoption (live mode only)
After a live F072 partial close, the remainder gets a **new ticket** from the broker (magic unchanged, volume halved). v4 adopts the remainder by matching "volume ≈ original lots×0.5 ± 0.011" and transfers armed/partial_done/MFE state, preventing double partial exits. Paper mode (PaperBridge v2) keeps the ticket, so state is reused directly.

### Exit attribution (since v4.1)
Time stop / fish-eating exit / MFE lock all write `_last_exit_detail` (exit_type=time_stop / fish_exit / mfe_lock); on close the engine persists it to `indicator_snapshot.exit_detail`. Hard stops are recorded engine-side. Instrumentation-only change — no trading behavior is altered.

## Backtest Results

**Script:** `backtest/fish_eaten_v4_test.py`; **reports:** `tmp/fisheaten_v4_backtest.md` (v4), `tmp/fk_report_combo1545.txt` (v4.2)
**Setup:** 0.02 lots, SL=3.0ATR, entry uses the same `score_entry` as live, anchor uses closed H4 bars only

### v4.2 three-timeframe validation (2026-09-29; anchor=ema20_di, exit=p0dd30, each timeframe split at its own midpoint)
| Timeframe | v4.1 baseline | v4.2 candidate | Δ first half / Δ second half | Verdict |
| --- | --- | --- | --- | --- |
| M30 | 5 trades +545.0 / 75% / DD 134.5 | **6 trades +1819.7 / 91% / DD 116.8** | +505.3 / +769.5 | PASS |
| M15 | 12 trades +735.8 | 8 trades −351.2 | −90.8 / −996.2 | FAIL |
| H1 | 1 trade +161.1 | 2 trades +605.8 | +444.7 / 0 | Sample too small (no evidential weight) |

- **Post-09-11 holdout (M30): 2 trades +904.2** (09-18 +284.3, 09-25 14:30 +619.9) — the zero-signal streak is broken and profitable;
- **The 09-25 14:00 root (Beijing 19:00) is exactly a signal under these rules**: all gates pass, 3 points (pierce-and-reclaim + RSI falling + RSI leaving overbought), form condition satisfied, anchor allows → signal bar 14:00, filled on the next bar at 14:30;
- **Effect attribution (M30)**: mandatory form score +590 > 15 lower bound about +620 > the 45 upper bound giving up 269 versus 60;
- **Honest disclosure (FollowAve discipline)**: M15 fails with the same parameters and H1 lacks sample → cross-timeframe direction is not consistent, so by the iron rule this is "M30-only compliant"; this version ships as a **paper observation** run per the user's decision, without reverting the M30 parameters because of M15 and without sizing up on the back of it.

### v4 reference (original v4.1 basis; anchor+P0 vs no-anchor full close)
| Period | v3.1 (no anchor + full close) | v4 (anchor + P0) |
| --- | --- | --- |
| Full sample (2.7y) | 185 trades / 39.5% / **-$1486** | 72 trades / 62.5% / **+$196** |
| 2024 | +$175 | +$181 |
| 2025 | -$726 | -$672 |
| 2026 | **-$934** | **+$687** |

### Highlights
- P0 partial exit consistently wins under **every** anchor (+8~18pct win rate); MFE drawdown 30/40/50% barely differ (not an overfit signature)
- Current v3.1 parameters only work inside their 2026-03~08 calibration window; 2025/2026 are both negative — the full-sample backtest has standalone value
- Shared weakness: the April 2025 crash month (3 long knife-catches, -$550, identical across anchors). No in-sample filter was bolted on (overfit risk); revisit after paper observation
- sma20 anchor rejected (best full-sample +$399 but only 3 trades in 2026 + known failure mechanism)

## Data Sources

### M30 bar1 single values (DataFactory)
`close, rsi, mfi, adx, pdi, ndi, bb, bb_width, atr` + history series (`get_indicator_series`, 12 bars)

### H4 anchor (new in v4, base `_load_h4_data`)
`H4 close series → pure-Python EMA20 / Wilder ±DI(14)`, closed bars only, cache refreshed per H4 rollover

## Risk Control

| Item | Setting | Notes |
| --- | --- | --- |
| Lots | from 0.01, splittable immediately | `PARTIAL_MIN_LOTS=1` (v5 engine remain=0 fallback; 0.01 lots end up as a full close, 0.02 lots give a true half close) |
| Hard stop | `max(ATR×3.0, 15)` | Same as v3.1 |
| Time stop | 48 bars | Same as v3.1 |
| max_positions | 1 | |
| magic | **661304** (legacy 880601/661301/661302/661303 auto-merged in stats) | |

## Rollout & Discipline

1. **Current state:** paper mode (mode=paper, lot=0.02 so the partial chain is exercised); v4.2 shipped via the six-step swap on 2026-09-29 (file `20260929_fish_eaten_v4_v3.py`, magic 661304 unchanged), rollback point = `strategies/backup/20260927_fish_eaten_v4_v2.py`
2. **Observation period:** ≥4 weeks, verifying ① frequency of the new **form score insufficient** rejection log ② H4-anchor rejection rate ③ partial→lock chain behavior ④ remainder adoption correctness on the first live partial close (new-ticket scenario)
3. **Before going live:** calibrate `fish_eaten_v4_test.py` semantics against actual paper fills; **M15 cross-validation did not pass → this strategy stays on M30 only and must not be reused on other timeframes**

## Version Changelog

See in-file `STRATEGY_CHANGELOG`. Current version v4.2 (2026-09-29).
- v4.2: entry recalibration — ADX 22/60 → 15/45, SCORE_MIN 4 → 3, new mandatory form-score condition REQUIRE_FORM (divergence or pierce required); exits untouched; M30 6 trades +1819.7/91%/DD 116.8, M15 FAIL and H1 sample too small (paper observation)
- v4.1: exit attribution completed (time_stop / fish_exit / mfe_lock all write `_last_exit_detail` to the close snapshot); retro-records the PARTIAL_MIN_LOTS 2→1 change
- v4: H4 regime anchor (EMA20∪±DI) + P0 partial exit + MFE drawdown lock + remainder adoption
- v3.1: scoring calibration S4/A60/-/D8 + stop widened to 3.0×ATR
- v3: 6-signal exhaustion scoring entry (replacing v2's six hard gates)
- v2: M30 timeframe, TS=48
- v1: initial release

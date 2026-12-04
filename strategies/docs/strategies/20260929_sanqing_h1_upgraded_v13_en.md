---
name: sanqing_h1_upgraded
magic: 880108
version: v13
type: Trend
display_en: H1 SanQing Upgraded
desc_en: New 6-point scoring + OR gate filter + half-position exit on by default + dynamic profit drawdown TP + same-direction cooldown
desc: New 6-point scoring + OR gate filter + half-position exit on by default + dynamic profit drawdown TP + same-direction cooldown
---

**Timeframe:** H1

## Scoring Factors
| # | Factor | Score | Description |
|---|---|---|---|
| 1 | Uptrend | +2 | EMA9 > EMA21 (golden cross gives +1 instead) |
| 2 | Pullback to EMA9 | +2 | low ≤ EMA9×1.002 and close > EMA9 |
| 3 | Bullish candle | +1 | close > open (directional body, long side only) |
| 4 | SteepMA up | +1 | MA14 slope (5-bar lookback) pointing up |

| # | Factor | Score | Description |
|---|---|---|---|
| 1 | Downtrend | +2 | EMA9 < EMA21 (death cross gives +1 instead) |
| 2 | Pullback to EMA9 | +2 | high ≥ EMA9×0.998 and close < EMA9 |
| 3 | Bearish candle | +1 | close < open (directional body, short side only) |
| 4 | SteepMA down | +1 | MA14 slope (5-bar lookback) pointing down |

**Max 6 points (v13 new scale)**: trend ±2 + touch EMA9 ±2 + directional body ±1 + SteepMA ±1; volume/engulfing are not scored (see gate below)

**Threshold and side selection (v13 fixes v12's tie misdirection)**
- Two-tier threshold (inclusive): ADX > 25 (strong trend) → **≥3 points**; otherwise (ranging) → **≥4 points**
- Both sides passing with **equal scores → no trade** (all three of v12's hard-stop losses in live came from BUY-first tie selection)
- Both sides passing with unequal scores → take the higher side
- Position-gate score-zeroing rule retained (see Risk Control)

## Gate (v13: volume/engulfing moved out of scoring into filters, OR — either branch passes)
| # | Gate | Condition | Description |
|---|---|---|---|
| 1 | Volume gate | volume > 0.8× 20-bar average | excludes extreme dead-volume bars |
| 2 | Engulfing gate | body ≥1.5× median and ≥1.5× prev-max and ≥0.5 of range | original engulfing condition unchanged |

- The two gates are combined with **OR**; measured signal pass rate **66.5%** (meets the ≥60% design target)
- Gate reject → no signal (no cooldown, no entry timestamp recorded)
- TIE signals (both sides equal) are rejected before gate evaluation

## Pullback Entry Validation
| Direction | Condition |
|---|---|
| BUY | Wait for price to pull back to ≤ EMA9×1.002 before entry |
| SELL | Wait for price to rebound to ≥ EMA9×0.998 before entry |

## Exit Logic (ADX Adaptive)
| # | Condition | Ranging (ADX≤25) | Moderate (ADX 25~35) | Strong trend (ADX>35) |
|---|---|---|---|---|
| ① | ADX-adaptive trailing stop | 1.5 ATR drawdown | 2.5 ATR drawdown | 3.5 ATR drawdown |
| ② | ADX-adaptive take profit | 2.5 ATR | 4.0 ATR | 6.0 ATR |
| ③ | Hard stop (fixed) | 1.5 ATR | 1.5 ATR | 1.5 ATR |
| ④ | Profit drawdown + DI protection | 25% pullback from peak; skipped when DI aligned (trend intact) |  |  |
| ⑤ | DI reversal exit | After 5 min from entry: BUY with NDI>PDI / SELL with PDI>NDI |  |  |

## Half-Position Exit (new in v13, option i, on by default)
| Item | Value | Description |
|---|---|---|
| Switch | `PARTIAL_ENABLED=True` | on by default; combined with engine global `partial_exit_enabled` as a two-level switch |
| Trigger | first touch of pdd/pdd_forced condition | condition is word-for-word identical to exit branch ④ (profit>0 → peak>0.5×ATR → held ≥30min → pullback>25%; under trend protection must reach the dynamic forced line) |
| Fraction | 50% (`PARTIAL_FRAC=0.5`) | 0.02 lots closes 0.01; once per trade (partial_done guard) |
| Remainder | continues under the original five-part exit stack | trailing/TP/hard-stop/DI-flip unaffected, can reach better exits |
| pdd cooldown | 3600 seconds | profit-drawdown branch cools down 1 hour after a partial — aligns with the backtest's "re-evaluate pdd on the next H1 bar" granularity; without it the tick-level live condition would still hold on the very next tick, the remainder would close immediately and the half-position would degrade into two consecutive closes |
| Accounting | ticket+p1 / partial_tp or partial_sl | does not touch entry time / position count / signal state; partial closes do not enter the same-direction cooldown |

## Parameter Reference
| Parameter | Value | Description |
|---|---|---|
| Score threshold | ≥4 ranging / ≥3 strong trend | v13 new 6-point scale (v12 was 9-point 5/4); inclusive comparison, equal scores → no trade |
| Volume gate | 0.8× 20-bar avg (OR) | v13 moved out of scoring (+1) into a filter; the old 1.3× condition as a gate would pass only 13.5%, below the 60% target |
| Engulfing gate | 1.5/1.5/0.5 (OR) | original engulfing condition unchanged, moved out of scoring (+2) into a filter |
| Half-position fraction | 50% | new in v13, option i (first pdd/pdd_forced touch closes half, remainder runs on) |
| Trailing stop | 1.5 / 2.5 / 3.5 ×ATR | Ranging (ADX≤25) / Moderate (25~35) / Strong (>35) |
| Take profit | 2.5 / 4.0 / 6.0 ×ATR | Three-tier ADX-adaptive |
| Hard stop | 1.5 ×ATR | v12: 1.2→1.5 (EA-accurate backtest positive in both windows: full +236 / v11 window +106, pf 1.67→1.84 / 2.44→3.01) |
| Same-direction cooldown | 60 minutes | since v12: reject same-direction signal if < 60min since max(last entry, last hook exit); blocks the exit-then-reenter loop |
| Min hold for drawdown TP | 1800 s (30 min) | no profit-drawdown exit before 30 minutes of holding (applies to the half-position as well) |
| Dynamic forced TP | peak ≤10 → 50% pullback; peak >10 → 35% | Only under trend protection (DI aligned and ADX>20) |
| SteepMA bonus | MA14 slope (5-bar lookback) | +1 point when direction agrees |

## Risk Control
- Hard stop: 1.5×ATR (fixed; v12 widened from 1.2 to avoid being swept before trends start)
- Position gate: price_position>0.82 and deviation >2.5×ATR from EMA21 blocks longs; price_position<0.18 and deviation <−2.5×ATR blocks shorts (score zeroed)
- 30-minute min hold for drawdown TP: gives the trend time to develop
- Trend protection + dynamic forced TP: when DI aligned and ADX>20, normal drawdown TP is skipped to let profits run; forced only beyond dynamic threshold (peak ≤10→50%, >10→35%)
- DI flip exit: checked after 5 minutes from entry, requires next-candle confirmation
- Same-direction cooldown: 60 minutes after max(entry, hook exit); order_sl/tp exits fall back to entry time
- Half-position profit locking: the first profit-drawdown touch closes 50% to lock part of the gain, the remainder keeps running under the original exit rules (backtest contribution +2339 across four windows — the largest single gain in v13)
- Exit attribution: all seven exit branches write exit_detail (trail_stop/take_profit/hard_stop/profit_drawdown/profit_drawdown_forced/di_flip) for trades-table attribution
- Max positions: 1 (STRATEGY_POOL config)

## Special Rules
- Threshold: **≥4 ranging / ≥3 strong trend** (v13 new 6-point scale, equal scores → no trade)
- **OR gate**: volume >0.8× average or original engulfing condition (1.5/1.5/0.5), either one passes (66.5% pass rate)
- **Position gate**: within 60 candles, price_position > 0.82 with deviation > 2.5×ATR blocks longs; < 0.18 with deviation < −2.5×ATR blocks shorts
- **v13 (2026-09-29)**: new 6-point entry + OR gate + half-position exit on by default; based on `backtest/sanqing_v13_bt.py` (H1 four-variant + M30 cross-timeframe, regression anchor v11 window 158 trades +1749.2/PF3.01 PASS)
- **v12 (2026-09-27)**: hard stop 1.2→1.5×ATR, new 60-min same-direction cooldown, all seven exit branches now write exit_detail (fixes 95.6% missing exit attribution since v11)
- **v10_optimized (2026-08-08)**: score threshold to 5, ADX threshold to 25, hard stop tightened to 1.2 ATR
- Data source: all indicators read from DataFactory TA-Lib

## Backtest Reference (v13, backtest/sanqing_v13_bt.py)
- **Design**: H1 four variants (C baseline / C+half / A full-close / **V13=A+half**) + M30 cross-timeframe (C / V13); all share the five-part exit stack, 60-min cooldown, 5-position cap and pullback validation — differences attributable to entry only; regression anchor: C baseline must reproduce 158 trades +1749.2/PF3.01 in the v11 window (**PASS**)
- **V13 results (H1, 98.7% EA-series coverage)**: full sample 1214 trades **+7696 / PF2.12**, equity drawdown **2.92%**, Sharpe 10.6 (baseline +5161/PF1.83/drawdown 4.56%, **Δ+2535**); last-30-days 208 trades +758; v11 window 233 trades +1500
- **M30 cross-timeframe**: V13 positive Δ in all four windows (+1113 / +165 / +614 / +43) → full-sample cross-timeframe direction check passed
- **Attribution**: half-position contribution (V13−A) = full-sample +2339, the largest single gain; gate contribution = fewer/better trades, lower drawdown (A's PF1.88/drawdown2.88% best of all); new-scoring contribution (B−C) = full-sample +963
- **Known deviations**: (1) last-30-days H1 cell Δ−51 (the half-position narrowed A's original −273 by 80%; M30 same cell +165); (2) half records stand alone (1214 rows incl. 364 partial rows), win rate not directly comparable with full-close versions; (3) same-bar neighbourhood fills, no slippage — read differences, not absolutes; (4) M30 has no EA series (pure Wilder), cross-timeframe compares direction only
- Reproduction entry: `backtest/sanqing_v13_bt.py` (half-position via base `partial_frac` parameter), dashboard `backtest/sanqing_v13_index.html`

## Optimization Reference Archive (2026-09-29 A/B scheme adjudication, for future optimization)

**Background**: entry scoring redesigned after v12 lost −125.8 in its first two live days (all three hard-stop losses came from the BUY-first tie-break when both sides passed the threshold); compared on six months of H1 data. Basis: 0.01-lot equivalent, identical exit stack / cooldown / position cap — entry rules only; regression anchor = variant C must reproduce +1749.2/PF3.01 in the v11 window (PASS).

### Scheme A (adopted as v13, deployed 2026-09-29)
- **New 6-point scoring**: trend ±2 / touch EMA9 ±2 / directional body ±1 / SteepMA ±1 = max 6; threshold **≥3 when ADX>25, else ≥4 (inclusive)**; both sides passing with equal scores → no trade (142 ties all rejected), unequal → take the higher side; position gate and athlete validation retained.
- **Forward gate (OR, either branch passes)**: volume > 0.8× 20-bar average **or** original engulfing condition (1.5/1.5/0.5). Signal flow 1530 → 1018 pass (**66.5%**, meeting the ≥60% target).
- **Results (full-close basis)**: full sample **857 trades +5357.6 / PF1.88 / WR63.7%** (baseline C: 816 trades +5197.0 / PF1.84, Δ+161); last-30-days 144 trades +571.5 / PF1.57; v11 window 160 trades +1411.0 / PF2.66; **equity drawdown 2.88% vs baseline 4.56% (−37%), Sharpe 8.39 vs 7.79**.
- **Positioning**: best risk profile of all variants (fewer, higher-quality trades, lower drawdown), but underperforms baseline in the last 30 days (−273); edge is front-loaded. With the half-position stacked on, see the Backtest Reference section above.

### Scheme B (not adopted, archived — total-PnL champion, risk profile second; first fallback if the goal shifts to total return)
- **Definition**: same new 6-point scoring as A, **no gate at all** (volume/engulfing unrestricted; scoring alone drives entries/exits).
- **Results**: full sample **1194 trades +6165.8 / PF1.68 / WR60.2%** (highest total PnL of all 6 variants: +808 vs A, +969 vs baseline); last-30-days 193 trades +819.2 / PF1.61; v11 window 215 trades +1943.9 / PF2.62.
- **Why not adopted**: (1) loses to A on every risk metric (PF 1.68<1.88, win rate 60.2%<63.7%, deeper drawdown); (2) **its +969 edge over baseline comes entirely from the first half — last-30-days B−C = −25 (slightly negative)**, strong regime dependence; (3) the extra 337 trades are a weak leg (avg +2.4 per trade, standalone PF 1.35 / WR 53.4%).
- **Gate-semantics conclusion** (B vs A attribution): volume/engulfing gates are **not an edge amplifier but a risk dial** in this strategy — the cut signals are positive in every window (B−A: full +808 / last-30 +248 / v11 window +533); what the gate buys is quality and drawdown reduction.

### Related findings (for future experiments)
- **Reverse gate D (trade only what the forward gate cut) — tested and rejected**: full sample 474 trades +1475.0 / PF1.35 / WR53.4%, weaker than A/C in all four windows.
- **Engulfing signals are the highest-quality subset**: ~61 trades ≈ +1259, average PnL **4.8×** non-engulfing (rare at 6.9% but high quality) — the OR gate happens to keep this subset entirely, which is the main reason A leads on PF/drawdown. Thin sample (61 trades) + post-hoc, treated as a hypothesis only; no parameters changed accordingly.
- **Reproduction entry**: `backtest/sanqing_gate_scan.py` (volume/engulfing gate pass-rate scan, AND/OR grids), `backtest/sanqing_newscheme_bt.py` (six variants A/D/E1/E2/B/C with hard-coded regression anchor); matrix in the "变体对照" tab of `backtest/sanqing_new_index.html`.
- **Basis statement**: v13 = Scheme A + half-position exit option i (on by default), deployed 2026-09-29; B not deployed.

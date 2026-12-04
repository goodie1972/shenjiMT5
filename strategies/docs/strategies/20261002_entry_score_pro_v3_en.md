---
name: entry_score_pro_v3
magic: 661501
version: v3
type: scoring
display: Entry Score PRO v3 — 5-Factor Weighted Scoring (B-Opt+Full Exit)
display_en: Entry Score PRO v3 — 5-Factor Weighted Scoring (B-Opt+Full Exit)
desc: M30 5-factor weighted scoring v3: B-sweep optimal params (score>=80, SL=0.8ATR, full exit with breakeven+profit-drawdown+layered trail), M30 PF 1.35/WR 68%
desc_en: M30 5-factor weighted scoring v3: B-sweep optimal params (score>=80, SL=0.8ATR, full exit with breakeven+profit-drawdown+layered trail), M30 PF 1.35/WR 68%
---

**Timeframe:** M30 (M15 same-logic replication structurally infeasible, strategy is M30-native)

## Scoring Factors (unchanged from v2)
| # | Factor | Weight | Description |
|---|---|---|---|
| 1 | Structure | 30% | bar1 close > EMA50 +25, ADX>25 & +DI>-DI +25 |
| 2 | Proximity | 25% | Standard fractal (K=2 confirmed, single-side): dist to nearest swing low <1ATR → 80, <2ATR → 65, none → 50 |
| 3 | Momentum | 15% | bar1 body/range ratio, bullish body = higher score |
| 4 | Volatility | 10% | ATR/ATR_30 in 0.8~1.3 → 70 (healthy, direction-neutral) |
| 5 | Trend | 20% | bar1 close > MA14 +30, RSI>50 +20 |
**Composite Score:** Weighted average (0-100), **ENTRY >=80** (B1: v2's 75→80, sweep full PF 1.09→1.29), PRIME >=80 (=ENTRY, two tiers only).
## Entry Verification (unchanged from v2)
| # | Mode | Description |
|---|---|---|
| 1 | band (default) | Aligned with scoring direction: BUY tick in [lower×1.005, mid×1.001]; SELL tick in [mid×0.999, upper×0.995] |
| 2 | strict (v1 original) | For backtest A/B comparison, not used in production |
| 3 | bb missing | Pass with one-time WARNING |
## Exit Logic (B3 full mode — core change)
| # | Condition | Description |
|---|---|---|
| 1 | Breakeven | peak>=0.3ATR & 0<=cur<=0.05ATR → exit (prevent small-profit rollback to SL) |
| 2 | Profit drawdown | cur>0 & peak>0.5ATR, cur/peak < (1-dd) → exit; dd=0.35(peak>$10 tight) / 0.40(peak<=$10) |
| 3 | Layered trail | peak>1.0ATR → trail tightens to 0.8ATR (fixes N1: trail actually locks profit); peak<=1.0ATR → base trail 1.5ATR |
| 4 | Hard stop | ±0.8ATR (B4: v2's 0.55→0.8, 84% single-bar range>=0.55A was noise-level) |
| 5 | Order SL | ±0.8ATR (server-side, redundant backup of #4) |
| 6 | Order TP | 3×SL (fixed R:R=3:1) |
**Exit order:** Breakeven → Profit drawdown → Layered trail → Hard stop → Order SL → Order TP
**v2 trail math fix (N1):** v2 trail triggered at peak-1.5A, required peak>0.95A to beat SL → trail always near-breakeven. v3 layered trail: peak>1.0A → trail tightens to 0.8A → actually locks profit.
**Exit structure comparison (M30 full sample path mode):**
| Version | hard_stop | profit_drawdown | trail_stop | breakeven | tp |
|---|---|---|---|---|---|
| v2 (baseline) | 49% | 0% | 11% | 0% | 13% |
| v3 (optimized) | 26% | 53% | 5% | 10% | 5% |
## Risk Control
- Direction advantage: signal only when score strictly higher than opposite direction
- Initial hard stop: ±0.8×ATR (B4: 0.55→0.8)
- Breakeven: peak>=0.3ATR rollback to 0~0.05ATR
- Profit drawdown: peak>0.5ATR rollback 35-40%
- Layered trail: peak>1.0ATR trail tightens to 0.8ATR
- Initial TP: 3×SL (fixed R:R=3:1)
- Max positions: 1 (STRATEGY_POOL config)
- Signal confirmation: all decisions use closed bar1 only (no repaint)
## Parameters
| Param | Value | Description |
|---|---|---|
| w_structure / w_proximity / w_momentum / w_volatility / w_trend | 30 / 25 / 15 / 10 / 20 | Factor weights (%) |
| score_entry / score_threshold | **80** | ENTRY threshold (B1: v2's 75→80) |
| score_prime | 80 | PRIME tier (=ENTRY, two tiers only) |
| verify_mode | band | Verification mode (unchanged) |
| verify_tol_mid / verify_tol_band | 0.001 / 0.005 | Mid/band tolerance |
| SWING_K / SWING_LOOKBACK | 2 / 60 | Fractal confirmation / scan window |
| sl_atr | **0.8** | Initial SL = ±0.8×ATR (B4: v2's 0.55→0.8) |
| trail_atr | 1.5 | Base trail (peak<=1.0ATR) |
| tp_mult | 3.0 | Initial TP = 3×SL |
| be_min_peak_atr | 0.3 | Breakeven min peak (ATR multiple) |
| be_max_cur_atr | 0.05 | Breakeven max current profit (ATR multiple) |
| pdd_pct / pdd_tight_pct | 0.40 / 0.35 | Drawdown ratio (standard / peak>$10 tight) |
| pdd_min_peak_atr | 0.5 | Profit drawdown min peak (ATR multiple) |
| pdd_tight_peak | 10.0 | Drawdown tighten threshold ($ price) |
| full_trail_atr | 0.8 | Tightened trail when peak>1.0ATR |
| full_trail_peak_atr | 1.0 | Trail tighten activation threshold |
## Backtest Gate Results (B-sweep, 2026-10-02)
| Metric | v2 baseline | v3 optimal | Change |
|---|---|---|---|
| M30 full path PF | 1.09 | **1.35** | +24% |
| M30 last3m path PF | 0.78 | **1.20** | +54% (loss→profit) |
| M30 WR | 28.8% | **68.1%** | +39pp |
| M15 full path PF | 0.78 | 0.76 | FAIL (all params≤0.80) |
| M15 last3m path PF | 0.78 | 0.76 | FAIL |
**4-gate: FAIL** (M30 dual-window PASS ✅ / M15 dual-window FAIL ❌)
**M30-only gate: PASS** → paper trading deployment (M30 single tf)
## Special Notes
- Origin: TradingView No-Repaint Entry Score Multi-Factor Confluence [LunqFX] (v1); v2 fixed repaint; v3 B-sweep optimal params + full exit system
- v3 changes (2026-10-02, B-tier): score_entry 75→80; sl_atr 0.55→0.8; check_ema20_exit implements full exit (breakeven+profit-drawdown+layered trail), fixes v2 trail math defect N1
- SL=±0.8ATR, TP=3×SL (fixed R:R=3:1)
- Data source: all indicators from DataFactory TA-Lib (bar1 basis)
- Naming: entry_score_pro_v3 registered separately from v2, magic 661501 (legacy rule)
- M15 same-logic replication structurally infeasible (all params PF≤0.80), strategy is M30-native

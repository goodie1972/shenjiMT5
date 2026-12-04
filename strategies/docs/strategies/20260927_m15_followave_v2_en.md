---
name: m15_followave
magic: 661401
type: Trend-Following
version: v1.6
display_en: M15 FollowAve — Stoch+BBI+BB Trend Following (with Trailing + Partial TP)
desc_en: M15 trend following, ±DI gate + Stoch golden/death cross + BBI + BB mid-band + overbought death-cross profit-taking + 4.0×ATR trailing + partial take-profit (v1.6 exit attribution)
desc: M15 trend following, ±DI gate + Stoch golden/death cross + BBI + BB mid-band + overbought death-cross profit-taking + 4.0×ATR trailing + partial take-profit (v1.6 exit attribution)
---

**Timeframe:** M15
**Current version:** v1.6 (2026-09-27, exit-attribution fix — trading behavior identical to v1.5; both live and paper modes)

## Entry Logic
### Gate (Pre-conditions)
| # | Condition | Description |
| --- | --- | --- |
| ① | \|+DI − -DI\| > 2 | Clear trend direction (v1.4: 5→2, loosened an over-tight magnitude gate; direction logic unchanged) |
| ② | +DI > −DI = long, −DI > +DI = short | Trend direction |
### Three filters (Long: +DI > −DI)
| Layer | Condition | Description |
| --- | --- | --- |
| 1 | close > BBI | Price above the MA cluster |
| 2 | Stoch K > D (golden cross) and K < 80 | Upward momentum, not overbought (v1.3: 70→80, restored to the v1.0 original) |
| 3 | close ≥ BB mid-band | Price above the Bollinger mid-band |
### Three filters (Short: −DI > +DI)
| Layer | Condition | Description |
| --- | --- | --- |
| 1 | close < BBI | Price below the MA cluster |
| 2 | Stoch K < D (death cross) and K > 20 | Downward momentum, not oversold |
| 3 | close ≤ BB mid-band | Price below the Bollinger mid-band |
## Exit Logic
### ⓪ Partial take-profit (new in v1.5, checked before any full-position exit)
- The engine calls the strategy hook `check_partial_exit` before each exit round; on trigger it closes **50%** first, the remainder stays managed by the rules below.
- Trigger: closed bar1 close reaches **entry price ± 3.0×ATR** (ATR frozen at entry, `partial_atr`).
- Once per trade (`partial_done` idempotent guard); **lots < 0.01 skip splitting** (`PARTIAL_TP_MIN_LOTS=1`, 0.01 lots allowed; engine-side `remain<0.01 → full close` backstop).
- Requires: engine v3 partial-exit hook + PaperBridge v2 paper partial close; global switch `partial_exit_enabled` (default True, emergency brake).
### ① Overbought death-cross profit-taking (active TP, highest priority)
| Direction | Condition | Description |
| --- | --- | --- |
| Long | Touched BB upper band (high≥bb_top−3) + Stoch K>80 death cross | Take profit on momentum decay after overbought |
| Short | Touched BB lower band (low≤bb_bot+3) + Stoch K<20 golden cross | Take profit on momentum recovery after oversold |
### ② Trend-reversal profit-taking
| Direction | Condition | Description |
| --- | --- | --- |
| Long | close < BBI + bbi_dir=down, 3 consecutive bars | Trend reversed (bar-level confirmation, v1.1) |
| Short | close > BBI + bbi_dir=up, 3 consecutive bars | Trend reversed (bar-level confirmation, v1.1) |
### ③ BB hard stop
| Direction | Condition | Description |
| --- | --- | --- |
| Long | close < BB lower band | Stop-loss floor |
| Short | close > BB upper band | Stop-loss floor |
### ④ Trailing Stop
| Direction | Condition | Description |
| --- | --- | --- |
| Long | close < peak − 4.0×ATR | Lock profit from the highest point (M15 backtest optimization; v1.3 switched to completed-bar extremes) |
| Short | close > peak + 4.0×ATR | Lock profit from the lowest point (same) |
### ⑤ Exit attribution (v1.6, observation-only)
- All eight full-position exit branches (①–④ × long/short) write `exit_detail` on trigger: `exit_type` (`stoch_cross_tp` / `trend_reversal` / `bb_hard_stop` / `trail_stop`) + `side` + key values + `partial` flag; the engine persists it to `trades.exit_detail`.
- `mark_extreme_entry` clears the attribution at entry so a previous trade's value can never attach to a non-strategy exit (e.g. order SL).
- **Zero change to trading behavior** — observation data only.
## Backtest Results
### v1.4 partial-TP comparison (entry locked at v1.4; partial TP layered on exit; one blended PnL per trade)
| Timeframe | Before | After partial TP | Top5 concentration |
| --- | --- | --- | --- |
| M15 | +$1943 | +$1885 (−3%) | 61% → 51% |
| M30 | +$1288 | +$1405 (+9%) | 93% → 75% |
- Conclusion: near-zero cost, materially lower profit concentration (ex-Top5: M15 +$768→+$921, M30 +$90→+$354; combined PnL +$59).
- Rejected candidates: tightened trailing on remainder / breakeven stop / 1.0×ATR full close / 1.5×ATR close 50%.
## Parameters
| Parameter | Value | Description |
| --- | --- | --- |
| TIMEFRAME | M15 | Main timeframe |
| DI_GATE | 2 | ±DI spread gate (v1.4: 5→2) |
| EXIT_CONFIRM_BARS | 3 | Trend-reversal exit confirmation bars |
| TRAIL_ATR | 4.0 | 4.0×ATR trailing stop (M15 backtest optimization) |
| PARTIAL_TP_ATR | 3.0 | Partial TP at entry ±3.0×ATR (frozen ATR) (v1.5) |
| PARTIAL_TP_FRAC | 0.50 | Partial TP close fraction (v1.5) |
| PARTIAL_TP_MIN_LOTS | 1 | Split only if ≥1×0.01 lots (0.01 allowed; engine remain=0 backstop) (corrected after v1.5) |
| STOCH_K_OVERBOUGHT / OVERSOLD | 80 / 20 | Stoch K entry OB/OS thresholds (v1.3 restored 80/20) |
| STOCH_EXIT_OVERBOUGHT / OVERSOLD | 80 / 20 | Stoch K exit OB/OS thresholds |
| BB_EXTREME_TOLERANCE | 3 | Points near BB band counted as "touched" |
| FIXED_LOTS | 0.01 | Fixed lots |
| MAX_SLIPPAGE | 30 | Max slippage |
## Data Sources
- All indicators from DataFactory TA-Lib (confirmation indicators read closed bar1 only — no repaint)
- Indicators: `close`, `bbi`, `stoch_5_3_3`, `bb`, `bb_mid_direction`, `pdi`, `ndi`, `atr`
## Risk Control
- Fixed 0.01 lots (partial TP needs ≥0.01 lots — 0.01 itself is allowed; engine `remain<0.01 → full close` backstop makes it equivalent to a full close in practice)
- 3.0×ATR wide stop backstop (trailing stop and BB hard stop are the primary exits)
## Version Changelog
See in-file `STRATEGY_CHANGELOG` (M15/M30 share one evolution chain; parameters calibrated per timeframe):
- v1.6 (2026-09-27): exit-attribution fix — eight branches write `exit_detail` (exit_type+side+values+partial), cleared at entry to avoid stale values; zero trading-behavior change
- v1.5 (2026-09-10): partial TP — bar1 close at entry ±3.0×ATR (frozen ATR) closes 50%, remainder managed by original rules
- v1.4: DI_GATE 5→2 (entry-quality experiment; v1.3's ADX floor + tighter trailing candidates were falsified by 4-window backtests and rolled back)
- v1.3: trailing uses completed-bar extremes (repaint removed)
- v1.2: trailing stop 3.0×ATR (M30), overbought death-cross TP added, exit priority adjusted
- v1.1: bar-level exit confirmation, BBI slope enabled, symmetric 70/30 thresholds

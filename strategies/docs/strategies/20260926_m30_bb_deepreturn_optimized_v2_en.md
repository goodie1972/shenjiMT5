---
name: m30_bb_deepreturn_optimized
magic: 661102
version: v4_hold_timeout
type: Counter-Trend
display_en: M30 BB Deep Return — Bollinger Deep Reversion
desc_en: M30 Bollinger deep reversion, score-based BB+MFI entry, three-branch exits + 48h timeout floor for non-extreme positions
desc: M30 Bollinger deep reversion, score-based BB+MFI entry, three-branch exits + 48h timeout floor for non-extreme positions
---

**Timeframe:** M30

## Entry Logic
### Long Entry (Oversold)
| # | Condition | Description |
|---|---|---|
| 1 | close ≤ BB lower band | BB touch +1 |
| 2 | MFI ≤ 30 | MFI extreme +1 |
| 3 | BB lower touch and MFI ≤ 30 at the same time | Oversold resonance +1 |
| 4 | Trend indicator is UP (close vs close 14 bars ago) | Trend alignment +1 |
| 5 | MFI direction is up while touching the lower band | Turn confirmation +1 |
| 6 | ATR/close > 0.25% | Volatility bonus +1 |
### Short Entry (Overbought)
| # | Condition | Description |
|---|---|---|
| 1 | close ≥ BB upper band | BB touch +1 |
| 2 | MFI ≥ 70 | MFI extreme +1 |
| 3 | BB upper touch and MFI ≥ 70 at the same time | Overbought resonance +1 |
| 4 | Trend indicator is DOWN (close vs close 14 bars ago) | Trend alignment +1 |
| 5 | MFI direction is down while touching the upper band | Turn confirmation +1 |
| 6 | ATR/close > 0.25% | Volatility bonus +1 |
## Exit Logic
| # | Condition | Description |
|---|---|---|
| ① | Breakeven Exit | After reaching ≥0.3×ATR profit, price returns near cost |
| ② | Extreme position · weak rebound branch | 0.5×bandwidth rebound TP / MFI returns past oversold(bought) line TP / profit pullback TP 50% (tightened to 35% when peak >$10) |
| ③ | Extreme position · momentum branch | Opposite BB band TP / MFI reversal 15% TP / ATR trailing 1.5× TP |
| ④ | Non-extreme position · timeout close | Positions held longer than 48 hours are force-closed (hold_timeout) |
| ⑤ | Hard stop | Exit when loss exceeds 2.0×ATR(20), covering all positions |
## Risk Control
- Dynamic Threshold Gate: In trending markets (ADX>25), 2 points with-trend / 4 points counter-trend; in ranging markets (ADX≤25), 3 points for both directions
- BB Expansion With-Trend Block: When bandwidth ratio >1.05 with the bands opening upward, shorts are blocked if price is above the middle band and MFI is not declining (mirror rule blocks longs)
- Profit Close Cooling: No new position in the same direction within 900s after a profit exit; qualifying signals during the cooldown are zeroed out
- Breakeven Delay: Breakeven exit is not activated within 3600s after entry; the hard stop covers it
- Non-extreme Timeout Floor: Non-extreme positions held longer than 48 hours are force-closed (exit_type=hold_timeout); the timer starts when the exit-tracking state is created and resets on engine restart
- Hard Stop: Exit when the loss exceeds 2.0×ATR(20), covering all positions
- Max Positions: 5 (STRATEGY_POOL config)
## Parameter Reference
| Parameter | Value | Description |
|---|---|---|
| mfi_oversold / mfi_overbought | 30 / 70 | MFI oversold/overbought thresholds |
| bb_period / bb_std | 20 / 2.0 | Bollinger Bands period and standard deviation multiplier |
| adx_trend_threshold | 25 | ADX trend/ranging boundary (trending: 2 with-trend / 4 counter-trend; ranging: 3) |
| atr_volatility_threshold | 0.0025 | ATR volatility scoring threshold (ATR/close > 0.25%) |
| p_trailing_atr_bull / p_trailing_atr_bear | 1.5 / 1.0 | ATR trailing TP multipliers for BB with-trend / counter-trend branches |
| p_hard_atr | 2.0 | Hard stop ATR multiplier |
| profit_drawdown_pct | 0.50 | Profit pullback TP ratio for BB counter-trend branch (tightened to 35% when peak >$10) |
| mfi_reversal_pct | 15.0 | MFI reversal TP threshold for BB with-trend branch (%) |
| bounce_bb_width | 0.5 | Rebound target for BB counter-trend branch = 0.5 × current bandwidth |
| _exit_cooldown_seconds | 900 | Cooldown in the same direction after a profit close (seconds) |
| breakeven_delay_seconds | 3600 | Delayed activation of breakeven exit (seconds) |
| hold_timeout_seconds | 172800 | Timeout force-close for non-extreme positions (seconds, 48 hours, new in v4) |
## Data Source
- Dependencies: `close`, `mfi`, `bb`, `atr_20`, `adx`, `pdi`, `ndi`, `trend`, `mfi_direction`, `bb_width_ratio`, `bb_width_direction`

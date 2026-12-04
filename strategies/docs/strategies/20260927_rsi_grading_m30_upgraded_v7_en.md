---
name: rsi_grading_m30_upgraded
magic: 660904
version: v7
type: Scoring
display_en: M30 RSI Grading — RSI Scoring Grading Strategy
desc_en: M30 RSI scoring system with multi-timeframe RSI composite scoring and tiered entry
desc: M30 RSI scoring system with multi-timeframe RSI composite scoring and tiered entry
---

**Timeframe:** M30

## Entry Logic

### Long Entry

| # | Factor | Score | Description |
|:------:|:------------------|:------:|:----------------------|
| 1 | MA14 rising | +1 | Close > SMA14 |
| 2 | Price ≤ BB lower band | +1 | Intra-bar touch on current bar (tick-price based) |
| 3 | RSI14 < 20 | +2 | Extreme oversold |
| 3' | RSI14 20~35 | +1 | Oversold zone |
| 4 | RSI direction reversal up | +1 | RSI5 > RSI10 and RSI > RSI5 (fast-period up-cross confirmation) |
| 5 | ADX trend bonus | +1 | ADX>25 and MA14 rising (TREND-BOOST) |
| 6 | Total score ≥ 2 | — | Long entry (subject to gate/interception) |

### Short Entry

| # | Factor | Score | Description |
|:------:|:------------------|:------:|:----------------------|
| 1 | MA14 falling | +1 | Close < SMA14 |
| 2 | Price ≥ BB upper band | +1 | Intra-bar touch on current bar (tick-price based) |
| 3 | RSI14 > 80 | +2 | Extreme overbought |
| 3' | RSI14 65~80 | +1 | Overbought zone |
| 4 | RSI direction reversal down | +1 | RSI5 < RSI10 and RSI < RSI5 (fast-period down-cross confirmation) |
| 5 | ADX trend bonus | +1 | ADX>25 and MA14 falling (TREND-BOOST) |
| 6 | Total score ≥ 2 | — | Short entry (subject to gate/interception) |

## Exit Logic

| # | Condition | Description |
|:------:|:------------------:|:----------------------:|
| ① | Break-even exit | Flatten to lock capital when MFE ≥ 0.3×ATR and profit falls back to 0~0.05×ATR |
| ② | Profit drawdown TP | Take profit when peak profit retraces beyond limit (base 40%; ADX>25 relaxes to 50% with-trend, tightens to 15% counter-trend) |
| ③ | ATR trailing stop | Exit when drop from peak exceeds trail×ATR (with-trend 2.0 / counter-trend 1.0, EMA9/21 trend-aware) |
| ④ | ATR hard stop | Exit when loss exceeds hard×ATR (with-trend 2.0 / counter-trend 1.0) |

## Parameter Reference

| Parameter | Value | Description |
|:------------------|:------:|:----------------------|
| Entry score threshold | Fixed 2 points | Long/short scored separately, enter at ≥2 points (v7: 3→2; v5/v6 used 3) |
| RSI extreme oversold | < 20 | Long +2 points |
| RSI oversold | 20~35 | Long +1 point |
| RSI normal zone | 35~65 | No points |
| RSI overbought | 65~80 | Short +1 point |
| RSI extreme overbought | > 80 | Short +2 points |
| ADX trend gate | > 28 | Ban opposite-direction orders in trend direction (v6 restored) |
| ADX trend-following bonus | > 25 | MA14 trend direction +1 point (v6 new) |
| Trend-following exit | trail 2.0 / hard stop 2.0 ×ATR | EMA9>EMA21 while holding long (or vice versa for short) |
| Counter-trend exit | trail 1.0 / hard stop 1.0 ×ATR | Tightened when position direction opposes the trend |

## Risk Control

- BB expansion + MFI same-direction interception: when bb_width_ratio>1.05 and BB opening direction, price position relative to midline, and MFI direction are all aligned, the counter-trend side's score is zeroed and banned (prevent catching a falling knife during trend acceleration)
- ADX>28 trend gate: ban shorts in uptrend, ban longs in downtrend (ban counter-trend orders)
- ATR hard stop: trend-following 2.0×ATR, counter-trend 1.0×ATR (EMA9/21 trend-aware dynamic switching)
- ATR trailing stop: trend-following 2.0×ATR, counter-trend 1.0×ATR peak drawdown
- Profit drawdown take profit: take profit when peak profit drawdown exceeds limit; when ADX>25, trend-following orders relax drawdown tolerance to ≥50%, counter-trend orders tighten to ≤15%
- Break-even exit: close to lock capital when profit pulls back near cost
- Entry validation: reject order when tick price runs beyond BB band by more than 0.5% (BUY above lower band ×1.005 / SELL below upper band ×0.995 does not enter)
- Max position: 1 order (STRATEGY_POOL config)

## Data Source

- Dependencies: `close`, `sma_14`, `rsi`, `rsi_5`, `rsi_10`, `bb`, `adx`, `atr_20`, `ema_9`, `ema_21`, `bb_width_ratio`, `bb_width_direction`, `mfi`, `mfi_direction`

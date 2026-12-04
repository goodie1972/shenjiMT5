# fish_eaten v5 — BBI Mean Reversion Strategy (H1 Timeframe)

> **2026-10-31 change (v5.2)**: entry BB touch tolerance **fixed 5 points → 0.25×ATR** (20-year backtest
> PF 1.08→1.17, last 3 years 1.15→1.24; numerically identical at today's ATR≈20, tighter in low-volatility
> regimes). Exit profile: **engine partial only (2.0×ATR / 50%)**, engine breakeven (1.0×ATR) and trailing
> (2.5×ATR) explicitly disabled, keeping the strategy's own fish exit, 48-bar time stop and 30% MFE lock
> (20-year V21: +734 pts / PF 1.23 vs baseline +482 / 1.08). magic 661305 unchanged (version bump only).


> **Version**: v5.2  **Magic**: 661305  **Timeframe**: H1  **Date**: 2026-10-20  
> **Relationship to v4**: Coexists online, does NOT share the scoring module `fish_eaten_entry.py` — all scoring logic is inlined.  
> **v4 docs are NOT modified**.

---

## 1. Strategy Overview

fish_eaten v5 is an independent **BBI (Bull-Bear Index) mean reversion** strategy, fundamentally different from v4's RSI/MFI exhaustion scoring. v5 runs exclusively on **H1** — the only profitable timeframe in multi-position parallel backtesting (`backtest/bbi_mr_test_v2.py`).

| Dimension | v4 | v5 |
|-----------|----|----|
| Entry scoring | RSI/MFI exhaustion (`fish_eaten_entry.score_entry`) | BBI distance divergence + Stoch saturation + BB touch (inlined) |
| Exit arming | RSI+MFI dual extreme arming | Stoch(14,3,3) reverse extreme zone arming |
| Timeframe | M30 | H1 |
| Time stop | 48 M30 bars (when unarmed) | 48 H1 bars (when unarmed) |
| Shared | H4 anchor, two-tier partial exit, MFE lock, _init_or_adopt | Same |
| Magic | 661304 | 661305 |

---

## 2. Entry Logic

### 2.1 Hard Gates (all must pass to enter scoring)

| # | Gate | Parameter | Rationale |
|---|------|-----------|----------|
| 1 | ADX range | `15 <= ADX <= 45` | Trend exists but not extreme — avoid both no-trend and super-trend reversals |
| 2 | DI difference | `|+DI - -DI| >= 5` | Sufficient directional divergence for reversible momentum |
| 3 | BB touch | Long: `low <= lower_band + 0.25×ATR` / Short: `high >= upper_band − 0.25×ATR` (falls back to ±5 points when ATR is missing) | Price touches Bollinger Band rail |
| 4 | Stoch saturation | Long: `K<=20 and D<=20` / Short: `K>=80 and D>=80` | Stoch(14,3,3) dual-line saturation |

### 2.2 Scoring (max 7, threshold 3)

| Points | Factor | Condition |
|--------|--------|-----------|
| +1 | Pierce & recover | Long: `low < lower_band and close > lower_band` / Short symmetric |
| +1 | Stoch crossover exit | Long: prev `K<=D`, current `K>D and K>20` / Short symmetric |
| +1 | a extreme | `a = close - BBI`, Long: `a <= 20-period min` / Short: `a >= 20-period max` |
| +2 | Divergence | Long bottom div: close makes new low but a does not / Short top div symmetric |
| +1 | Volume contraction | `volume < vol_sma_20 * 0.9` |
| +1 | Band width contraction | `bb_width < prev bb_width` |

### 2.3 Form Hard Condition (REQUIRE_FORM)

After scoring passes, the score composition must contain either "divergence(+2)" or "pierce(+1)", otherwise rejected. Same philosophy as v4.2: block weak signals that scrape enough points from pure indicator recovery.

### 2.4 H4 Anchor

After scoring passes, H4 anchor is checked (same pure-Python implementation as v4):
- Reversal direction must align with H4 EMA20 or ±DI trend
- Only closed H4 bars used (`open+4h <= bar1_time`), no look-ahead
- Insufficient data → fail-closed (reject entry)

---

## 3. Exit Logic

### 3.1 Exit Priority (check_partial_exit → check_ema20_exit)

| # | Exit method | Trigger | Hook |
|---|-------------|---------|------|
| ① | Hard stop loss | `max(ATR*3.0, 15.0)` | `get_dynamic_sl_tp` (engine-side) |
| ② | Stoch arming | Stoch K&D both reach reverse extreme zone | `_update_stoch_state` |
| ③ | Time stop | Unarmed and held >= 48 H1 bars | `check_ema20_exit` |
| ④ | First partial close | armed + one leaves extreme + close recovers into band → close 50% | `check_partial_exit` |
| ⑤ | Fish exit (full) | Remaining: armed + leaves extreme + close recovers → close all | `check_ema20_exit` |
| ⑥ | MFE lock | After partial: MFE >= 1*ATR and retraces 30% from peak → close remaining | `check_ema20_exit` |

### 3.2 Stoch Arming (key difference from v4)

v4 arms with RSI+MFI dual extremes (RSI>=70 and MFI>=75 etc.), v5 arms with Stoch(14,3,3) reverse extreme zone:
- Long position: Stoch K>=80 and D>=80 (reaches overbought) → armed
- Short position: Stoch K<=20 and D<=20 (reaches oversold) → armed

### 3.3 Remainder Adoption

After real-time F072 partial close, the remainder gets a new ticket but same magic. `_init_or_adopt` matches by volume to transfer armed/partial_done/MFE state. Paper PaperBridge keeps ticket and reduces volume, so state hit directly.

### 3.4 Exit Attribution

`_last_exit_detail` records exit_type (time_stop / fish_exit / mfe_lock), read by engine at main.py:2129 to write indicator_snapshot.exit_detail.

---

## 4. Backtest Results

### 4.1 Multi-position parallel backtest (`backtest/bbi_mr_test_v2.py`)

| Combination | Trades | Win% | Net PnL | MaxDD | Avg Bars | 3yr(n/PnL/Win%) | 1yr(n/PnL/Win%) |
|-------------|--------|------|---------|-------|----------|------|------|
| H1 FIXED48 mp5 | 1320 | 59.0 | +1463 | 967 | 32.8 | 167/+1279/65.3% | 47/+1359/70.2% |
| H1 FIXED48 mp1 | 809 | 59.0 | +1081 | 454 | 33.5 | 120/+863/68.3% | 38/+751/68.4% |

**Key finding**: H1 parallel increases profit by +$382 (blocked signals are good), opposite to M15/M30.

### 4.2 Cross-timeframe comparison (mp5 FIXED48)

| TF | Trades | Net PnL | Conclusion |
|----|--------|---------|------------|
| M15 | 11618 | -10223 | Blocked signals are noise, losses amplified |
| M30 | 4636 | -3389 | Same |
| **H1** | **1320** | **+1463** | **Blocked signals are good, profit increases** |

### 4.3 Time stop comparison (H1)

| Mode | Trades | Net PnL | 1yr PnL |
|------|--------|---------|---------|
| FIXED48 | 1320 | +1463 | +1359 |
| ADAPTIVE | 1173 | +820 | +888 |

FIXED48 has better total PnL (ADAPTIVE has better per-trade but fewer trades and larger total loss).

### 4.4 Honest Disclosure

- Parquet 20-year data has max $92 (2.15%) deviation from DB live prices — relative ranking reliable but absolute PnL not extrapolable to live trading.
- M15/M30 losses amplify after parallel — only H1 suits this strategy logic.
- Stoch(14,3,3) uses engine DataFactory values (SMA matype), slightly different from backtest EMA matype — strategy logic (extreme/crossover) is robust to this.

---

## 5. Parameter Table

| Category | Parameter | Value | Description |
|----------|-----------|-------|-------------|
| Entry | ADX_MIN | 15.0 | ADX lower bound |
| Entry | ADX_MAX | 45.0 | ADX upper bound |
| Entry | DI_DIFF_MIN | 5.0 | DI difference lower bound |
| Entry | STOCH_OS | 20 | Stoch oversold line |
| Entry | STOCH_OB | 80 | Stoch overbought line |
| Entry | BB_ENTRY_ATR_MULT | 0.25 | BB touch tolerance (× bar1 ATR, since v5.2) |
| Entry | BB_ENTRY_OFFSET | 5.0 | BB touch tolerance fallback (used when ATR is missing) |
| Entry | BBI_A_LOOKBACK | 20 | a extreme lookback bars |
| Entry | DIV_LOOKBACK | 10 | Divergence lookback bars |
| Entry | SCORE_MIN | 3 | Score threshold |
| Entry | REQUIRE_FORM | True | Must contain divergence or pierce |
| Exit | BB_EXIT_OFFSET | 5.0 | Band recovery offset |
| Exit | TIME_STOP_BARS | 48 | Time stop (H1 bars) |
| Exit | PARTIAL_FRAC | 0.50 | First trigger close fraction |
| Exit | PARTIAL_MIN_LOTS | 1 | Minimum lots for split |
| Exit | LOCK_DD_PCT | 0.30 | MFE retracement lock ratio |
| Exit | LOCK_MIN_ATR | 1.0 | Lock activation minimum MFE |
| Exit | PROTECTION_BE_TRIGGER_ATR | 0.0 | Engine breakeven disabled (own fish exit / MFE lock only) |
| Exit | PROTECTION_TRAIL_ATR | 0.0 | Engine trailing disabled (negative across 20-year tests) |
| Risk | SL_ATR_MULT | 3.0 | Stop loss ATR multiplier |
| Risk | SL_MIN | 15.0 | Minimum stop distance |
| Risk | FIXED_LOTS | 0.01 | Base lot size |

---

## 6. CHANGELOG

| Version | Date | Changes |
|---------|------|---------|
| v5.2 | 2026-10-31 | BB touch tolerance changed to `0.25×ATR` (`BB_ENTRY_ATR_MULT`, with the 5-point fallback kept). Engine protection now keeps partial exits only (2.0×ATR / 50%) and explicitly disables BE and trailing (`PROTECTION_BE_TRIGGER_ATR=0` / `PROTECTION_TRAIL_ATR=0`). 20-year V21 backtest +734 pts / PF 1.23 (baseline +482 / 1.08); last 3 years PF 1.15→1.24. Magic 661305 unchanged. |
| v5.1 | 2026-10-20 | Initial release. BBI mean reversion fish_eaten v5. Inlined entry scoring (BB touch + Stoch saturation + BBI distance divergence, 7-point system), Stoch arming exit, H1 timeframe, FIXED48 time stop. Backtest H1 FIXED48 mp5: 1320 trades / 59% win / +$1463, 1yr: 47 trades / 70.2% / +$1359. Coexists with v4 online, magic 661305. |

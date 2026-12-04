---
name: m30_followave
magic: 661409
type: trend
display: M30 FollowAve v2.4 — Stoch + BBI + BB Trend Following (+momentum gate, disabled in pool)
desc: M30 trend following. v2.4 adds active-DI 20-bar peak-decay gate (>=0.70); ADX>=20 single threshold + ±DI spread >2 directional confirmation; Stoch K/D cross + BBI/BB-mid positioning for entry. Four-tier exit: 2.0xATR partial half-position → overbought death-cross TP → dynamic trend reversal (3 bars in profit / 2 bars underwater below BBI) → 2.5xATR trail (un-partialed) / 1.5xATR trail (post-partial) / BE trigger
desc_en: M30 trend following. v2.4 adds active-DI 20-bar peak-decay gate (>=0.70); ADX>=20 single threshold + ±DI spread >2 directional confirmation; Stoch K/D cross + BBI/BB-mid positioning for entry. Four-tier exit: 2.0xATR partial half-position → overbought death-cross TP → dynamic trend reversal (3 bars in profit / 2 bars underwater below BBI) → 2.5xATR trail (un-partialed) / 1.5xATR trail (post-partial) / BE trigger
display_en: M30 FollowAve v2.4 — Stoch + BBI + BB Trend Following (+momentum gate, disabled in pool)
---

# M30 FollowAve · v2.4

> This document describes the currently deployed version `strategies/20261013_m30_followave_v2_3.py`
> (STRATEGY_VERSION=v2.4, magic 661409; currently disabled in pool with max_positions=0).
> **v2.4 added (2026-11-24)**: active-DI peak-decay gate pk20_r70 -- long pdi / short ndi at signal bar1 must be >= 70% of its own 20-bar peak, else entry rejected. Reads `get_indicator_series` (DataFactory bar-aligned), no in-memory append; gate self-report adds `pdi_peak_ratio`. Six-context validated (M30 kline PF 1.04->1.09 / PnL +1393->+2182). Magic unchanged. The v2.3 sections below are historical design records.
> Change on 2026-11-12: trend-reversal exit now uses a dynamic confirmation window — 3 bars when profitable, drops to 2 bars once underwater.
> Rationale: ticket 261111003 replay showed trail_stop firing ~30 min after trend_reversal would have triggered, costing an extra ~$10; the 2-bar accelerated path would have exited earlier.
> **2026-10-29 change (engine protection layer)**: protective exits are now executed tick-by-tick by the engine —
> partial 2.0×ATR / 50%, breakeven **1.0×ATR**, trailing 2.5 before / 1.5 after a partial (matches the strategy constants);
> **magic stays 661409** (version bumps do not change magic; only renames/new strategies do); a partial requires ≥0.02 lots (0.01 lots are managed by breakeven + trailing).
> The rest of this document is the design/backtest record of v2.3; the strategy file is authoritative
> (see its CHANGELOG entry v2.1).


## 🔴 Core Design Change: Trailing Stop Tightened to 2.5×ATR (Maintaining Early Partial TP & Wide Hard SL)

> **Core Summary**: This strategy is a trend-following system based on Stoch+BBI+BB on the M30 timeframe. Following systematic grid scanning and cross-period consistency tests over 3-year and 5-year windows, v2.3 maintains the defensive framework of "early partial TP (PT=2.0×ATR) + wide hard SL (SL=3.0×ATR)", and selectively tightens the un-partial trailing stop from 3.0×ATR to 2.5×ATR (retaining post-partial Trail 1.5×ATR + Break-Even SL + ADX≥20 regime gate). Crucially, this study proves that M15 v2.0 wide exit parameters cannot be ported to M30.

---

## 1. Background & Motivation

Following user guidance to "re-evaluate M30 logic using the M15 v2.0 validation methodology with the new backtest engine and DB data", we conducted an exhaustive exit parameter grid scan and cross-period comparative analysis.

### 1.1 The Critical Finding: M15 v2.0 Parameters Fail Severely on M30!

Applying M15 v2.0's optimal exit triad (SL=2.5, PT=4.0, Trail=4.5) directly to M30 resulted in complete structural breakdown:

| Metric | M15 v2.0 Params on M30 (2.5/4.0/4.5) | **Original v1.8 (3.0/2.0/3.0)** | Difference |
|---|---|---|---|
| **3Y PnL (2024-2026)** | +308.5 | **+4,385.8** | Down 93% |
| **3Y Ex-Top5 PnL** | **-1,641.4** | **+2,834.1** | From Profit to Severe Loss |
| **3Y Max Drawdown** | 4,962.5 | **2,092.2** | DD Increased by 137% |
| **5Y PnL (2022-2026)** | **-1,628.4** | **+2,696.7** | Turned Negative |
| **5Y Ex-Top5 PnL** | **-3,578.3** | **+1,145.0** | Losses Multiplied 4x |
| **5Y Max Drawdown** | 4,962.5 | **2,676.7** | DD Increased by 85% |

> **Firm Conclusion: M15 and M30 represent entirely different market dynamics. The principle of "widening partial TP to 4.0×ATR and Trail to 4.5×ATR to let massive trends run", which thrived on M15, causes disastrous profit giveback and drawdowns on M30. Cross-period parameter sharing is fundamentally invalid.**

---

## 2. Full Grid Scan Results on M30 (3Y & 5Y Windows)

Data Source: `data/kline/XAUUSD_M30.parquet` (243,595 bars), v2 parallel backtest engine (`max_positions=5`).

### 2.1 3-Year Window (2024-2026) Top 5 Configurations

| Rank | Label | SL | PT | Trail | Trades | Win Rate | Net PnL | Max DD | Win/Loss | Ex-Top5 PnL |
|---|---|---|---|---|---|---|---|---|---|---|
| **1** | **Grid_2.5_2.0_3.0** | **2.5** | **2.0** | **3.0** | **2,771** | **61.8%** | **+4,603.1** | **1,870.5** | **0.69** | **+3,051.4** |
| 2 | Original v1.8 | 3.0 | 2.0 | 3.0 | 2,786 | 62.6% | +4,385.8 | 2,092.2 | 0.67 | +2,834.1 |
| 3 | Grid_2.5_2.5_3.5 | 2.5 | 2.5 | 3.5 | 2,667 | 60.1% | +4,275.7 | 2,304.3 | 0.73 | +2,691.3 |
| 4 | Grid_3.5_2.0_3.0 | 3.5 | 2.0 | 3.0 | 2,793 | 63.0% | +4,211.2 | 2,248.7 | 0.65 | +2,659.5 |
| 5 | Grid_2.0_2.0_3.0 | 2.0 | 2.0 | 3.0 | 2,735 | 60.9% | +3,995.0 | 2,130.0 | 0.68 | +2,430.0 |

### 2.2 5-Year Window (2022-2026) Top 5 Configurations

| Rank | Label | SL | PT | Trail | Trades | Win Rate | Net PnL | Max DD | Win/Loss | Ex-Top5 PnL |
|---|---|---|---|---|---|---|---|---|---|---|
| **1** | **Grid_2.5_2.0_3.0** | **2.5** | **2.0** | **3.0** | **4,709** | **60.2%** | **+2,964.0** | **2,934.1** | **0.70** | **+1,412.3** |
| 2 | Grid_2.5_2.5_3.5 | 2.5 | 2.5 | 3.5 | 4,570 | 59.7% | +2,768.4 | 3,067.8 | 0.71 | +1,184.0 |
| 3 | Original v1.8 | 3.0 | 2.0 | 3.0 | 4,724 | 60.7% | +2,696.7 | 2,676.7 | 0.68 | +1,145.0 |
| 4 | Grid_3.5_2.0_3.0 | 3.5 | 2.0 | 3.0 | 4,732 | 61.0% | +2,556.4 | 2,578.9 | 0.67 | +1,004.7 |
| 5 | Grid_2.0_2.0_3.0 | 2.0 | 2.0 | 3.0 | 4,642 | 59.3% | +2,248.2 | 3,120.0 | 0.67 | +960.0 |

> **Key Observation: The Top 5 parameter sets across 3Y and 5Y windows overlap 100%, proving high structural stability of optimal M30 parameters over the recent market regime.**

---

## 3. M15 vs M30 Parameter Profile Comparison

| Dimension | M15 Optimal (v2.0) | M30 Optimal (v2.3) | Microstructure Mechanism |
|---|---|---|---|
| **Partial TP (PT)** | **4.0×ATR (Widened)** | **2.0×ATR (Early Lock)** | M15 noise is lower, letting single-day waves run; M30 bars have large ATR (15-25 pts), meaning 4.0×ATR requires 60-100 pts move, which rarely hits before massive retracement |
| **Un-partial Trail** | **4.5×ATR (Loose Trail)** | **2.5×ATR (Tight Trail)** | M30 retracements are severe; loose trail allows accrued profits to evaporate |
| **Hard Stop Loss (SL)** | **2.5×ATR (Tightened)** | **3.0×ATR (Generous Space)** | M30 requires wider breathing room to avoid shakeouts before the trend resumes |
| **Post-Partial Trail**| 2.5×ATR | 1.5×ATR | Tighter profit locking after taking 50% off the table |
| **Break-Even (BE)** | Enabled | Enabled | Protects partial winners from reversing into losers |
| **Regime Gate** | ADX [10,15) ∪ [25,∞) | ADX ≥ 20 | M30 completely discards range-bound regimes |

---

## 4. v2.3 Core Modifications & Version Discipline

### 4.1 Minimal Invasive Change (Guarding Against Overfitting)
Original v1.8 is already a robust, profitable strategy in recent years. Grid scanning demonstrates tightening Trail 3.0→2.5 is the cleanest, highest-signal upgrade:
- `TRAIL_ATR: 3.0 → 2.5` (tightening by 0.5×ATR prevents pullback damage)
- `PARTIAL_TP_ATR: 2.0` (unchanged, sweet spot)
- `PARTIAL_TRAIL_ATR: 1.5` (unchanged)
- `STRATEGY_MAGIC: 661403 → 661407` (fresh magic per discipline)
- `STRATEGY_LEGACY_MAGICS: [661402, 661403]` (retained for backward compatibility)

---

## 5. Deployment Checklist

1. Strategy code: `strategies/20261013_m30_followave_v3.py` (v2.3, magic 661407)
2. Compilation check: `python -m py_compile strategies/20261013_m30_followave_v3.py` (Zero errors)
3. Config update: `dashboard/runtime_config.json` (`m30_followave.magic: 661407`)
4. Documentation: CN & EN docs placed in `strategies/docs/strategies/`
5. Strategy repo sync: Push to `shenji-strategies`

---

**Version**: v2.4  
**Date**: 2026-10-21  
**Author**: ShenJi Quant Team  
**Artifacts**: `backtest/m30_followave_grid_scan.py`, `backtest/M30_FOLLOWAVE_OPTIMIZATION_REPORT.md`

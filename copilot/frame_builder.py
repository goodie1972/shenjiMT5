"""阶段0：L1 闭合棒 → 分析帧（Bar / Frame）。

职责（见 docs/移植研究.md §4.2）：
- 从 data.database.get_candles 取该周期最近 N 根**收盘**棒（分析硬语义：只用收盘棒，无需 forming bar）；
- 组成 Bar(seq, ts_open, ohlcv, closed)：seq=1 为最新收盘（B1，与宿主 INV-S1 的 bar1 口径一致），seq 递增；B0(forming) 不入帧；
- 自算 EMA20 / ATR14（Wilder；宿主缓存是指标白名单 ema_21/atr，不能直接用）；
- 分析门槛：≥20 根收盘棒且 EMA/ATR 非 NaN，否则抛 InsufficientData。

注意：窗口切分一律用 B 序号（免疫服务器偏移）；展示层才转本地时间（settings.SERVER_OFFSET_PATH 校准值）。
"""
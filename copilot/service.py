"""阶段1/3：后台分析服务（绝不进引擎 10Hz tick 路径）。

宿主在面板进程（有别于引擎进程）：
- 独立线程；"K线收盘哨兵"= 最近收盘 M15 棒的 ts_open 变化 → 触发分析（轮询 data.database.get_candles）；
- CancelToken 贯穿 client/orchestrator；同一时刻仅一轮在跑（_in_flight 防重入）；
- RuntimeConfig 开关：copilot.enabled / copilot.keep_analysis / copilot_gate.enabled（默认全关）。
"""

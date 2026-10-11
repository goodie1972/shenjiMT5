"""阶段1（串行版）→ 阶段3（增量+连续性）：两阶段流水线。

run_analysis(frame, previous_record=None) -> AnalysisRecord：
数据预检 → 阶段一（流式，WS 推思考）→ 校验重试 → 预检短路（verdict=standby/unsure 时程序合成
"不下单"决策，不调第二次 API）→ 策略路由（按 regime+direction 选 playbook_*.txt）→
阶段二 → 校验重试 → 落盘。

事件回调 → wshub.broadcast_threadsafe("copilot", {...})：
stage_started / reasoning_chunk / content_chunk / stage_done / retry / finished / failed。
"""
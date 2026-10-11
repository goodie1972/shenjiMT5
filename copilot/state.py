"""阶段4：跨进程结论对象（读/写 data/copilot/state.json，原子写）。

state.set(direction, regime, confidence, record_path, updated_at, reason)
读取方：① strategies/base.py::calc_gate_state 的可选门控（copilot_gate.enabled，默认 off，
仅"未定向 禁开仓"级规则，拦截必写 reason 落 signals.void_reason 同款日志）；
② （远期可选项）AI 聊天上下文注入，默认不做。
"""

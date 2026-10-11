"""阶段1：流式 LLM 调用 + 网关参数剖面。

- 激活 Provider 读 data/ai/llm_providers.json（复用宿主供应商配置），自持 openai SDK 流式调用；
- 返回 AIReply(content, reasoning_content, usage, raw)，思考/正文分通道回调；
- 网关参数剖面（第三方 API 参数的事实表）：thinking 参数按网关（sensenova=enabled/disabled/auto、
  deepseek v4=adaptive+output_config.effort、anthropic=budget_tokens）；max_tokens 上限按网关（8k~393k，随供应商重验）；
- 可选故障转移：多激活候选依次尝试；KV 前缀链开关（阶段3）：deepseek 原生开，agent 型网关关。
"""
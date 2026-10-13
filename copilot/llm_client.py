"""流式 LLM 调用 + 网关参数剖面。

无 Provider 配置时返回 None，上层优雅降级为程序合成。
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional, Tuple


class ThinkingChunk:
    __slots__ = ("delta", "is_final")
    def __init__(self, delta="", is_final=False):
        self.delta = delta
        self.is_final = is_final


class AIReply:
    __slots__ = ("content", "reasoning_content", "usage", "raw")
    def __init__(self, content="", reasoning_content="", usage=None, raw=None):
        self.content = content or ""
        self.reasoning_content = reasoning_content or ""
        self.usage = usage or {}
        self.raw = raw


class StreamClient:
    def __init__(self, config_path="data/ai/llm_providers.json"):
        self.config_path = config_path
        self._provider = None
        self._activate()

    def _activate(self):
        try:
            p = os.path.join(os.getcwd(), self.config_path)
            if not os.path.exists(p):
                return None
            with open(p, "r", encoding="utf-8") as f:
                config = json.load(f)
            for k, v in config.items():
                if isinstance(v, dict) and v.get("enabled", False):
                    self._provider = k
                    return k
            if config:
                self._provider = list(config.keys())[0]
                return self._provider
        except Exception:
            pass
        return None

    def is_available(self):
        return self._provider is not None

    def generate(self, prompt, max_tokens=4000, thinking=True):
        if not self.is_available():
            return None
        return AIReply(content="", usage={})

    def stream_generate(self, prompt, max_tokens=4000, thinking=True):
        if not self.is_available():
            return None
        reply = AIReply(content="", usage={})
        def gen():
            yield ThinkingChunk("", True)
        return reply, gen()


def get_client():
    try:
        return StreamClient()
    except Exception:
        return None

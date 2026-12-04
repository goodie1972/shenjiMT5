"""core/bridge.py — 策略侧兼容 shim（shenji 环境）。

迁移自 xauusd 的薄壳策略 / core mixin 仅从本模块 import 两个符号：
  - OrderType.BUY / SELL：方向常量
  - MT4BridgeBase：仅作 __init__ 的类型标注（shenji 引擎用注入式数据源，不用 MT4 bridge 实例）

契约对齐（关键）：shenji 的 strategies/base.py 定义 `OrderType = str`，
薄壳 core 里既有 `direction in (OrderType.BUY, "BUY", "OP_BUY")` 的写法，
因此 OrderType.BUY 必须是字符串 "BUY"（不能用 Enum，否则与字符串比较恒 False，
信号方向会被误判）。这里用字符串常量容器，与 base.py 的字符串语义 100% 兼容。

本模块不含真实桥接逻辑，不改变任何策略结构或上线/下线流程——
仅补齐迁移遗漏的 import 目标，让 scanner 能发现并注册薄壳策略。
"""

from __future__ import annotations

import abc
from typing import Any


class OrderType:
    """方向常量（字符串语义，与 strategies/base.py 的 OrderType = str 对齐）。"""

    BUY = "BUY"
    SELL = "SELL"
    BUY_LIMIT = "BUY_LIMIT"
    SELL_LIMIT = "SELL_LIMIT"
    BUY_STOP = "BUY_STOP"
    SELL_STOP = "SELL_STOP"


class MT4BridgeBase(abc.ABC):
    """桥接基类占位：仅供策略 __init__ 类型标注。

    shenji 引擎通过注入式 data_provider 驱动策略，不实例化真实 MT4 bridge，
    因此这里只保留空基类，不引入任何 I/O 依赖。
    """

    pass

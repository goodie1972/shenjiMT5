# -*- coding: utf-8 -*-
"""策略终身档案访问层 —— data/strategy_registry.json 的唯一读入口。

所有 magic→名称 反查、在线/备份状态查询都走这里，禁止各处硬编码映射。
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

_REG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "strategy_registry.json")
_lock = threading.Lock()
_cache: dict | None = None
_mtime: float = 0.0


def _load() -> dict:
    global _cache, _mtime
    try:
        mtime = os.path.getmtime(_REG_PATH)
    except OSError:
        return {"version": 1, "strategies": {}, "total": 0}
    with _lock:
        if _cache is None or mtime != _mtime:
            with open(_REG_PATH, encoding="utf-8") as f:
                _cache = json.load(f)
            _mtime = mtime
    return _cache or {"version": 1, "strategies": {}, "total": 0}


def all_strategies() -> dict[str, dict[str, Any]]:
    return _load().get("strategies", {})


def by_magic(magic: int | str) -> dict[str, Any] | None:
    """按数字 magic 查新策略档案（不含 a 后缀的旧策略）。"""
    key = str(int(magic)) if str(magic).lstrip("-").isdigit() else str(magic)
    return all_strategies().get(key)


def by_key(key: str) -> dict[str, Any] | None:
    return all_strategies().get(key)


def resolve_display(magic: int | str, raw_name: str = "") -> str:
    """magic → 展示名。优先档案名；档案未命中则清洗 magic_xxx 兜底值。"""
    e = by_magic(magic)
    if e:
        return e.get("name_display") or e.get("name") or str(magic)
    if raw_name and not raw_name.startswith("magic_"):
        return raw_name
    return f"magic_{magic}"


def online_strategies() -> dict[str, dict[str, Any]]:
    return {k: v for k, v in all_strategies().items() if v.get("status") == "online"}


def backup_strategies() -> dict[str, dict[str, Any]]:
    return {k: v for k, v in all_strategies().items() if v.get("status") == "backup"}


def meta() -> dict:
    d = _load()
    return {k: d.get(k) for k in ("version", "generated_at", "description", "conflict_policy", "total")}

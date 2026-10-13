"""宽松归一化修复。"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional


def _strip_fences(v):
    v = re.sub(r"^```\w*$", "", v, flags=re.MULTILINE)
    return v.strip()


def normalize_value(v):
    if isinstance(v, str):
        reps = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"}
        for k, val in reps.items():
            v = v.replace(k, val)
        aliases = {"做多": "long", "long": "long", "bullish": "long",
                   "空头": "short", "short": "short", "bearish": "short",
                   "未定向": "undefined", "undefined": "undefined"}
        vl = v.lower().strip()
        return aliases.get(vl, v)
    elif isinstance(v, dict):
        return {k: normalize_value(vv) for k, vv in v.items()}
    elif isinstance(v, list):
        return [normalize_value(i) for i in v]
    return v


def normalize_json(data):
    if data is None:
        return None
    if isinstance(data, str):
        import json
        cleaned = _strip_fences(data)
        try:
            return normalize_value(json.loads(cleaned))
        except (json.JSONDecodeError, ValueError):
            return None
    if isinstance(data, dict):
        return normalize_value(data)
    return None

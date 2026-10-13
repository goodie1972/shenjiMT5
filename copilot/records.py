"""分析记录落盘 + 增量基线。"""

from __future__ import annotations

import json
import os
import time
import re
from typing import Any, Dict, Optional
from pathlib import Path

_RECORDS_DIR = Path(__file__).parent.parent / "data" / "copilot" / "records"


def _mask_keys(obj):
    if isinstance(obj, dict):
        return {k: _mask_keys(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_mask_keys(i) for i in obj]
    elif isinstance(obj, str) and "sk-" in obj and len(obj) > 8:
        return obj[:4] + "*" * (len(obj) - 8) + obj[-4:]
    return obj


def record_write(record):
    _RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    ts = record.get("ts", int(time.time() * 1000))
    tf = record.get("tf", "M15")
    safe_ts = re.sub(r"[^\d]", "", str(ts))
    filepath = _RECORDS_DIR / f"{safe_ts}_{tf}.json"
    masked = _mask_keys(record)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(masked, f, ensure_ascii=False, indent=2)
    return str(filepath)


def find_latest_successful_record():
    if not _RECORDS_DIR.exists():
        return None
    files = list(_RECORDS_DIR.glob("*.json"))
    if not files:
        return None
    def ts_key(f):
        name = f.name.replace(".json", "")
        parts = name.rsplit("_", 1)
        try:
            return int(parts[0]) if len(parts) == 2 else 0
        except ValueError:
            return 0
    files.sort(key=ts_key, reverse=True)
    try:
        with open(files[0], "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None

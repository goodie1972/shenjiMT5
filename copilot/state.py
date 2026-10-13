"""跨进程结论对象（读/写 data/copilot/state.json，原子写）。"""

from __future__ import annotations

import json
import os
import time
import threading
from typing import Any, Optional, Dict
from pathlib import Path

_STATE_FILE = Path(__file__).parent.parent / "data" / "copilot" / "state.json"
_lock = threading.Lock()


def _atomic_write(filepath, data):
    tmp = filepath.with_suffix(".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, filepath)
    except Exception:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def state_set(direction, regime, confidence, record_path, reason, updated_at=None):
    if updated_at is None:
        updated_at = int(time.time() * 1000)
    state = {
        "direction": direction,
        "regime": regime,
        "confidence": confidence,
        "record_path": record_path,
        "updated_at": updated_at,
        "reason": reason,
    }
    with _lock:
        _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(_STATE_FILE, state)


def state_get():
    with _lock:
        if not _STATE_FILE.exists():
            return None
        try:
            with open(_STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

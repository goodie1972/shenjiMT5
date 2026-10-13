"""提示词分层组装。"""

from __future__ import annotations

from typing import Dict
from pathlib import Path

_TEMPLATES = Path(__file__).parent / "templates"


def _load(name):
    p = _TEMPLATES / name
    try:
        return p.read_text(encoding="utf-8") if p.exists() else ""
    except OSError:
        return ""


def assemble_prompt(frame, stage="one", include_bar_features=True, include_playbook=True):
    persona = _load("persona.txt")
    rules = _load("rules.txt")
    system = f"{persona}\n\n{rules}".strip()
    if stage == "one":
        diag = _load("diagnosis.txt")
        bardict = _load("bar_dictionary.txt")
        ema = getattr(frame, "ema20", 0)
        cn = getattr(frame, "candles", 0)
        user = f"诊断模板:\n{diag}\n\n行情结构:\n- 根数: {cn}\n- EMA20: {ema:.4f}\n\n{bardict}\n"
    else:
        cl = _load("bar_checklist.txt")
        ema = getattr(frame, "ema20", 0)
        regime = getattr(frame, "regime", "undefined")
        user = f"决策模板:\n{cl}\n\n行情结构:\n- EMA20: {ema:.4f}\n- 主导态: {regime}\n"
    return {"system": system, "user": user}

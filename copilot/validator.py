"""JSON 校验（五分类体系）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Tuple, Literal

ErrorClass = Literal["SYNTAX", "MISSING", "SEMANTIC", "NO_JSON", "QUOTA"]


@dataclass
class ValidationResult:
    ok: bool
    error_class: ErrorClass | None = None
    retry: bool = True
    message: str = ""


def validate_json(data):
    if data is None:
        return ValidationResult(False, "NO_JSON", True, "None input")
    if not isinstance(data, dict):
        return ValidationResult(False, "SYNTAX", True, "not dict")
    for f in ["direction", "regime", "confidence", "bar_type"]:
        if f not in data or data[f] is None:
            return ValidationResult(False, "MISSING", True, f"missing {f}")
    d = str(data.get("direction", "")).lower().strip()
    if d not in ("long", "short", "undefined"):
        return ValidationResult(False, "SEMANTIC", True, f"bad direction: {d}")
    r = str(data.get("regime", "")).lower().strip()
    if r not in ("bullish", "bearish", "undefined"):
        return ValidationResult(False, "SEMANTIC", True, f"bad regime: {r}")
    try:
        conf = float(data.get("confidence", -1))
        if not (0 <= conf <= 100):
            return ValidationResult(False, "SEMANTIC", True, f"conf range: {conf}")
    except (ValueError, TypeError):
        return ValidationResult(False, "SEMANTIC", True, "conf not num")
    bt = str(data.get("bar_type", "")).lower().strip()
    if bt not in ("inside", "outside", "flat", "doji", "trend_bull", "trend_bear"):
        return ValidationResult(False, "SEMANTIC", True, f"bad bar_type: {bt}")
    return ValidationResult(True, None, True, "")

"""分级重试 + 反作弊。"""

from __future__ import annotations

from typing import Literal

ErrorClass = Literal["SYNTAX", "MISSING", "SEMANTIC", "NO_JSON", "QUOTA"]


def should_retry(error_class):
    if error_class == "QUOTA":
        return False
    return True


def retry_max():
    return 3


def retry_max_semantic():
    return 1

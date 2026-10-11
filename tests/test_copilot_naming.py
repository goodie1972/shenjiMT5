"""命名卡口（交易搭子 copilot 模块去名称化纪律，静态扫描）。

依据 copilot/docs/移植研究.md §2：本模块以"架构参考 + 自研重写"实现，
代码/模板/UI 中禁止出现上游品牌名/包名、上游类名指纹、上游自造术语与
"编号文件"命名、上游 IDE 网关路由名，以及本模块自身的旧占位名（防回潮）。

规则分层：
- 硬禁（所有文件含内部文档）：上游品牌名/包名全变体、旧 sidecar 契约名、
  本模块旧占位名（pa_* / 「AI 分析员」/《PA克隆方案》）。
- 指纹禁（代码/模板/UI，不含 copilot/docs 内部研究文档——映射表须点名上游
  术语才能完成改名映射，见移植研究 §2.7）：上游类名/自造术语/编号文件/网关路由名。
- AIL/AIS 按 §2.7 用词边界人工复核，不进自动卡口。
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REPO = Path(__file__).resolve().parent.parent

# 硬禁字符串：任何被扫描文件中出现即失败（大小写不敏感匹配）
HARD_FORBIDDEN = [
    "pa agent", "pa_agent", "pa-agent",           # 上游品牌/包名全变体
    "pa_state", "pa_records", "pa_analysis", "pa_api", "pa_sidecar",
    "pa克隆方案", "pa_porting_log",
    "ai 分析员", "ai分析员",                        # 本模块旧占位显示名
]

# 指纹禁字符串：代码/模板/UI 禁止；copilot/docs/ 内部研究文档豁免（映射表需要）
FINGERPRINT_FORBIDDEN = [
    "KlineFrame", "KlineBar", "DeepSeekClient", "AlwaysIn",
    "二元决策", "周期频谱", "交易者方程", "禁止行为清单", "市场诊断框架", "提示词大纲",
    "qclaw", "QClaw", "openclaw", "OpenClaw", "Qoder", "TRAE", "WorkBuddy",
]
FINGERPRINT_FORBIDDEN += [f"文件{n}" for n in range(13, 29)]

# 扫描范围
COPILOT = REPO / "copilot"
WIRING = [
    REPO / "dashboard" / "copilot_api.py",
    REPO / "dashboard" / "app.py",
    REPO / "dashboard" / "wshub.py",
    REPO / "dashboard" / "ai_api.py",
]
WEB_SRC = REPO / "web" / "src"

SKIP_DIRS = {"__pycache__", ".git", "node_modules", "dist", "tmp", "backup"}


def _iter_files():
    for p in COPILOT.rglob("*"):
        if p.is_file() and not (set(p.parts) & SKIP_DIRS):
            yield p
    for p in WIRING:
        if p.is_file():
            yield p
    for p in WEB_SRC.rglob("*"):
        if p.is_file() and p.suffix in {".ts", ".vue", ".json"} \
                and not (set(p.parts) & SKIP_DIRS):
            yield p


def _violations(patterns: list[str], *, lower: bool) -> list[str]:
    out = []
    for path in _iter_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        haystack = text.lower() if lower else text
        for pat in patterns:
            needle = pat.lower() if lower else pat
            if needle in haystack:
                for i, line in enumerate(text.splitlines(), 1):
                    hit = line.lower() if lower else line
                    if needle in hit:
                        out.append(f"{path.relative_to(REPO)}:{i}: {pat!r}")
    return out


def test_no_upstream_brand_or_legacy_names_anywhere():
    """硬禁清单：上游品牌/包名与旧占位名不得出现在任何文件（含内部文档）。"""
    assert _violations(HARD_FORBIDDEN, lower=True) == []


def test_no_upstream_fingerprints_in_code_templates_ui():
    """指纹禁清单：代码/模板/UI 不得出现上游类名、自造术语、编号文件、网关路由名。"""
    assert _violations(FINGERPRINT_FORBIDDEN, lower=False) == []


def test_copilot_module_is_self_contained():
    """宿主模块（copilot/ 与 dashboard 薄胶水除外）禁止 import copilot。"""
    offenders = []
    for p in (REPO / "engine").rglob("*.py") if (REPO / "engine").exists() else []:
        text = p.read_text(encoding="utf-8", errors="ignore")
        if "import copilot" in text or "from copilot" in text:
            offenders.append(str(p.relative_to(REPO)))
    for p in (REPO / "strategies").rglob("*.py") if (REPO / "strategies").exists() else []:
        text = p.read_text(encoding="utf-8", errors="ignore")
        if "import copilot" in text or "from copilot" in text:
            offenders.append(str(p.relative_to(REPO)))
    assert offenders == []

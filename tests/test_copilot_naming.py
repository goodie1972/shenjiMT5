"""命名卡口（交易搭子 copilot 模块去名称化纪律，静态扫描 + 对抗性加固）。

依据 copilot/docs/移植研究.md §2：本模块以"架构参考 + 自研重写"实现，
代码/模板/UI 中禁止出现上游品牌名/包名、上游类名指纹、上游自造术语与
"编号文件"命名、上游 IDE 网关路由名，以及本模块自身的旧占位名（防回潮）。

规则分层：
- 硬禁（所有文件含内部文档）：上游品牌名/包名全变体、旧 sidecar 契约名、
  本模块旧占位名（「AI 分析员」/旧克隆方案文档名）。
- 指纹禁（代码/模板/UI，不含 copilot/docs 内部研究文档——映射表须点名上游
  术语才能完成改名映射，见移植研究 §2.7）：上游类名/自造术语/编号文件/网关路由名。
- AIL/AIS 按 §2.7 用词边界人工复核，不进自动卡口。

对抗性加固：扫描前对文本做 NFKC 规范化（抓全角变体 ＰＡ）、剥离零宽字符
（抓 pa​_agent 注入）、统一 Unicode 连字符（抓非断行连字符 ‑）、casefold
（抓 PA_AGENT / Pa_Agent）。规避手法测试见 test_*_evasion_*。
"""

import os
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REPO = Path(__file__).resolve().parent.parent

# 硬禁字符串：任何被扫描文件中出现即失败（扫描前规范化+casefold 后匹配）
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

# 零宽/不可见字符（抓"字符串里插零宽空格"的规避手法）
_INVISIBLES = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
# Unicode 连字符变体 → ASCII '-'（抓 U+2010/2011/2212 等替换连字符的规避手法）
_DASHES = {ord(c): "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2212"}


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_INVISIBLES)
    text = text.translate(_DASHES)
    return text.casefold()


def _iter_files(root: Path | None = None):
    """遍历扫描范围。

    SKIP_DIRS 只匹配**相对扫描根**的路径段。不能用 p.parts 匹配绝对路径：
    项目坐落在 D:\\backup\\... 时，祖先目录名 'backup' 会让所有文件被静默跳过，
    卡口形同虚设（4 个规避手法对抗用例因此全部失败）。
    """
    def walk(base: Path, suffixes: set[str] | None = None):
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            if set(p.relative_to(base).parts[:-1]) & SKIP_DIRS:
                continue
            if suffixes is not None and p.suffix not in suffixes:
                continue
            yield p

    if root is not None:
        yield from walk(root)
        return
    yield from walk(COPILOT)
    for p in WIRING:
        if p.is_file():
            yield p
    yield from walk(WEB_SRC, suffixes={".ts", ".vue", ".json"})


def _violations(patterns: list[str], *, root: Path | None = None,
                skip_docs: bool = False) -> list[str]:
    """返回违规清单。root=None 扫描真实范围；root=tmp 时供对抗性测试投放文件。

    skip_docs=True 排除 copilot/docs/：内部映射表必须点名上游术语才能完成改名，
    按规则只对代码/模板/UI 执行指纹禁（硬禁仍扫全部文件）。
    """
    base = root or REPO
    out = []
    for path in _iter_files(root):
        if skip_docs and root is None and (COPILOT / "docs") in path.parents:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        haystack = _normalize(text)
        for pat in patterns:
            needle = _normalize(pat)
            if needle in haystack:
                for i, line in enumerate(text.splitlines(), 1):
                    if needle in _normalize(line):
                        try:
                            rel = path.relative_to(REPO)
                        except ValueError:
                            rel = path
                        out.append(f"{rel}:{i}: {pat!r}")
    return out


def test_no_upstream_brand_or_legacy_names_anywhere():
    """硬禁清单：上游品牌/包名与旧占位名不得出现在任何文件（含内部文档）。"""
    assert _violations(HARD_FORBIDDEN) == []


def test_no_upstream_fingerprints_in_code_templates_ui():
    """指纹禁清单：代码/模板/UI 不得出现上游类名、自造术语、编号文件、网关路由名。"""
    assert _violations(FINGERPRINT_FORBIDDEN, skip_docs=True) == []


def test_copilot_module_is_self_contained():
    """宿主模块（copilot/ 与 dashboard 薄胶水除外）禁止 import copilot。"""
    offenders = []
    for d in ("engine", "strategies"):
        base = REPO / d
        if not base.exists():
            continue
        for p in base.rglob("*.py"):
            text = p.read_text(encoding="utf-8", errors="ignore")
            if "import copilot" in text or "from copilot" in text:
                offenders.append(str(p.relative_to(REPO)))
    assert offenders == []


# ── 对抗性测试：卡口本身要能抓住规避手法 ─────────────────────────

def test_gate_catches_case_evasion(tmp_path):
    """大小写变体（PA_AGENT / Pa.Agent 变体）必须被抓。"""
    f = tmp_path / "sneaky.py"
    f.write_text('x = "PA_AGENT"  # 以为大写能混过\n', encoding="utf-8")
    hits = _violations(["pa_agent"], root=tmp_path)
    assert len(hits) == 1 and "sneaky.py" in hits[0]


def test_gate_catches_fullwidth_evasion(tmp_path):
    """全角变体（ＰＡ＿ａｇｅｎｔ）经 NFKC 规范化后必须被抓。"""
    f = tmp_path / "wide.py"
    f.write_text('x = "ＰＡ＿ａｇｅｎｔ"\n', encoding="utf-8")
    assert len(_violations(["pa_agent"], root=tmp_path)) == 1


def test_gate_catches_zero_width_injection(tmp_path):
    """零宽空格注入（pa\\u200b_\\u200bagent，源码里是真实不可见字符）必须被抓。"""
    f = tmp_path / "zw.py"
    zw = "\u200b"
    f.write_text('x = "pa' + zw + '_' + zw + 'agent"\n', encoding="utf-8")
    assert len(_violations(["pa_agent"], root=tmp_path)) == 1


def test_gate_catches_unicode_dash_evasion(tmp_path):
    """Unicode 连字符替换（pa‑agent U+2011 非断行连字符）必须被抓。"""
    f = tmp_path / "dash.py"
    f.write_text('x = "pa\u2011agent"\n', encoding="utf-8")
    assert len(_violations(["pa-agent"], root=tmp_path)) == 1


def test_gate_clean_file_not_flagged(tmp_path):
    """反向验证：干净文件（含通用交易词汇）不误报。"""
    f = tmp_path / "clean.py"
    f.write_text('x = "swing breakout doji measured_move"\n', encoding="utf-8")
    assert _violations(HARD_FORBIDDEN + FINGERPRINT_FORBIDDEN, root=tmp_path) == []

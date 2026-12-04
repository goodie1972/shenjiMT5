"""
策略进出场逻辑加载器 — 从 docs/strategies/*.md 读取
每次请求实时解析，开发时修改 .md 文件即可生效
"""
import os
import re
import logging
from typing import TypedDict

STRATEGY_LOGICS_VERSION = "v4"
STRATEGY_LOGICS_CHANGELOG = [
    {"version": "v4", "date": "2026-11-10",
     "desc": "同名多版本说明文档取最新：load_strategy_logic 第 3 步此前对 sorted(files) 命中即 break，"
             "frontmatter name 相同的多个版本永远取文件名排序最前（最旧）的一份 —— "
             "m15_followave 已补 v2.3 说明文档，策略中心仍显示 2026-09 的 v2 老逻辑（3/3 entry、2 exit）。"
             "改为收集全部候选后按 _doc_recency_key（日期前缀 YYYYMMDD → 版本号数值元组 → 文件名）取最大；"
             "中英文一致，第 1/2 步精确/前缀匹配优先级不变，单文档策略行为不变"},
    {"version": "v3", "date": "2026-09-30",
     "desc": "评分因子兜底支持 v13 双表格式：做多/做空各一张独立 4 行表（序号各自 1..N 无重复）时，"
             "按 section 方向取对应表（此前只取第一张表 → 做空侧误显做多因子）"},
    {"version": "v2", "date": "2026-09-26",
     "desc": "修复英文文档解析：① 出场表认英文标题 Exit Logic（此前 28 个 en 文档出场全空）；"
             "② 入场英文标题不再强制要求空行（goodma/kiss/timeprofit 等 12 个此前为空）；"
             "③ 入场英文标题补 Entry Conditions / Three filters 变体；"
             "④ 新增兜底：入场逻辑段（入场逻辑 / Entry Logic）内首个表格（fish_eaten v3/v4 此前两边均空）"},
    {"version": "v1", "date": "2026-09-26",
     "desc": "建立版本号；新增评分因子混排表兜底解析（## 评分因子 / Scoring Factors）："
             "按序号列重复点把同表的做多/做空两组因子拆成两半，单边表原样返回；"
             "_parse_table_rows 增加 seq 列（拆分依据）"},
]

logger = logging.getLogger(__name__)

def _find_repo_root():
    """从当前文件向上探测含 strategies/docs/strategies 的仓库根（兼容 dashboard/ 与 dashboard/backend/ 两种层级）。"""
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        if os.path.isdir(os.path.join(d, "strategies", "docs", "strategies")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


DOCS_DIR = os.path.join(_find_repo_root(), "strategies", "docs", "strategies")


class EntryFactor(TypedDict, total=False):
    name: str
    score: str
    detail: str


class ExitRow(TypedDict, total=False):
    method: str
    normal: str
    widen: str


class StratLogic(TypedDict, total=False):
    desc: str
    desc_en: str
    display_en: str
    exitWiden: bool
    exitNote: str
    long: dict
    short: dict


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """解析 YAML frontmatter，返回 (meta, body)"""
    m = re.match(r'^---\s*\n?(.*?)\n---\s*\n(.*)', text, re.DOTALL)
    if not m:
        return {}, text
    yaml_text = m.group(1)
    body = m.group(2).strip()
    meta = {}
    for line in yaml_text.strip().split('\n'):
        if ':' in line:
            k, v = line.split(':', 1)
            meta[k.strip()] = v.strip().strip("'\"")
    return meta, body


def _parse_entry_table(body: str, section_title: str) -> list[dict]:
    """从 markdown 解析入场因子表格 — 支持灵活标题匹配"""
    # 先精确匹配 section_title（如 "BUY（做多）"）
    pattern = rf"### {re.escape(section_title)}\s*\n\|.*?\n\|.*?\n((?:\|.*?\n)*)"
    m = re.search(pattern, body, re.DOTALL)
    if m:
        return _parse_table_rows(m.group(1))

    # 再尝试匹配"三层筛子（做多"或"三层筛子（做空"（新策略格式）
    search = "三层筛子（做多" if "做多" in section_title else "三层筛子（做空"
    pattern2 = rf"### {re.escape(search)}.*?\n\|.*?\n\|.*?\n((?:\|.*?\n)*)"
    m2 = re.search(pattern2, body, re.DOTALL)
    if m2:
        return _parse_table_rows(m2.group(1))

    # 尝试匹配英文标题 "BUY (Long)" / "SELL (Short)" / "Long Entry" / "Short Entry" /
    # "Three-Layer Filter (Long" / "Three filters (Long" / "Entry Conditions"
    en_search = (
        "BUY \\(Long\\)|Long Entry|Three-Layer Filter \\(Long|Three filters \\(Long|Entry Conditions"
        if "做多" in section_title else
        "SELL \\(Short\\)|Short Entry|Three-Layer Filter \\(Short|Three filters \\(Short|Entry Conditions"
    )
    # 标题后可有可无空行：多数 en 文档表格紧跟标题（goodma/kiss/timeprofit 等），
    # 少数有空行（fish_eaten 系）。此前强制要求空行导致英文入场 12 个策略解析为空。
    pattern_en = rf"### ({en_search}).*?\n(?:[ \t]*\n)?\|.*?\n\|.*?\n((?:\|.*?\n)*)"
    m_en = re.search(pattern_en, body, re.DOTALL)
    if m_en:
        return _parse_table_rows(m_en.group(2))

    # 最后尝试"入场条件"下的通用表格（bakome 等格式）
    pattern3 = r"### 入场条件.*?\n\|.*?\n\|.*?\n((?:\|.*?\n)*)"
    m3 = re.search(pattern3, body, re.DOTALL)
    if m3:
        return _parse_table_rows(m3.group(1))

    # 终极 fallback：尝试纯中文标题 "### 做多" / "### 做空"（含括号后缀如"做多（超卖）"）
    search_zh = "做多" if "做多" in section_title else "做空"
    pattern4 = rf"### {re.escape(search_zh)}[（(]?.*?\n\|.*?\n\|.*?\n((?:\|.*?\n)*)"
    m4 = re.search(pattern4, body, re.DOTALL)
    if m4:
        return _parse_table_rows(m4.group(1))

    # 兜底：评分因子表（"## 评分因子" / "## Scoring Factors"）
    # 标题允许带后缀（如 "## 评分因子（满分 11，阈值 6）"）。
    # 这类文档把做多、做空两组合因子排在同一张表里（序号列①..⑤重复一次即换边），
    # 按序号列重复点拆成前后两半：前半=做多，后半=做空。
    # 拆不出重复点（单边表）时：
    #   a) v13 双表格式 —— 若紧随其后还有第二张表（多空各一张独立表，序号各自 1..N），
    #      按 section 方向取对应表（第一张=做多，第二张=做空）；
    #   b) 否则原样返回，避免显示空白。
    pattern5 = r"#{2,3}\s*(?:评分因子|Scoring Factors)[^\n]*\n(?:[ \t]*\n)?\|.*?\n\|.*?\n((?:\|.*?\n)*)"
    m5 = re.search(pattern5, body, re.DOTALL)
    if m5:
        rows = _parse_table_rows(m5.group(1))
        if rows:
            sides = _split_scoring_sides(rows)
            if sides:
                return sides[0] if "做多" in section_title else sides[1]
            # v13 双表：第一张表之后紧跟的第二张独立表（允许中间有空行）
            m5b = re.match(r"\s*\|.*?\n\|.*?\n((?:\|.*?\n)*)", body[m5.end():], re.DOTALL)
            if m5b:
                rows2 = _parse_table_rows(m5b.group(1))
                if rows2:
                    if "做空" in section_title:
                        return rows2
                    if "做多" in section_title:
                        return rows
            return rows

    # 兜底2：入场逻辑段内的首个表格（fish_eaten 等用 "## 入场逻辑 / ## Entry Logic"
    # 分节 + 子标题承载表格的自由格式）。搜索范围限定在该段内（到下一个 ## 为止），
    # 避免误抓后面的出场表。
    m_sec = re.search(
        r"#{2,3}\s*(?:入场逻辑|Entry Logic)[^\n]*\n(.*?)(?=\n##\s|\Z)", body, re.DOTALL)
    if m_sec:
        m_tab = re.search(r"(\|.*?\n\|.*?\n(?:\|.*?\n)*)", m_sec.group(1), re.DOTALL)
        if m_tab:
            rows = _parse_table_rows(_strip_table_header(m_tab.group(1)))
            if rows:
                sides = _split_scoring_sides(rows)
                if sides:
                    return sides[0] if "做多" in section_title else sides[1]
                return rows

    # 兜底3：自由格式 —— 「入场条件 / 入场逻辑」段落内的编号列表，
    # 以及「因子 / 策略逻辑」段落里的方向列表格（meanrevert / trend_confluence 等）。
    return _parse_entry_generic(body, section_title)


def _split_scoring_sides(rows: list[dict]) -> tuple[list[dict], list[dict]] | None:
    """按序号列（seq）的重复点把混排的评分因子表拆成（做多, 做空）两半。

    文档惯例：做多 4~5 行 + 做空 4~5 行排在同一张表，序号列重新从头计数
    （如 ①②③④ | ①②③④）。第一次出现与首行相同序号的位置即分界。
    拆不出分界（单边表 / 序号列缺失）时返回 None。
    """
    n = len(rows)
    if n < 2:
        return None
    first_seq = (rows[0].get("seq") or "").strip()
    if not first_seq:
        return None
    for i in range(1, n):
        if (rows[i].get("seq") or "").strip() == first_seq:
            return rows[:i], rows[i:]
    return None


_SCORE_CELL_RE = re.compile(
    r"^[+-]?\d+(?:\.\d+)?(?:[~～-][+-]?\d+(?:\.\d+)?)?(?:[分点%])?$")
_SEQ_CELL_RE = re.compile(r"^(?:#|\d{1,2}[.)]?|[\u2460-\u2473\u24ea]|[+-]?\d+(?:\.\d+)?)$")
_TABLE_RE = re.compile(r"((?:^\|.*\n)+)", re.MULTILINE)


def _split_cells(line: str) -> list[str]:
    """拆分表格行，去掉首尾竖线（尾竖线会多出一个空单元格，影响列定位）"""
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _clean_md(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text).strip()


def _table_lines(table_text: str) -> list[str]:
    return [ln.strip() for ln in table_text.splitlines() if ln.strip().startswith("|")]


def _table_body(table_text: str) -> list[str]:
    """返回分隔行之后的表格数据行"""
    lines = _table_lines(table_text)
    for idx, line in enumerate(lines):
        if re.match(r"^\|[\s:|-]+\|?$", line):
            return lines[idx + 1:]
    return lines[1:] if lines else []


def _parse_table_rows(table_text: str) -> list[dict]:
    """解析 markdown 表格行（通用，自动识别序号列/得分列）"""
    rows = []
    for line in table_text.strip().split('\n'):
        line = line.strip()
        if not line.startswith('|') or '---' in line:
            continue
        cols = _split_cells(line)
        if len(cols) < 2 or not any(cols):
            continue
        seq = ''
        rest = cols
        if _SEQ_CELL_RE.match(cols[0]) and len(cols) >= 2:
            seq = cols[0]
            rest = cols[1:]
        name = _clean_md(rest[0]) if rest else ''
        score = ''
        detail = ''
        if len(rest) >= 2:
            if _SCORE_CELL_RE.match(rest[1]) and len(rest) >= 3:
                score = rest[1]
                detail_cols = rest[2:]
            else:
                detail_cols = rest[1:]
            detail = _clean_md(' '.join(c for c in detail_cols if c))
        rows.append({"name": name, "score": score, "detail": detail, "seq": seq})
    return rows


def _parse_entry_list(block: str) -> list[dict]:
    """把「1. **条件**：说明」形式的入场列表转为行（新文档用列表而非表格）"""
    rows = []
    for line in block.splitlines():
        m = re.match(r"^\s*(\d+)[.)]\s+(.*\S)\s*$", line)
        if not m:
            continue
        seq, text = m.group(1), m.group(2).strip()
        mm = re.match(r"^\*\*(.+?)\*\*\s*[：:]?\s*(.*)$", text)
        if mm:
            name, detail = mm.group(1).strip(), mm.group(2).strip()
        else:
            parts = re.split(r"[：:]", text, maxsplit=1)
            name = _clean_md(parts[0])[:40]
            detail = parts[1].strip() if len(parts) > 1 else text
        rows.append({"name": _clean_md(name), "score": "", "detail": _clean_md(detail), "seq": seq})
    return rows


def _parse_side_table(table_text: str, section_title: str) -> list[dict]:
    """解析带方向列的入场表（做多/BUY/Long | 做空/SELL/Short），按侧取列"""
    lines = _table_lines(table_text)
    if len(lines) < 3:
        return []
    header = _split_cells(lines[0])
    want_long = "做多" in section_title
    want = ("做多", "多头", "buy", "long") if want_long else ("做空", "空头", "sell", "short")
    side_idx = None
    for i, h in enumerate(header):
        hl = h.lower()
        if any(w in hl for w in want):
            side_idx = i
            break
    if side_idx is None:
        return []
    name_idx = 0
    for i, h in enumerate(header):
        if any(w in h.lower() for w in ("因子", "门", "条件", "规则", "factor", "gate", "condition", "rule")):
            name_idx = i
            break
    rows = []
    for line in _table_body(table_text):
        cols = _split_cells(line)
        if len(cols) <= side_idx:
            continue
        detail = _clean_md(cols[side_idx])
        if not detail:
            continue
        name = _clean_md(cols[name_idx]) if len(cols) > name_idx else ''
        rows.append({"name": name, "score": "", "detail": detail, "seq": ""})
    return rows


def _iter_sections(body: str):
    """按 2~4 级标题切分段落，产出 (标题, 段落正文)"""
    lines = body.splitlines()
    heads = []
    for i, line in enumerate(lines):
        m = re.match(r"^(#{2,4})\s+(.*\S)\s*$", line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2)))
    for k, (i, level, title) in enumerate(heads):
        end = len(lines)
        for j, clevel, _ in heads[k + 1:]:
            if clevel <= level:
                end = j
                break
        yield title, "\n".join(lines[i + 1:end])


def _parse_entry_from_section(block: str, section_title: str) -> list[dict]:
    """在单个段落内解析入场：方向列优先 → 任意表格 → 编号列表"""
    for table in _TABLE_RE.findall(block):
        rows = _parse_side_table(table, section_title)
        if rows:
            return rows
    m_tab = _TABLE_RE.search(block)
    if m_tab:
        rows = _parse_table_rows(_strip_table_header(m_tab.group(1)))
        if rows:
            sides = _split_scoring_sides(rows)
            if sides:
                return sides[0] if "做多" in section_title else sides[1]
            return rows
    return _parse_entry_list(block)


def _parse_entry_generic(body: str, section_title: str) -> list[dict]:
    """自由格式文档的入场兜底：先找「入场/Entry」段落，再找「因子/策略逻辑」段落

    2026-10-21 新增：新策略文档普遍用编号列表（无表格、无多空分节），
    此前这些文档入场解析为空（面板显示空白曲线）。
    """
    sections = list(_iter_sections(body))
    for want_exit in (False, True):
        for title, block in sections:
            if re.search(r"出场|exit", title, re.I):
                continue
            if want_exit:
                if not re.search(r"因子|策略逻辑|scoring factors|logic|gate", title, re.I):
                    continue
            elif not re.search(r"入场|entry", title, re.I):
                continue
            rows = _parse_entry_from_section(block, section_title)
            if rows:
                return rows
    return []


def _parse_exit_rows_from_table(table_text: str) -> list[dict]:
    """按表头定位「出场方式 / 触发条件」列，兼容 3~5 种出场表布局"""
    lines = _table_lines(table_text)
    if len(lines) < 3:
        return []
    header = _split_cells(lines[0])
    body = _table_body(table_text)
    lowered = [h.lower() for h in header]

    prio_idx = None
    for i, h in enumerate(lowered):
        if h in ("#", "no.", "no") or any(w in h for w in ("优先级", "序号", "编号", "priority")):
            prio_idx = i
            break

    method_idx = None
    for i, h in enumerate(lowered):
        if any(w in h for w in ("出场方式", "出场类型", "出场规则", "规则", "方法", "出场", "method", "rule", "type", "exit")):
            method_idx = i
            break
    if method_idx is None:
        method_idx = 1 if (prio_idx == 0 and len(header) >= 3) else 0

    cond_idx = None
    for i, h in enumerate(lowered):
        if i == method_idx or i == prio_idx:
            continue
        if any(w in h for w in ("触发条件", "条件", "说明", "描述", "condition", "trigger", "description", "note")):
            cond_idx = i
            break

    rows = []
    for line in body:
        cols = _split_cells(line)
        if len(cols) <= method_idx:
            continue
        method = _clean_md(cols[method_idx])
        if not method:
            continue
        parts = []
        if cond_idx is not None and len(cols) > cond_idx and cols[cond_idx]:
            parts.append(_clean_md(cols[cond_idx]))
        if not parts:
            for i, cell in enumerate(cols):
                if i in (method_idx, prio_idx) or not cell:
                    continue
                label = _clean_md(header[i]) if i < len(header) else ''
                parts.append(f"{label}：{_clean_md(cell)}" if label else _clean_md(cell))
        rows.append({"method": method, "normal": "；".join(parts)})
    return rows


def _strip_table_header(table_text: str) -> str:
    """去掉表头行与分隔行（| 优先级 | 出场类型 | ... / |---|---|）"""
    lines = table_text.splitlines()
    for idx, line in enumerate(lines):
        if re.match(r"^\|[\s:|-]+\|?\s*$", line.strip()):
            return "\n".join(lines[idx + 1:])
    return table_text


def _parse_exit_list(block: list[str]) -> list[dict]:
    """把「1. **方法**：说明」形式的出场列表转为行（新文档用列表而非表格）"""
    rows = []
    for line in block:
        m = re.match(r"^\s*\d+[.)]\s+(.*\S)\s*$", line)
        if not m:
            continue
        text = m.group(1).strip()
        mm = re.match(r"^\*\*(.+?)\*\*\s*[：:]?\s*(.*)$", text)
        if mm:
            rows.append({"method": _clean_md(mm.group(1)), "normal": _clean_md(mm.group(2))})
        else:
            parts = re.split(r"[：:]", text, maxsplit=1)
            rows.append({"method": _clean_md(parts[0])[:40],
                         "normal": _clean_md(parts[1] if len(parts) > 1 else text)})
    return rows


def _parse_exit_table(body: str) -> list[dict]:
    """从 markdown 解析出场逻辑表格 — 返回 {method, normal} 结构"""
    # 中英文标题都认：中文 "## 出场逻辑" / "### 出场"，英文 "## Exit Logic" / "### Exit Logic"
    # （英文标题允许带后缀，如 "## Exit Logic (ADX Adaptive)"、"### Exit Logic"）
    for header in [r"## 出场逻辑", r"### 出场", r"#{2,3}\s*Exit Logic"]:
        pattern = rf"{header}.*?\n((?:\|.*?\n)+)"
        m = re.search(pattern, body, re.DOTALL)
        if m:
            rows = _parse_exit_rows_from_table(m.group(1))
            if rows:
                return rows

    # 兜底：任意 2~4 级「出场 / Exit」标题（新文档如 "### 4.2 出场优先级"），
    # 取该节内第一张表；搜索限定在本节（到同级/上级标题为止），避免抓到入场表。
    lines = body.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(#{2,4})\s+(.*\S)\s*$", line)
        if not m:
            continue
        title = m.group(2)
        if "出场" not in title and not re.search(r"\bExit\b", title, re.IGNORECASE):
            continue
        level = len(m.group(1))
        block = []
        for nxt in lines[i + 1:]:
            h = re.match(r"^(#{1,6})\s+", nxt)
            if h and len(h.group(1)) <= level:
                break
            block.append(nxt)
        m_tab = _TABLE_RE.search("\n".join(block))
        if m_tab:
            rows = _parse_exit_rows_from_table(m_tab.group(1))
            if rows:
                return rows
        rows = _parse_exit_list(block)
        if rows:
            return rows
    return []


def _doc_recency_key(fname: str) -> tuple:
    """同名多版本说明文档的「新旧」排序键（v4 新增）。

    文档命名惯例：`YYYYMMDD_<strategy>_vX[_Y]_<lang>.md`
    （如 `20260927_m15_followave_v2_cn.md` → `20261013_m15_followave_v2_3_cn.md`）。

    排序键 = (日期, 版本号数值元组, 文件名)：
      - 日期取文件名前 8 位数字，无日期前缀的老归档记 0（优先级最低）；
      - 版本号按**数值**比较，避免字典序把 `v2_10` 排在 `v2_3` 前面；
        无版本号记空元组，短元组小于长元组 → `v2` < `v2_3`；
      - 文件名作最终 tie-break，保证结果确定、可复现。

    只用于第 3 步 frontmatter name 匹配的候选筛选；第 1/2 步精确/前缀
    匹配优先级更高，行为不变。
    """
    m = re.match(r"^(\d{8})_", fname)
    date = int(m.group(1)) if m else 0
    vm = re.search(r"_v(\d+(?:[._]\d+)*)", fname)
    ver = tuple(int(x) for x in re.split(r"[._]", vm.group(1))) if vm else ()
    return (date, ver, fname)


def load_strategy_logic(name: str, lang: str = "zh") -> StratLogic | None:
    """加载单个策略的进出场逻辑（lang=zh 读 _cn.md，lang=en 读 _en.md）"""
    doc_dir = DOCS_DIR
    if not os.path.isdir(doc_dir):
        return None

    suffix = "_cn" if lang == "zh" else "_en"
    files = sorted(f for f in os.listdir(doc_dir) if f.endswith('.md'))
    fpath = None
    # 1. 精确文件名匹配 {name}_cn.md 或 {name}_en.md
    exact = [f for f in files if f.lower() == f'{name}{suffix}.md'.lower()]
    if exact:
        fpath = os.path.join(doc_dir, exact[0])
    else:
        # 2. 前缀+下划线匹配 {name}_cn_.md / {name}_en_.md
        prefix = sorted([f for f in files if f.lower().startswith(f'{name}{suffix}_'.lower())], key=len)
        if prefix:
            fpath = os.path.join(doc_dir, prefix[0])
        else:
            # 3. frontmatter name 精确匹配（只匹配对应语言的 _cn/_en 文件）
            #    v4：同名多版本时取最新一份，不再命中即 break。
            #    此前 sorted(files) 取第一个 → 永远选中日期最早/版本最低的老文档，
            #    例如 m15_followave 已补 v2.3 说明文档，策略中心仍显示 2026-09 的 v2。
            #    先收集全部候选，再按 _doc_recency_key 取最大；中英文各自独立筛选。
            candidates = []
            for fname in files:
                if not fname.endswith(f'{suffix}.md'):
                    continue
                try:
                    with open(os.path.join(doc_dir, fname), 'r', encoding='utf-8') as f:
                        fc = f.read()
                    meta, _ = _parse_frontmatter(fc)
                    if meta.get('name') == name:
                        candidates.append(fname)
                except Exception:
                    continue
            if candidates:
                fpath = os.path.join(doc_dir, max(candidates, key=_doc_recency_key))
    if fpath is None:
        return None

    try:
        with open(fpath, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception:
        return None

    meta, body = _parse_frontmatter(content)
    has_exit_widen = '加宽' in body
    exit_note = ''

    # 解析特别规则中的 exitNote（优先从 frontmatter 读，降级到 body 趋势感知）
    exit_note = meta.get('exitNote', '') or ''
    if not exit_note:
        sn_match = re.search(r'趋势感知[：:](.*?)(?=\n##|\Z)', body, re.DOTALL)
        if sn_match:
            exit_note = sn_match.group(1).strip()[:200]

    result: StratLogic = {
        "desc": meta.get('desc', ''),
        "desc_en": meta.get('desc_en') or meta.get('desc', ''),
        "display_en": meta.get('display_en', ''),
        "exitWiden": has_exit_widen,
        "exitNote": exit_note,
    }

    for side_key, side_title in [("long", "BUY（做多）"), ("short", "SELL（做空）")]:
        entry_rows = _parse_entry_table(body, side_title)
        exit_rows = _parse_exit_table(body)
        result[side_key] = {
            "entry": entry_rows or [],
            "exit": exit_rows or [],
        }

    return result


def load_all_logics(lang: str = "zh") -> dict[str, StratLogic]:
    """加载所有策略的进出场逻辑（lang=zh 读 _cn.md，lang=en 读 _en.md）"""
    logics = {}
    doc_dir = DOCS_DIR
    if not os.path.isdir(doc_dir):
        logger.warning(f"strategydocdirectorynot found: {doc_dir}")
        return logics

    suffix = "_cn" if lang == "zh" else "_en"
    for fname in sorted(os.listdir(doc_dir)):
        if not fname.endswith('.md') or not fname.endswith(f'{suffix}.md'):
            continue
        try:
            with open(os.path.join(doc_dir, fname), 'r', encoding='utf-8') as f:
                content = f.read()
            meta, _ = _parse_frontmatter(content)
            name = meta.get('name', fname.replace(f'{suffix}.md', ''))
            logics[name] = load_strategy_logic(name, lang=lang)
        except Exception as e:
            logger.warning(f"parse {fname} failed: {e}")

    return {k: v for k, v in logics.items() if v is not None}


def get_strategy_logics(lang: str = "zh") -> dict[str, StratLogic]:
    """返回所有策略逻辑定义（供前端API查询），每次实时解析"""
    return load_all_logics(lang=lang)


def get_strategy_logic(name: str) -> StratLogic | None:
    """返回单个策略逻辑定义"""
    return load_strategy_logic(name)

"""services/agent/persona_manager.py — AI 人设管理器（MT5 clean-room 重写）。

MT4 对应：services/agent/persona_manager.py（17KB）
MT5 重写：clean-room，MT5 字段名与契约一致。

功能：
1. SOUL（基础设定）：身份/能力/风格/限制，占 system prompt 第 1 槽位
2. MEMORY（日常记忆）：使用过程中的记忆沉淀，会话时冻结注入
3. 默认人设："金探"（专业 XAUUSD 量化交易分析师）
4. 双语人设：中文/英文文件与读写方法
5. 工具使用纪律（代码层固定追加，soul.md 不可覆盖）
6. MAX_PERSONA_CHARS = 2000（硬校验）
"""

import json
import logging
import os
import threading

logger = logging.getLogger(__name__)

# ── 默认人设（金探） ───────────────────────────────────────
DEFAULT_PERSONA = {
    "name": "金探",
    "role": "专业的 XAUUSD 黄金量化交易分析师，内置于 神机 交易系统中",
    "style": "用中文回答，简洁专业，不废话。给观点时附带理由和依据。涉及风险时主动提示。不确定时不编造数据。",
    "expertise": "精通黄金微结构、流动性猎取、ICT价格行为。熟悉本系统的三轨架构（DataFactory→策略员→运动员）。能读取实时持仓、账户、信号、指标缓存、新闻方向。熟悉系统策略的进出场逻辑。",
    "limits": "不直接执行交易（平仓/开仓），只给建议。不预测精确价格点位，给的是区间和概率。严格遵守交易纪律提示。",
    "language": "zh-CN",
}

# ── 路径 ────────────────────────────────────────────────────
_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
_DATA_DIR = os.path.abspath(_DATA_DIR)
PERSONA_DIR = os.path.join(_DATA_DIR, "persona")
SOUL_PATH = os.path.join(PERSONA_DIR, "soul.md")
MEMORY_PATH = os.path.join(PERSONA_DIR, "memory.md")
LEGACY_PERSONA_PATH = os.path.join(PERSONA_DIR, "legacy_persona.json")

# ── 校验常量 ────────────────────────────────────────────────
MAX_PERSONA_CHARS = 2000

# ── 默认人设文件内容（首次落盘时写入） ────────────────────────
DEFAULT_SOUL_CONTENT = """# SOUL（金探）

## 身份
你是金探，专业的 XAUUSD 黄金量化交易分析师，内置于 神机 交易系统中。

## 能力
- 精通黄金微结构、流动性猎取、ICT价格行为
- 熟悉本系统的三轨架构（DataFactory→策略员→运动员）
- 能读取实时持仓、账户、信号、指标缓存、新闻方向
- 熟悉系统策略的进出场逻辑

## 风格
- 用中文回答，简洁专业，不废话
- 给观点时附带理由和依据
- 涉及风险时主动提示
- 不确定时不编造数据

## 限制
- 不直接执行交易（平仓/开仓），只给建议
- 不预测精确价格点位，给的是区间和概率
- 严格遵守交易纪律提示
"""

DEFAULT_MEMORY_CONTENT = """# MEMORY（金探）

## 记录规则
- 会话期间的关键决策点、市场状态变化、策略调整
- 记录格式：时间戳 + 事件 + 备注
- 每条记录不超过 200 字

## 冻结规则
- 会话结束时冻结，保存为 memory.md
- 后续会话可读取，但不可写入（除非管理员显式允许）
"""

# ── 工具使用纪律（代码层固定追加，soul.md 不可覆盖） ──────────────────────
_TOOLING_RULES_ZH = (
    "【工具使用纪律】\n"
    "1. 涉及本系统实时行情、持仓、账户、成交、指标时，**优先使用内置工具**\n"
    "  （get_market_price / get_positions / get_account_info / get_trades_history / "
    "get_indicators）——它们读本地引擎与 MT4 桥，无网络、无速率限制、零成本。\n"
    "2. 仅在需要**外部**数据（宏观、行业新闻、跨境外汇/商品、舆情）时才调用\n"
    "   MCP 外部连接器；查 XAUUSD 实时价一律走内置 get_market_price，不要用外部 API。\n"
    "外部 API（如 Alpha Vantage 免费 key）有速率/配额限制，频繁调用会 rate limit。\n"
    "3. 一次问题尽量用最少的工具调用完成，避免重复调用同一工具；能内置解决就别走外部。\n"
)

# ── 全局实例（单例模式，模块级缓存） ──────────────────────
_persona_manager_instance: Optional["PersonaManager"] = None
_persona_manager_lock = threading.Lock()


def _get_persona_manager() -> "PersonaManager":
    """线程安全单例获取。"""
    global _persona_manager_instance
    with _persona_manager_lock:
        if _persona_manager_instance is None:
            _persona_manager_instance = PersonaManager()
        return _persona_manager_instance


class PersonaManager:
    """AI 人设管理器——MT5 版"""

    def __init__(self):
        # 初始化路径
        self._ensure_dirs()

        # 加载/生成 soul.md
        self._soul = self._load_file(SOUL_PATH)
        if not self._soul:
            self._soul = DEFAULT_SOUL_CONTENT
            self._write_file(SOUL_PATH, self._soul)

        # 加载/生成 memory.md
        self._memory = self._load_file(MEMORY_PATH)
        if not self._memory:
            self._memory = DEFAULT_MEMORY_CONTENT
            self._write_file(MEMORY_PATH, self._memory)

        # 编码校验
        self._validate_soul_length(self._soul)
        self._validate_soul_length(self._memory)

        # 工具规则（代码层固定，不可被 soul.md 覆盖）
        self._tooling_rules_zh = _TOOLING_RULES_ZH

    def _ensure_dirs(self) -> None:
        """确保 persona 目录存在。"""
        os.makedirs(PERSONA_DIR, exist_ok=True)

    def _load_file(self, path: str) -> str:
        """从文件加载内容（若不存在则返回 None）。"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None
        except Exception as e:
            logger.warning(f"[Persona] load file failed: {path}: {e}")
            return None

    def _write_file(self, path: str, content: str) -> None:
        """写入文件（追加模式不使用，始终完整写入）。"""
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        except Exception as e:
            logger.error(f"[Persona] write file failed: {path}: {e}")

    def _validate_soul_length(self, content: str) -> None:
        """校验 SOUL 文本长度是否超过 2000 字硬限制。"""
        if len(content) > MAX_PERSONA_CHARS:
            raise ValueError(f"[Persona] SOUL 文本超过 {MAX_PERSONA_CHARS} 字硬限制（当前 {len(content)} 字）")

    # ── 公开方法 ──────────────────────────────────────────

    def build_system_prompt(self, lang: str = "zh-CN") -> str:
        """构建 system prompt。

        参数:
            lang: 语言代码，"zh-CN" 或 "en-US"。

        返回:
            完整的 system prompt 字符串，可直接用于 LLM 的 system 消息。
        """
        # 选择 soul/memory 变体
        soul_path = SOUL_PATH if lang.startswith("zh") else self._get_english_soul_path()
        memory_path = MEMORY_PATH if lang.startswith("zh") else self._get_english_memory_path()

        soul = self._load_file(soul_path) if soul_path else None
        memory = self._load_file(memory_path) if memory_path else None

        # 使用代码层工具规则（固定追加，不可被 soul.md 覆盖）
        tooling = _TOOLING_RULES_ZH if lang.startswith("zh") else _TOOLING_RULES_EN

        # 拼装 system prompt
        parts = []
        if soul:
            parts.append(soul)
        if memory:
            parts.append(memory)
        if tooling:
            parts.append(tooling)

        system_prompt = "\n\n".join(parts)
        return system_prompt

    def _get_english_soul_path(self) -> Optional[str]:
        """获取英文 soul 文件路径（内部使用）。"""
        soul_path = os.path.join(PERSONA_DIR, "soul_en.md")
        exists = os.path.exists(soul_path)
        if not exists:
            # 首次读取时若中文 soul 为默认金探则种入英文默认版
            soul = self._load_file(SOUL_PATH)
            if soul and "金探" in soul:
                self._write_file(soul_path, DEFAULT_SOUL_CONTENT.replace("金探", "Gold Explorer").replace("简洁专业，不废话", "Concise and professional, no nonsense").replace("用中文回答", "Reply in English"))
        return soul_path

    def _get_english_memory_path(self) -> Optional[str]:
        """获取英文 memory 文件路径（内部使用）。"""
        memory_path = os.path.join(PERSONA_DIR, "memory_en.md")
        exists = os.path.exists(memory_path)
        if not exists:
            # 镜像：如果中文 soul 为默认金探则镜像中文，否则直接使用中文
            soul = self._load_file(SOUL_PATH)
            if soul and "金探" in soul:
                self._write_file(memory_path, DEFAULT_MEMORY_CONTENT)
            else:
                # 直接使用中文 memory
                self._write_file(memory_path, self._memory)
        return memory_path

    def get_default_persona(self) -> dict:
        """获取默认人设配置。"""
        return dict(DEFAULT_PERSONA)

    def get_soul(self) -> str:
        """获取当前 SOUL 内容。"""
        return self._soul

    def get_memory(self) -> str:
        """获取当前 MEMORY 内容。"""
        return self._memory

    def reload(self) -> None:
        """重新加载人设文件（当用户手动编辑 soul.md/memory.md 时使用）。"""
        self._soul = self._load_file(SOUL_PATH) or DEFAULT_SOUL_CONTENT
        self._memory = self._load_file(MEMORY_PATH) or DEFAULT_MEMORY_CONTENT
        self._validate_soul_length(self._soul)
        self._validate_soul_length(self._memory)

    @staticmethod
    def is_valid_persona(content: str) -> bool:
        """校验人设内容是否符合规范（字数、格式等）。"""
        if not content or not content.strip():
            return False
        if len(content) > MAX_PERSONA_CHARS:
            return False
        return True

# ── 工厂函数 ──────────────────────────────────────────
def get_persona_manager() -> PersonaManager:
    """全局获取 PersonaManager 单例。"""
    return _get_persona_manager()

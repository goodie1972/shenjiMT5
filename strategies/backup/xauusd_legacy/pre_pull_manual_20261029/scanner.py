"""
strategyauto扫描器 — 从 strategies/ 目录auto发现所有strategy类
不需要manual维护 STRATEGY_MAP  and 注册表
"""

import importlib
import os
import sys
import logging
import threading
import time

logger = logging.getLogger(__name__)

SCANNER_VERSION = "v5"
SCANNER_CHANGELOG = [
    {"version": "v5", "date": "2026-10-22",
     "desc": "导入失败的模块不再被永久负缓存：缓存命中但存在失败文件时，每 5s 允许一次重扫重试；"
             "失败告警按（文件, mtime）去重，修复策略热添加后 Unknown strategy 持续刷屏/必须重启的问题"},
    {"version": "v4", "date": "2026-09-30",
     "desc": "缓存加线程锁（RLock）：scan_strategies/scan_strategy_metadata/clear_cache 互斥，"
             "消除双缓存共享 _dir_signature 的检查-设置竞态与 importlib.reload 非线程安全窗口（审计 M-4）"},
    {"version": "v3", "date": "2026-09-30",
     "desc": "缓存绑定目录签名（文件名+mtime）：strategies/ 增删改自动失效重扫，"
             "修复手动移文件后 API 返回幽灵条目、策略中心不刷新的根因"},
    {"version": "v2", "date": "2026-09-12",
     "desc": "scan_strategy_metadata 增加 version/label 字段：label={name} v{STRATEGY_VERSION}，"
             "策略中心/持仓/成交显示统一带版本号，同策略不同版本可区分"},
    {"version": "v1", "date": "2026-08",
     "desc": "初始版本：从 strategies/ 目录自动发现策略类与元数据"},
]

_STRATEGIES_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_STRATEGIES_DIR)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

_strategy_cache = None
_strategy_meta_cache = None
_dir_signature = None  # 目录签名：缓存必须绑定依赖数据状态，否则是脏缓存

# 缓存锁（RLock：clear_cache 可被同线程嵌套调用，如 _reboot_engine 内）
# 保护「签名检查→重扫→写回」的原子性，并串行化 importlib.reload（其非线程安全）
_cache_lock = threading.RLock()

# 导入失败的模块：{文件名: 失败时的 mtime}。
# 失败结果若随缓存一起被永久固定，文件修复后（mtime 未变，如 copy2 保留时间戳）
# 仍会一直 Unknown strategy，只能重启进程；故失败存在时按间隔重试。
_import_failures: dict[str, float] = {}
_last_scan_monotonic: float = 0.0
_IMPORT_RETRY_SECONDS = 5.0

_EXCLUDED_FILES = {"__init__.py", "base.py", "scanner.py"}


def _calc_dir_signature():
    """计算 strategies/ 目录签名（文件名+mtime 列表）。

    目录发生任何增删改（包括手动移动文件到 backup/）都会改变签名，
    下次查询自动触发重扫。成本 ~0.2ms，远低于全量重扫的几十 ms。
    """
    try:
        sig = []
        for f in sorted(os.listdir(_STRATEGIES_DIR)):
            if not f.endswith(".py") or f in _EXCLUDED_FILES:
                continue
            p = os.path.join(_STRATEGIES_DIR, f)
            try:
                sig.append((f, os.path.getmtime(p)))
            except OSError:
                sig.append((f, 0))
        return tuple(sig)
    except OSError:
        return None  # 目录不可读：签名视为未变，保持缓存（不因瞬时错误清空）


def _module_doc_first_line(mod) -> str:
    doc = (mod.__doc__ or "").strip()
    if doc:
        first_line = doc.split("\n")[0].strip().strip("= ")
        return first_line
    return ""


def _versioned_label(name: str, version: str) -> str:
    """统一显示标签 =「name v{N}」。

    STRATEGY_VERSION 有的带 v 前缀（v1.5）有的不带，此处归一，
    避免出现「vv1.5」双 v。无版本声明时回退裸名。
    """
    if not version:
        return name
    v = version.strip()
    if not (v.startswith("v") or v.startswith("V")):
        v = f"v{v}"
    return f"{name} {v}"




def _cache_reusable(cache, sig, label: str) -> bool:
    """缓存是否可复用；有导入失败时按 _IMPORT_RETRY_SECONDS 放行一次重扫"""
    if cache is None:
        return False
    if sig != _dir_signature:
        logger.info(f"[Scan] strategies/ 目录已变化，自动失效{label}缓存并重扫")
        return False
    if _import_failures and time.monotonic() - _last_scan_monotonic >= _IMPORT_RETRY_SECONDS:
        logger.info(f"[Scan] {len(_import_failures)} 个模块上次导入失败，重试{label}扫描")
        return False
    return True


def _note_import_failure(failed: dict, sig_map: dict, f: str, mod_name: str, err: Exception):
    """记录失败；仅首次失败或文件 mtime 变化时告警，避免每 5s 刷屏"""
    mtime = sig_map.get(f, 0.0)
    failed[f] = mtime
    if _import_failures.get(f) != mtime:
        logger.warning(f"[Scan] load {mod_name} failed: {err}")


def _scan_strategies_unlocked():
    """return {name: class} — 所有strategy类 映射（内部实现，调用方须持 _cache_lock）"""
    global _strategy_cache, _dir_signature, _import_failures, _last_scan_monotonic
    sig = _calc_dir_signature()
    if _cache_reusable(_strategy_cache, sig, "策略"):
        return _strategy_cache
    sig_map = dict(sig or ())

    from strategies.base import BaseStrategy
    result = {}
    failed = {}

    for f in sorted(os.listdir(_STRATEGIES_DIR)):
        if not f.endswith(".py") or f in _EXCLUDED_FILES:
            continue
        mod_name = f"strategies.{f[:-3]}"
        try:
            mod = importlib.import_module(mod_name)
            importlib.reload(mod)
        except Exception as e:
            _note_import_failure(failed, sig_map, f, mod_name, e)
            continue

        for attr_name in dir(mod):
            cls = getattr(mod, attr_name)
            if (isinstance(cls, type) and issubclass(cls, BaseStrategy)
                    and cls is not BaseStrategy):
                name = getattr(cls, "name", None)
                if name:
                    if name in result:
                        logger.warning(f"[Scan] Duplicate strategy name '{name}' in {mod_name}; skipping {cls.__name__}")
                    else:
                        result[name] = cls
                    break

    _strategy_cache = result
    _dir_signature = sig
    _import_failures = failed
    _last_scan_monotonic = time.monotonic()
    return result


def _scan_strategy_metadata_unlocked():
    """return {name: dict} — 所有strategy 元data（内部实现，调用方须持 _cache_lock）"""
    global _strategy_meta_cache, _dir_signature, _import_failures, _last_scan_monotonic
    sig = _calc_dir_signature()
    if _cache_reusable(_strategy_meta_cache, sig, "元数据"):
        return _strategy_meta_cache
    sig_map = dict(sig or ())

    from strategies.base import BaseStrategy
    result = {}
    failed = {}

    for f in sorted(os.listdir(_STRATEGIES_DIR)):
        if not f.endswith(".py") or f in _EXCLUDED_FILES:
            continue
        mod_name = f"strategies.{f[:-3]}"
        try:
            mod = importlib.import_module(mod_name)
            importlib.reload(mod)
        except Exception as e:
            _note_import_failure(failed, sig_map, f, mod_name, e)
            continue

        for attr_name in dir(mod):
            cls = getattr(mod, attr_name)
            if (isinstance(cls, type) and issubclass(cls, BaseStrategy)
                    and cls is not BaseStrategy):
                name = getattr(cls, "name", None)
                if not name:
                    continue

                module_magic = getattr(mod, "STRATEGY_MAGIC", None)
                module_version = getattr(mod, "STRATEGY_VERSION", "")
                display = _module_doc_first_line(mod)
                if not display:
                    display = (cls.__doc__ or name).strip()

                result[name] = {
                    "id": name,
                    "name": name,
                    "version": module_version,
                    "label": _versioned_label(name, module_version),
                    "display": display,
                    "file": f,
                    "default_magic": module_magic,
                    "default_timeframe": getattr(cls, "default_timeframe", "M30"),
                    "module": mod_name,
                }
                break

    _strategy_meta_cache = result
    _dir_signature = sig
    _import_failures = failed
    _last_scan_monotonic = time.monotonic()
    return result


def _clear_cache_unlocked():
    global _strategy_cache, _strategy_meta_cache, _dir_signature
    global _import_failures, _last_scan_monotonic
    _strategy_cache = None
    _strategy_meta_cache = None
    _dir_signature = None
    _import_failures = {}
    _last_scan_monotonic = 0.0


# ── 带锁公开入口（审计 M-4：签名检查→重扫→写回须原子，防双缓存互踩）──
# RLock 可重入：_reboot_engine 等同线程内 clear_cache→scan 组合调用不会死锁。

def scan_strategies():
    """return {name: class} — 所有strategy类 映射（线程安全入口）"""
    with _cache_lock:
        return _scan_strategies_unlocked()


def scan_strategy_metadata():
    """return {name: dict} — 所有strategy 元data（线程安全入口）"""
    with _cache_lock:
        return _scan_strategy_metadata_unlocked()


def clear_cache():
    with _cache_lock:
        _clear_cache_unlocked()

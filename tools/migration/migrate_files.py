# -*- coding: utf-8 -*-
"""xauusd → shenjiMT5 策略文件 / 文档 / 备份 迁移。可重复执行（已存在且内容相同则跳过）。"""
import hashlib
import shutil
from pathlib import Path

BASE = Path(r"D:\backup\BaoBao\PythonProgram")
OLD = BASE / "xauusd" / "strategies"
NEW = BASE / "shenjiMT5" / "strategies"

# 两个项目各自实现、保留新库版本的公共文件
KEEP_NEW = {"__init__.py", "base.py", "scanner.py"}
stats = {"py": 0, "docs": 0, "backup": 0, "refdocs": 0, "skipped": 0}


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


def copy_if_new(src, dst, counter):
    if dst.exists():
        if md5(src) == md5(dst):
            stats["skipped"] += 1
            return
        # 同名不同内容：新库为准，老库加 _xauusd 后缀归档
        dst = dst.with_name(dst.stem + "_xauusd" + dst.suffix)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    stats[counter] += 1
    print(f"  {counter}: {src.name} -> {dst.relative_to(NEW.parent)}")


print("=== 1. 活跃策略 .py ===")
for f in sorted(OLD.glob("*.py")):
    if f.name in KEEP_NEW:
        stats["skipped"] += 1
        continue
    copy_if_new(f, NEW / f.name, "py")

# 老库的其他核心 mixin（非 .py 主策略，如 .bak）
for f in sorted(OLD.glob("*.py.bak*")):
    dst = NEW / "backup" / "xauusd_legacy" / f.name
    copy_if_new(f, dst, "backup")

print("=== 2. 双语策略文档 → docs/strategies/ ===")
DOCS_SRC = OLD / "docs" / "strategies"
DOCS_DST = NEW / "docs" / "strategies"
DOCS_DST.mkdir(parents=True, exist_ok=True)
for f in sorted(DOCS_SRC.glob("*.md")):
    copy_if_new(f, DOCS_DST / f.name, "docs")

print("=== 3. backup 策略（61 + 3 个子目录）===")
BKP_SRC = OLD / "backup"
BKP_DST = NEW / "backup" / "xauusd_legacy"
BKP_DST.mkdir(parents=True, exist_ok=True)
for f in sorted(BKP_SRC.glob("*.py")):
    copy_if_new(f, BKP_DST / f.name, "backup")
for sub in sorted(BKP_SRC.iterdir()):
    if sub.is_dir() and sub.name != "__pycache__":
        for f in sorted(sub.rglob("*.py")):
            rel = f.relative_to(BKP_SRC)
            copy_if_new(f, BKP_DST / rel, "backup")

print("=== 4. 策略版本管理/开发规范文档 ===")
REF = ["STRATEGY_VERSIONING.md", "STRATEGY_DEVELOPMENT_STANDARDS.md", "strategy_manual.md"]
for name in REF:
    src = OLD / name
    if src.exists():
        copy_if_new(src, NEW / "docs" / name, "refdocs")

print("=== 5. v4 解析器（策略说明悬停窗依赖）===")
src_logic = BASE / "xauusd" / "dashboard" / "backend" / "strategy_logics.py"
dst_logic = NEW / "dashboard" / "strategy_logics.py"
copy_if_new(src_logic, dst_logic, "refdocs")

print("=== SUMMARY ===")
for k, v in stats.items():
    print(f"  {k}: {v}")

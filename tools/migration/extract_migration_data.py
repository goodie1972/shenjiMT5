# -*- coding: utf-8 -*-
"""迁移前数据提取：把 xauusd 的版本表/trades magic 分布/shenji 现有 magic
导出为 JSON，供构建 magic 对照表与策略注册表使用。只读，不修改任何库。"""
import json
import sqlite3
from pathlib import Path

BASE = Path(r"D:\backup\BaoBao\PythonProgram")
OLD_DB = BASE / "xauusd" / "data" / "market_data.db"
NEW_DB = BASE / "shenjiMT5" / "data" / "market_data.db"
OUT = BASE / "shenjiMT5" / "tmp" / "migration_data.json"


def rows(con, sql):
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(sql).fetchall()]


out = {}

# 1. xauusd strategy_versions 全量
con = sqlite3.connect(f"file:{OLD_DB}?mode=ro", uri=True)
out["old_strategy_versions"] = rows(
    con, "SELECT strategy_name, magic, version, date, description FROM strategy_versions ORDER BY magic, date")
# 2. xauusd trades 按 (strategy, magic) 分布 + 时间范围
out["old_trades_groups"] = rows(con, """
    SELECT strategy, magic, COUNT(*) n,
           MIN(open_time) first_open, MAX(close_time) last_close,
           ROUND(SUM(pnl),2) total_pnl
    FROM trades WHERE close_time IS NOT NULL
    GROUP BY strategy, magic ORDER BY n DESC""")
# 3. xauusd signals 按 (strategy, magic)
out["old_signals_groups"] = rows(con, """
    SELECT strategy, magic, COUNT(*) n FROM signals GROUP BY strategy, magic ORDER BY n DESC""")
# 4. 所有表名 + 列 + 行数（用于迁移决策）
tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
out["old_tables"] = {}
for t in tables:
    cols = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
    n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    out["old_tables"][t] = {"rows": n, "cols": cols}
con.close()

# 5. shenji 现有 strategies / magic / 表结构
con = sqlite3.connect(f"file:{NEW_DB}?mode=ro", uri=True)
out["new_trades_groups"] = rows(con, "SELECT strategy, magic, COUNT(*) n FROM trades GROUP BY strategy, magic")
out["new_tables"] = {}
tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
for t in tables:
    cols = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
    n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    out["new_tables"][t] = {"rows": n, "cols": cols}
con.close()

OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(f"written: {OUT}")
print(f"old strategy_versions: {len(out['old_strategy_versions'])}")
print(f"old trades groups: {len(out['old_trades_groups'])}")
print(f"old signals groups: {len(out['old_signals_groups'])}")
print(f"new trades groups: {len(out['new_trades_groups'])}")

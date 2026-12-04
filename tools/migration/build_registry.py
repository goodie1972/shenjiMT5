# -*- coding: utf-8 -*-
"""构建统一策略档案注册表 data/strategy_registry.json。

以 magic 为唯一键，合并：老库 strategy_versions + 迁移后 trades/signals 统计 +
策略 .py / 双语文档 / backup 路径 + 在线状态（runtime_config.strategy_pool）。
冲突 magic（新库现有号）：新策略用原号，老策略 magic_label = "<magic>a"，
并在 name 上标注 (旧)，注册表用 registry_key 区分。
"""
import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(r"D:\backup\BaoBao\PythonProgram")
NEW = BASE / "shenjiMT5"
NEW_DB = NEW / "data" / "market_data.db"
OLD = BASE / "xauusd"
REG_PATH = NEW / "data" / "strategy_registry.json"
POOL_PATH = NEW / "data" / "runtime_config.json"

CONFLICT_MAGICS = {661401, 661402, 661701, 661901}

con = sqlite3.connect(f"file:{NEW_DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

# 1. 版本表（老库迁移来）
versions = defaultdict(list)
for r in con.execute("SELECT strategy_name,magic,version,date,description,source FROM strategy_versions ORDER BY date"):
    versions[int(r["magic"])].append(dict(r))

# 2. 成交统计（按 magic + 策略名）
trade_stats = {}
for r in con.execute("""SELECT magic, strategy, COUNT(*) n, ROUND(SUM(pnl),2) pnl,
    ROUND(100.0*SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END)/COUNT(*),1) win,
    MIN(open_ts) first_ts, MAX(open_ts) last_ts
    FROM trades WHERE pnl IS NOT NULL GROUP BY magic, strategy"""):
    trade_stats[(int(r["magic"]), r["strategy"])] = dict(r)

sig_counts = {}
for r in con.execute("SELECT magic, COUNT(*) n FROM signals GROUP BY magic"):
    sig_counts[int(r["magic"])] = r["n"]
con.close()

# 3. 在线策略池
pool = {}
if POOL_PATH.exists():
    cfg = json.loads(POOL_PATH.read_text(encoding="utf-8"))
    pool = cfg.get("strategy_pool", {})

# 4. 文件路径索引
strat_dir = NEW / "strategies"
docs_dir = strat_dir / "docs" / "strategies"
backup_dir = strat_dir / "backup" / "xauusd_legacy"
py_files = {p.stem: p for p in strat_dir.glob("*.py") if not p.name.startswith(("__", "base", "scanner"))}
docs_by_name = defaultdict(list)
for p in docs_dir.glob("*.md"):
    docs_by_name[p.name.replace("_cn.md", "").replace("_en.md", "")].append(p.name)
backup_files = [p.name for p in backup_dir.rglob("*.py")]

# 5. 构建 registry：key = "magic" 或 "magic_a"（冲突老策略）
registry = {}
all_magics = set(versions) | {m for m, _ in trade_stats} | set(sig_counts) | \
             {int(v.get("magic", 0)) for v in pool.values() if v.get("magic")}

for magic in sorted(all_magics):
    if magic <= 0:
        continue
    # 该 magic 下所有策略名
    names = {s for (m, s) in trade_stats if m == magic}
    vs = versions.get(magic, [])
    for v in vs:
        names.add(v["strategy_name"])
    for pname, pcfg in pool.items():
        if int(pcfg.get("magic", 0)) == magic:
            names.add(pname)

    # 分组：新策略（不带(旧)） vs 老策略（带(旧)）
    new_names = {n for n in names if not n.endswith("(旧)")}
    old_names = {n for n in names if n.endswith("(旧)")}

    def make_entry(ns, is_legacy):
        primary = sorted(ns)[0] if ns else ""
        clean = primary.replace("(旧)", "")
        key = f"{magic}a" if is_legacy else str(magic)
        label = f"{magic}a" if is_legacy else str(magic)
        # 统计汇总
        st = [v for (m, s), v in trade_stats.items() if m == magic and (s.endswith("(旧)") == is_legacy)]
        n_trades = sum(x["n"] for x in st)
        total_pnl = round(sum(x["pnl"] or 0 for x in st), 2)
        wins = sum(x["n"] * (x["win"] or 0) / 100 for x in st)
        win_rate = round(wins / n_trades * 100, 1) if n_trades else 0
        first_ts = min((x["first_ts"] for x in st if x["first_ts"]), default=None)
        last_ts = max((x["last_ts"] for x in st if x["last_ts"]), default=None)
        # 在线状态：必须按 magic 精确匹配实际策略池（ historical 同号/同名前缀不可误判为在线 ）
        pool_magics = {int(cfg.get("magic") or 0) for cfg in pool.values()}
        online = (not is_legacy) and (int(magic) in pool_magics)
        # 文件路径
        py = [f.name for f in py_files.values() if clean.lower().replace("_", "") in f.stem.lower().replace("_", "")]
        docs = docs_by_name.get(clean, [])
        bk = [f for f in backup_files if clean.lower().replace("_", "") in f.lower().replace("_", "")]
        return {
            "registry_key": key,
            "magic": magic,
            "magic_label": label,
            "name": clean,
            "name_display": f"{clean}(旧)" if is_legacy else clean,
            "source": "xauusd" if is_legacy else ("shenji" if online else "xauusd"),
            "status": "online" if online else "backup",
            "is_legacy": is_legacy,
            "versions": sorted({v["version"] for v in vs}),
            "files": {"strategy_py": py[:5], "docs": sorted(docs)[:20], "backup_count": len(bk)},
            "stats": {
                "trades": n_trades, "total_pnl": total_pnl, "win_rate": win_rate,
                "signals": sig_counts.get(magic, 0),
                "first_trade": datetime.fromtimestamp(first_ts, tz=timezone.utc).strftime("%Y-%m-%d") if first_ts else None,
                "last_trade": datetime.fromtimestamp(last_ts, tz=timezone.utc).strftime("%Y-%m-%d") if last_ts else None,
            },
        }

    if new_names:
        e = make_entry(new_names, False)
        registry[e["registry_key"]] = e
    if old_names:
        e = make_entry(old_names, True)
        registry[e["registry_key"]] = e

out = {
    "version": 1,
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "description": "策略终身档案：magic 为唯一键，含在线/备份状态、程序/文档/备份路径、历史运行统计。冲突号老策略加 a 后缀。",
    "conflict_policy": {str(m): f"{m}a (旧库 xauusd 同号策略)" for m in CONFLICT_MAGICS},
    "total": len(registry),
    "strategies": registry,
}
REG_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"written: {REG_PATH}")
print(f"total strategies: {len(registry)}")
print(f"online: {sum(1 for e in registry.values() if e['status']=='online')}")
print(f"legacy(a): {sum(1 for e in registry.values() if e['is_legacy'])}")
print("=== conflict magics ===")
for m in sorted(CONFLICT_MAGICS):
    for key in (str(m), f"{m}a"):
        if key in registry:
            e = registry[key]
            print(f"  {key}: {e['name_display']} status={e['status']} trades={e['stats']['trades']}")

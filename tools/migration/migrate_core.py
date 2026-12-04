# -*- coding: utf-8 -*-
"""xauusd → shenjiMT5 核心数据迁移（策略档案 + 成交 + 信号 + 版本表）。

设计纪律：
- 以新库(shenji)为准：表结构不动，新库现有 magic 661401/661402/661701/661901 归属不变。
- 冲突 magic：老库同号策略在注册表用 magic_label = "<magic>a"（如 661401a），
  成交/信号行的 strategy 字段追加 legacy 标记，前端可据此区分新旧。
- 老库 UTC+8 本地时间字符串 → 新库 UTC 秒（减 8h）。
- 老库 signals.id 与 signals 表名冲突 → 迁移时 id 偏移 +1000000。
- 老库 trades 的 swap/commission/context_json/signal_id 等新库没有的列，
  存进 legacy_trades_detail 旁路表，主表保持契约不变。
- 可重复执行：按 source_magic/ticket 去重，已迁移的行跳过。
"""
import json
import sqlite3
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(r"D:\backup\BaoBao\PythonProgram")
OLD = BASE / "xauusd"
NEW = BASE / "shenjiMT5"
OLD_DB = OLD / "data" / "market_data.db"
NEW_DB = NEW / "data" / "market_data.db"
REG_PATH = NEW / "data" / "strategy_registry.json"

LOCAL_TZ = timezone(timedelta(hours=8))
# 冲突 magic：新库现有号，老库同号记录加 a
CONFLICT_MAGICS = {661401, 661402, 661701, 661901}
ID_OFFSET = 1_000_000


def local_str_to_utc(s):
    """老库 'YYYY-MM-DD HH:MM:SS' (UTC+8) → UTC 秒 int。"""
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S"):
        try:
            dt = datetime.strptime(str(s).strip(), fmt).replace(tzinfo=LOCAL_TZ)
            return int(dt.timestamp())
        except ValueError:
            continue
    return None


def resolve_name(strategy, magic):
    """把 magic_xxx / 空名 兜底值解析为真实策略名（按 magic 查版本表映射）。"""
    name = (strategy or "").strip()
    if name and not name.startswith("magic_") and name not in ("unknown", "0"):
        return name
    return None  # 交给版本号表兜底


def main():
    old = sqlite3.connect(f"file:{OLD_DB}?mode=ro", uri=True)
    old.row_factory = sqlite3.Row
    new = sqlite3.connect(str(NEW_DB))
    new.row_factory = sqlite3.Row

    stats = {"trades": 0, "signals": 0, "versions": 0, "detail": 0, "skipped": 0}

    # ── 0. 建辅助表 ─────────────────────────────────────────
    new.execute("""CREATE TABLE IF NOT EXISTS strategy_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        strategy_name TEXT NOT NULL, magic INTEGER NOT NULL, version TEXT NOT NULL,
        date TEXT NOT NULL, description TEXT NOT NULL,
        source TEXT DEFAULT 'shenji', created_at TEXT DEFAULT (datetime('now','localtime')))""")
    new.execute("""CREATE TABLE IF NOT EXISTS legacy_trades_detail (
        ticket TEXT PRIMARY KEY, symbol TEXT, order_type TEXT, swap REAL, commission REAL,
        stop_loss REAL, take_profit REAL, indicator_snapshot TEXT,
        signal_id INTEGER, context_json TEXT, context_quality INTEGER,
        created_at TEXT, source TEXT DEFAULT 'xauusd')""")
    new.execute("""CREATE TABLE IF NOT EXISTS migration_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, item TEXT, detail TEXT)""")
    new.commit()

    # magic → 版本表里的规范策略名（老库 version 表为准）
    ver_name = {}
    for r in old.execute("SELECT magic, strategy_name, version, date FROM strategy_versions ORDER BY date"):
        ver_name[int(r["magic"])] = (r["strategy_name"], r["version"])
    # trades 里高频真实名称兜底
    name_votes = {}
    for r in old.execute("SELECT magic, strategy, COUNT(*) n FROM trades GROUP BY magic, strategy ORDER BY n"):
        nm = resolve_name(r["strategy"], r["magic"])
        if nm:
            name_votes[int(r["magic"])] = nm  # ORDER BY n ASC → 最大的最后覆盖

    def canonical_name(strategy, magic):
        nm = resolve_name(strategy, magic)
        if nm:
            return nm
        if magic in name_votes:
            return name_votes[magic]
        if magic in ver_name:
            return ver_name[magic][0]
        return f"unknown_{magic}"

    # ── 1. strategy_versions 迁移 ────────────────────────────
    for r in old.execute("SELECT * FROM strategy_versions"):
        exists = new.execute(
            "SELECT 1 FROM strategy_versions WHERE magic=? AND version=? AND strategy_name=? AND source='xauusd'",
            (r["magic"], r["version"], r["strategy_name"])).fetchone()
        if exists:
            stats["skipped"] += 1
            continue
        new.execute("""INSERT INTO strategy_versions
            (strategy_name,magic,version,date,description,source,created_at)
            VALUES(?,?,?,?,?,'xauusd',?)""",
            (r["strategy_name"], r["magic"], r["version"], r["date"],
             r["description"], r["created_at"]))
        stats["versions"] += 1
    new.commit()

    # ── 2. trades 迁移 ───────────────────────────────────────
    for r in old.execute("SELECT * FROM trades"):
        ticket = str(r["ticket"])
        if not ticket.isdigit():
            stats["skipped"] += 1
            continue
        tk = int(ticket)
        if new.execute("SELECT 1 FROM trades WHERE position_ticket=?", (tk,)).fetchone():
            stats["skipped"] += 1
            continue
        magic = int(r["magic"] or 0)
        nm = canonical_name(r["strategy"], magic)
        # 冲突号 + 老库来源 → 策略名加 (旧) 后缀，注册表 magic_label 加 a
        if magic in CONFLICT_MAGICS:
            nm = f"{nm}(旧)"
        # order_type → direction
        ot = (r["order_type"] or "").upper()
        direction = "SELL" if "SELL" in ot else "BUY"
        open_ts = local_str_to_utc(r["open_time"])
        close_ts = local_str_to_utc(r["close_time"])
        hold = r["hold_seconds"] or 0
        # 老库 777xxx 系列有 15 笔脏数据：open_time 列比 close_time 晚几小时，
        # 但 hold_seconds 是正确正值。用 close_ts - hold_seconds 重建开仓时间。
        if close_ts and open_ts and hold > 0 and close_ts < open_ts:
            open_ts = close_ts - hold
        new.execute("""INSERT INTO trades
            (position_ticket,strategy,magic,direction,volume,entry_price,exit_price,
             sl,tp,pnl,open_ts,close_ts,hold_seconds,exit_reason,mode,pnl_source)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (tk, nm, magic, direction, r["volume"], r["entry_price"], r["exit_price"],
             r["stop_loss"], r["take_profit"], r["pnl"],
             open_ts, close_ts, hold, r["exit_reason"] or "", r["mode"] or "live", "migrated_xauusd"))
        new.execute("""INSERT OR IGNORE INTO legacy_trades_detail
            (ticket,symbol,order_type,swap,commission,stop_loss,take_profit,
             indicator_snapshot,signal_id,context_json,context_quality,created_at,source)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'xauusd')""",
            (ticket, r["symbol"], r["order_type"], r["swap"], r["commission"],
             r["stop_loss"], r["take_profit"], r["indicator_snapshot"] or "",
             r["signal_id"], r["context_json"] or "", r["context_quality"], r["created_at"]))
        stats["trades"] += 1
        stats["detail"] += 1
    new.commit()

    # ── 3. signals 迁移 ──────────────────────────────────────
    for r in old.execute("SELECT * FROM signals"):
        sid = int(r["id"]) + ID_OFFSET
        if new.execute("SELECT 1 FROM signals WHERE id=?", (sid,)).fetchone():
            stats["skipped"] += 1
            continue
        magic = int(r["magic"] or 0)
        nm = canonical_name(r["strategy"], magic)
        if magic in CONFLICT_MAGICS:
            nm = f"{nm}(旧)"
        sig = (r["signal"] or "").upper()
        direction = "SELL" if "SELL" in sig else "BUY"
        new.execute("""INSERT INTO signals
            (id,strategy,magic,timeframe,direction,status,position_ticket,
             score_long,score_short,factors_long,factors_short,indicator_values,confidence,
             created_ts,closed_ts,exit_reason,exit_pnl)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (sid, nm, magic, r["timeframe"] or "M30", direction,
             r["status"] or "closed", int(r["ticket"]) if str(r["ticket"] or "").isdigit() else None,
             r["score_long"] or 0, r["score_short"] or 0,
             r["factors_long"] or "[]", r["factors_short"] or "[]",
             r["indicator_values"] or "{}", r["confidence"],
             local_str_to_utc(r["timestamp"]),
             local_str_to_utc(r["close_time"]), r["exit_reason"] or "", r["exit_pnl"] or 0))
        stats["signals"] += 1
    new.commit()

    # ── 4. 迁移日志 ──────────────────────────────────────────
    new.execute("INSERT INTO migration_log(ts,item,detail) VALUES(datetime('now'),?,?)",
                ("xauusd->shenji", json.dumps(stats, ensure_ascii=False)))
    new.commit()

    # 计数校验
    print("=== MIGRATION STATS ===")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print("=== NEW TABLE COUNTS ===")
    for t in ("trades", "signals", "strategy_versions", "legacy_trades_detail"):
        print(f"  {t}: {new.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]}")

    old.close()
    new.close()
    return stats


if __name__ == "__main__":
    main()

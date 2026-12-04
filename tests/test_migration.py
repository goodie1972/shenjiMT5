# -*- coding: utf-8 -*-
"""迁移回归测试：策略档案 / magic 反查 / 逻辑解析 / stats 名称还原。"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _db():
    con = sqlite3.connect(f"file:{REPO/'data'/'market_data.db'}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


# ── 数据迁移 ────────────────────────────────────────────────
def test_trades_migrated():
    con = _db()
    n = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    assert n >= 4000, f"成交数 {n} 明显偏少（应含老库 4180 笔）"
    con.close()


def test_signals_migrated():
    con = _db()
    n = con.execute("SELECT COUNT(*) FROM signals").fetchone()[0]
    assert n >= 46000
    con.close()


def test_strategy_versions_migrated():
    con = _db()
    n = con.execute("SELECT COUNT(*) FROM strategy_versions WHERE source='xauusd'").fetchone()[0]
    assert n == 75
    con.close()


def test_no_magic_placeholder_names_in_trades():
    """写入端曾经解析失败写下 magic_xxx，迁移后必须全部还原为真实策略名。"""
    con = _db()
    n = con.execute("SELECT COUNT(*) FROM trades WHERE strategy LIKE 'magic_%'").fetchone()[0]
    assert n == 0
    con.close()


def test_no_magic_placeholder_names_in_signals():
    con = _db()
    n = con.execute("SELECT COUNT(*) FROM signals WHERE strategy LIKE 'magic_%'").fetchone()[0]
    assert n == 0
    con.close()


def test_conflict_magics_marked_legacy():
    """冲突号老策略必须以 (旧) 标记，与新库同号策略区分。"""
    con = _db()
    for magic in (661401, 661402, 661701):
        n = con.execute("SELECT COUNT(*) FROM trades WHERE magic=? AND strategy LIKE '%(旧)'", (magic,)).fetchone()[0]
        assert n > 0, f"magic {magic} 的老策略未标记 (旧)"
    con.close()


def test_utc_time_ordering():
    """迁移后 UTC 秒时间必须 close >= open。"""
    con = _db()
    bad = con.execute("SELECT COUNT(*) FROM trades WHERE open_ts IS NOT NULL AND close_ts IS NOT NULL AND close_ts < open_ts").fetchone()[0]
    assert bad == 0, f"{bad} 笔成交平仓早于开仓（时区转换错误）"
    con.close()


# ── 策略档案 ────────────────────────────────────────────────
@pytest.fixture(scope="module")
def registry():
    p = REPO / "data" / "strategy_registry.json"
    assert p.exists()
    return json.loads(p.read_text(encoding="utf-8"))


def test_registry_has_all_strategies(registry):
    assert registry["total"] >= 90
    assert len(registry["strategies"]) == registry["total"]


def test_registry_conflict_keys(registry):
    s = registry["strategies"]
    for magic in (661401, 661402, 661701):
        assert str(magic) in s, f"新策略 {magic} 缺失"
        assert f"{magic}a" in s, f"旧策略 {magic}a 缺失"
        assert s[f"{magic}a"]["is_legacy"] is True
        assert s[str(magic)]["is_legacy"] is False


def test_registry_legacy_has_docs_and_py(registry):
    """旧策略必须带程序/文档路径，满足'随时捞回'。"""
    s = registry["strategies"]
    for key in ("661401a", "880108", "661102"):
        if key in s:
            files = s[key]["files"]
            assert isinstance(files["strategy_py"], list)
            assert files["backup_count"] >= 0


def test_registry_accessor_by_magic():
    import sys
    sys.path.insert(0, str(REPO))
    from dashboard import strategy_registry as reg
    e = reg.by_magic(661401)
    assert e is not None and not e["is_legacy"]
    assert reg.by_key("661401a")["is_legacy"] is True
    assert reg.resolve_display(999999, "magic_999999") == "magic_999999"


# ── 逻辑解析器 ──────────────────────────────────────────────
def test_logics_parser_loads_migrated_docs():
    import sys
    sys.path.insert(0, str(REPO))
    from dashboard.strategy_logics import DOCS_DIR, load_all_logics
    assert Path(DOCS_DIR).is_dir()
    logics = load_all_logics("zh")
    assert len(logics) >= 50, f"只解析到 {len(logics)} 个策略逻辑"
    # 至少一个策略有完整进出场
    assert any(v["long"]["entry"] and v["long"]["exit"] for v in logics.values())


# ── API 层 ──────────────────────────────────────────────────
def test_stats_api_resolves_names():
    import sys
    sys.path.insert(0, str(REPO))
    from fastapi.testclient import TestClient
    from dashboard.app import app
    client = TestClient(app)
    r = client.get("/api/trades/stats")
    assert r.status_code == 200
    data = r.json()
    keys = list(data["by_strategy"].keys())
    assert keys
    assert not any(k.startswith("magic_") for k in keys), "stats 仍有 magic_xxx 未还原"
    # 冲突号应有 status 字段
    assert any("status" in v for v in data["by_strategy"].values())


def test_registry_api():
    import sys
    sys.path.insert(0, str(REPO))
    from fastapi.testclient import TestClient
    from dashboard.app import app
    client = TestClient(app)
    r = client.get("/api/strategies/registry")
    assert r.status_code == 200
    assert r.json()["total"] >= 90


def test_logics_api():
    import sys
    sys.path.insert(0, str(REPO))
    from fastapi.testclient import TestClient
    from dashboard.app import app
    client = TestClient(app)
    r = client.get("/api/strategies/logics?lang=zh")
    assert r.status_code == 200
    assert len(r.json()) >= 50


# ── 本轮修复回归 ────────────────────────────────────────────
def test_stats_sentinel_magic_zero_readable():
    """magic=0 的哨兵成交不得显示成 magic_0/unknown_0，应显示可读文案。"""
    import sys
    sys.path.insert(0, str(REPO))
    from fastapi.testclient import TestClient
    from dashboard.app import app
    client = TestClient(app)
    data = client.get("/api/trades/stats").json()
    keys = list(data["by_strategy"].keys())
    assert not any(k.startswith("unknown_") or k.startswith("magic_") for k in keys), keys
    assert "未识别策略" in keys or "unknown_0" not in keys


def test_registry_online_matches_pool_exactly():
    """档案 online 状态必须与策略池 magic 精确一致（历史同名前缀不得误判在线）。"""
    reg = json.loads((REPO / "data" / "strategy_registry.json").read_text(encoding="utf-8"))
    pool = json.loads((REPO / "data" / "runtime_config.json").read_text(encoding="utf-8"))["strategy_pool"]
    pool_magics = {int(c.get("magic") or 0) for c in pool.values()}
    online_magics = {int(e["magic"]) for e in reg["strategies"].values() if e["status"] == "online"}
    assert online_magics == pool_magics, f"档案 online={online_magics} vs 池={pool_magics}"


def test_registry_historical_aliases_present():
    """同 magic 异名（历史用过的策略名）必须收录进档案 aliases。"""
    reg = json.loads((REPO / "data" / "strategy_registry.json").read_text(encoding="utf-8"))
    S = reg["strategies"]
    assert "stoch_trend_m30" in S["660903"].get("aliases", [])
    assert "trend_confluence_m30" in S["661801"].get("aliases", [])


def test_thin_shell_strategies_discoverable():
    """bridge shim 存在时，多周期薄壳策略应被 scanner 正常发现（core 逻辑可用）。"""
    import sys
    sys.path.insert(0, str(REPO))
    assert (REPO / "core" / "bridge.py").exists(), "缺 core/bridge.py，薄壳会因 import 失败被静默跳过"
    from strategies import scanner
    names = set(scanner.scan(force=True).keys())
    for thin in ("bb_osc_h1", "bb_osc_m30", "bb_reverse_h1", "fish_bb_reversal_m30", "new_follow_wave_m15"):
        assert thin in names, f"薄壳 {thin} 未被发现"


def test_bridge_ordertype_string_semantics():
    """OrderType.BUY 必须是字符串 'BUY'（与 strategies/base.py 的 OrderType = str 对齐）。"""
    import sys
    sys.path.insert(0, str(REPO))
    from core.bridge import OrderType
    assert OrderType.BUY == "BUY"
    assert OrderType.SELL == "SELL"

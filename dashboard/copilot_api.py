"""dashboard/copilot_api.py — 交易搭子（trader's copilot）HTTP 适配层。

薄胶水：把分析触发/结论查询转发给 copilot 模块。
路由文件在 copilot/ 之外（适配层），符合本库扁平 `<name>_api.py` + app.py
include_router 惯例。跨进程结论文件 data/copilot/state.json 由引擎侧
calc_gate_state（G12，默认关）只读。
"""

from __future__ import annotations

import json
import os

from fastapi import APIRouter, HTTPException

from config import settings

router = APIRouter(prefix="/api")


def _copilot_dir() -> str:
    return os.path.join(settings.DATA_DIR, "copilot")


def _read_state() -> dict | None:
    try:
        with open(os.path.join(_copilot_dir(), "state.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


@router.get("/copilot/state")
def api_copilot_state():
    state = _read_state()
    if not isinstance(state, dict):
        return {"status": "empty", "state": None}
    return {"status": "ok", "state": state}


@router.get("/copilot/records")
def api_copilot_records(limit: int = 50):
    """记录列表：扫描 records/ 目录取文件名倒序。"""
    rec_dir = os.path.join(_copilot_dir(), "records")
    if not os.path.isdir(rec_dir):
        return {"status": "empty", "records": []}
    names = sorted((n for n in os.listdir(rec_dir) if n.endswith(".json")),
                   reverse=True)[:min(max(limit, 1), 200)]
    records = []
    for n in names:
        try:
            with open(os.path.join(rec_dir, n), encoding="utf-8") as f:
                rec = json.load(f)
            records.append({
                "name": n,
                "ts": rec.get("ts"),
                "tf": rec.get("tf"),
                "direction": rec.get("direction"),
                "regime": rec.get("regime"),
                "verdict": rec.get("verdict"),
                "outcome": rec.get("outcome"),
            })
        except Exception:
            continue
    return {"status": "ok" if records else "empty", "records": records}


@router.get("/copilot/records/{name}")
def api_copilot_record(name: str):
    if "/" in name or "\\" in name or ".." in name or not name.endswith(".json"):
        raise HTTPException(status_code=400, detail="非法记录名")
    path = os.path.join(_copilot_dir(), "records", name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="记录不存在")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"读取失败: {e}")


@router.post("/copilot/analyze")
def api_copilot_analyze(body: dict | None = None):
    body = body or {}
    tf = str(body.get("tf", "M15"))[:64]
    try:
        from copilot.orchestrator import run_analysis
    except Exception:
        return {"status": "not_ready",
                "detail": "分析管线未实现（copilot 模块骨架期）"}
    result = run_analysis(tf)
    return {
        "status": result.get("status", "finished"),
        "verdict": result.get("verdict"),
        "direction": result.get("direction"),
        "regime": result.get("regime"),
        "confidence": result.get("confidence", 0.0),
        "reason": result.get("reason"),
        "record_path": result.get("record_path"),
    }

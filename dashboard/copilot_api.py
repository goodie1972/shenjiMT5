"""dashboard/copilot_api.py — 交易搭子（trader's copilot）HTTP 适配层。

薄胶水：把分析触发/结论查询转发给 copilot 模块。copilot 管线未实现（骨架期）
时端点优雅返回 not_ready，前端按"未就绪"渲染，不报错。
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
        # 畸形/损坏的结论文件按"无结论"降级（对抗性：数组/标量/损坏字节不放大）
        return {"status": "empty", "state": None}
    return {"status": "ok", "state": state}


@router.get("/copilot/records")
def api_copilot_records(limit: int = 50):
    """记录列表。骨架期索引库未建：直接扫描 records/ 目录取文件名倒序。"""
    rec_dir = os.path.join(_copilot_dir(), "records")
    if not os.path.isdir(rec_dir):
        return {"status": "not_ready", "records": []}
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
                "direction": (rec.get("decision") or {}).get("direction"),
                "regime": (rec.get("diagnosis") or {}).get("regime"),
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
    tf = str(body.get("tf", "M15"))[:64]          # 对抗性封顶：任意类型/超长输入不放大
    try:
        from copilot.orchestrator import AnalysisPipeline  # noqa: F401
    except Exception:
        return {"status": "not_ready",
                "detail": "分析管线未实现（copilot 模块骨架期）"}
    return {"status": "not_ready", "detail": f"触发路径待阶段1接线（tf={tf}）"}
